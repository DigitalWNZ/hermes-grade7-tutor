#!/usr/bin/env python3
"""
基于 Google Cloud Vertex AI (Gemini, location=global) 的语音转写脚本。
用于在微信收到语音消息（ogg/amr/mp3/wav/m4a/silk）时，精准转写中文口述题目。
认证使用 Google Cloud ADC（gcloud auth application-default login）或 VERTEX_CREDENTIALS_PATH。
"""

import argparse
import base64
import json
import mimetypes
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_PROJECT = os.environ.get("VERTEX_PROJECT_ID", "cloud-llm-preview1")
DEFAULT_LOCATION = os.environ.get("VERTEX_REGION", "global")
DEFAULT_MODEL = os.environ.get("VERTEX_STT_MODEL", "gemini-4-neon")

TRANSCRIBE_PROMPT = (
    "你是一位中国初一（七年级）学习助手的语音转写员。"
    "请将这段学生或家长的中文语音准确转写为文字，特别注意数学和各学科术语"
    "（如方程、平方、分数、角ABC、三角形、平行、垂直、绝对值、正负数等）。"
    "只输出转写后的纯文本，不要添加额外解释或评论。"
)


def get_access_token() -> str:
    """获取 Google Cloud Access Token（优先 google.auth，回退到 gcloud CLI）。"""
    try:
        import google.auth
        from google.auth.transport.requests import Request

        creds_path = os.environ.get("VERTEX_CREDENTIALS_PATH") or os.environ.get(
            "GOOGLE_APPLICATION_CREDENTIALS"
        )
        if creds_path and Path(creds_path).is_file():
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = creds_path

        creds, _ = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        creds.refresh(Request())
        if creds.token:
            return creds.token
    except Exception:
        pass

    gcloud_bin = shutil.which("gcloud")
    if gcloud_bin:
        res = subprocess.run(
            [gcloud_bin, "auth", "application-default", "print-access-token"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
        res2 = subprocess.run(
            [gcloud_bin, "auth", "print-access-token"],
            capture_output=True,
            text=True,
        )
        if res2.returncode == 0 and res2.stdout.strip():
            return res2.stdout.strip()

    raise RuntimeError(
        "无法获取 Google Cloud 访问凭证，请先执行 `gcloud auth application-default login` "
        "或配置 VERTEX_CREDENTIALS_PATH。"
    )


def maybe_convert_audio(audio_path: Path) -> tuple[Path, str, Path | None]:
    """如果格式不是 Gemini 直接支持的常见音频格式，尝试用 ffmpeg 转为 wav。"""
    ext = audio_path.suffix.lower()
    supported_mimes = {
        ".wav": "audio/wav",
        ".mp3": "audio/mp3",
        ".ogg": "audio/ogg",
        ".flac": "audio/flac",
        ".aac": "audio/aac",
        ".m4a": "audio/mp4",
        ".webm": "audio/webm",
    }
    if ext in supported_mimes:
        return audio_path, supported_mimes[ext], None

    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin:
        tmp = Path(tempfile.mkstemp(suffix=".wav")[1])
        res = subprocess.run(
            [ffmpeg_bin, "-y", "-i", str(audio_path), "-ar", "16000", "-ac", "1", str(tmp)],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and tmp.stat().st_size > 0:
            return tmp, "audio/wav", tmp
        tmp.unlink(missing_ok=True)

    mime, _ = mimetypes.guess_type(str(audio_path))
    return audio_path, mime or "audio/ogg", None


def transcribe_via_vertex(
    audio_path: Path, project: str, location: str, model: str
) -> str:
    token = get_access_token()
    target_path, mime_type, cleanup_path = maybe_convert_audio(audio_path)
    try:
        audio_b64 = base64.b64encode(target_path.read_bytes()).decode("ascii")
    finally:
        if cleanup_path:
            cleanup_path.unlink(missing_ok=True)

    # location == "global" uses aiplatform.googleapis.com without region prefix
    if location == "global":
        host = "https://aiplatform.googleapis.com"
    else:
        host = f"https://{location}-aiplatform.googleapis.com"

    url = (
        f"{host}/v1/projects/{project}/locations/{location}"
        f"/publishers/google/models/{model}:generateContent"
    )

    body = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {"text": TRANSCRIBE_PROMPT},
                    {"inlineData": {"mimeType": mime_type, "data": audio_b64}},
                ],
            }
        ],
        "generationConfig": {"temperature": 0.1},
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Vertex AI HTTP {e.code}: {err_body}") from e

    candidates = data.get("candidates") or []
    if not candidates:
        raise RuntimeError(f"Vertex AI 未返回候选结果: {data}")

    parts = candidates[0].get("content", {}).get("parts", [])
    text = "".join(p.get("text", "") for p in parts).strip()
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description="使用 Google Cloud Vertex AI 转写语音消息")
    parser.add_argument("audio_file", help="音频文件路径")
    parser.add_argument("--project", default=DEFAULT_PROJECT, help="GCP Project ID")
    parser.add_argument("--location", default=DEFAULT_LOCATION, help="Vertex AI Location")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Gemini 模型名称")
    args = parser.parse_args()

    audio_path = Path(args.audio_file).expanduser()
    if not audio_path.is_file():
        print(json.dumps({"ok": False, "error": f"文件不存在: {audio_path}"}, ensure_ascii=False))
        sys.exit(1)

    try:
        transcript = transcribe_via_vertex(audio_path, args.project, args.location, args.model)
        print(json.dumps({"ok": True, "transcript": transcript}, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
