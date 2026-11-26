#!/usr/bin/env python3
"""
启动 Hermes 个人微信（iLink Bot）扫码登录：
1. 请求二维码并生成高清 PNG 图片（方便直接在聊天/浏览器里扫码）
2. 后台持续轮询扫码状态，用户手机确认后自动保存凭证到 ~/.hermes/weixin/accounts/ 并写入 ~/.hermes/.env
"""

import asyncio
import os
import struct
import sys
import time
import zlib
from pathlib import Path

HERMES_AGENT_DIR = Path.home() / ".hermes" / "hermes-agent"
sys.path.insert(0, str(HERMES_AGENT_DIR))
import hermes_bootstrap  # noqa: E402, F401


def write_qr_png(matrix: list[list[bool]], out_path: Path, scale: int = 10, border: int = 4) -> None:
    """纯 Python 将二维码布尔矩阵写为高清黑白 PNG，无需 Pillow。"""
    n = len(matrix)
    size = (n + 2 * border) * scale
    raw_rows = bytearray()
    for y in range(size):
        raw_rows.append(0)  # filter type 0
        my = y // scale - border
        for x in range(size):
            mx = x // scale - border
            is_dark = (0 <= my < n and 0 <= mx < n and matrix[my][mx])
            raw_rows.append(0 if is_dark else 255)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 0, 0, 0, 0)  # 8-bit grayscale
    idat = zlib.compress(bytes(raw_rows), 9)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(png)


def update_env(env_path: Path, updates: dict[str, str]) -> None:
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    seen = set()
    new_lines = []
    for line in lines:
        stripped = line.strip()
        replaced = False
        for k, v in updates.items():
            if stripped.startswith(f"{k}=") or stripped.startswith(f"#{k}="):
                new_lines.append(f"{k}={v}")
                seen.add(k)
                replaced = True
                break
        if not replaced:
            new_lines.append(line)
    for k, v in updates.items():
        if k not in seen:
            new_lines.append(f"{k}={v}")
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")


async def main() -> None:
    out_png = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/weixin_qr.png")
    profile_name = sys.argv[2] if len(sys.argv) > 2 else "default"
    if profile_name and profile_name != "default":
        hermes_home = str(Path.home() / ".hermes" / "profiles" / profile_name)
    else:
        hermes_home = str(Path.home() / ".hermes")

    from plugins.platforms.weixin import adapter as wx

    async with wx._new_session() as session:
        qrcode_value, qrcode_url = await wx._fetch_qr(session, "3")
        if not qrcode_value:
            print("ERROR: failed to fetch QR code", flush=True)
            sys.exit(1)

        qr_data = qrcode_url or qrcode_value
        print(f"QR_URL={qr_data}", flush=True)

        try:
            import qrcode

            qr = qrcode.QRCode(border=1)
            qr.add_data(qr_data)
            qr.make(fit=True)
            write_qr_png(qr.get_matrix(), out_png, scale=10, border=4)
            print(f"QR_PNG={out_png}", flush=True)
        except Exception as e:
            print(f"QR_PNG_ERROR={e}", flush=True)

        print("STATUS=WAITING_FOR_SCAN", flush=True)

        deadline = time.monotonic() + 480
        current_base_url = wx.ILINK_BASE_URL
        while time.monotonic() < deadline:
            try:
                status_resp = await wx._api_get(
                    session,
                    base_url=current_base_url,
                    endpoint=f"{wx.EP_GET_QR_STATUS}?qrcode={qrcode_value}",
                    timeout_ms=wx.QR_TIMEOUT_MS,
                )
            except Exception:
                await asyncio.sleep(1)
                continue

            status = str(status_resp.get("status") or "wait")
            if status == "scaned":
                print("STATUS=SCANNED_PLEASE_CONFIRM", flush=True)
            elif status == "scaned_but_redirect" and status_resp.get("redirect_host"):
                current_base_url = f"https://{status_resp['redirect_host']}"
            elif status == "expired":
                print("STATUS=EXPIRED", flush=True)
                sys.exit(2)
            elif status == "confirmed":
                creds = {
                    "account_id": str(status_resp.get("ilink_bot_id") or ""),
                    "token": str(status_resp.get("bot_token") or ""),
                    "base_url": str(status_resp.get("baseurl") or wx.ILINK_BASE_URL),
                    "user_id": str(status_resp.get("ilink_user_id") or ""),
                }
                if not creds["account_id"] or not creds["token"]:
                    print("ERROR: incomplete credential payload", flush=True)
                    sys.exit(1)
                wx.save_weixin_account(hermes_home, **creds)
                env_updates = {
                    "WEIXIN_TOKEN": creds["token"],
                    "WEIXIN_ACCOUNT_ID": creds["account_id"],
                    "WEIXIN_DM_POLICY": "open",
                    "WEIXIN_ALLOW_ALL_USERS": "true",
                }
                if creds.get("base_url"):
                    env_updates["WEIXIN_BASE_URL"] = creds["base_url"]
                update_env(Path(hermes_home) / ".env", env_updates)
                print(f"STATUS=CONFIRMED account_id={creds['account_id']}", flush=True)
                return
            await asyncio.sleep(1)

        print("STATUS=TIMEOUT", flush=True)
        sys.exit(3)


if __name__ == "__main__":
    asyncio.run(main())
