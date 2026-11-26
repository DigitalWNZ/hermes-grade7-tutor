#!/usr/bin/env bash
# 一键新增一个独立微信号（基于 Hermes 多 profile 复用网关，共享同一后台进程）
# 用法：./add_wechat_profile.sh <profile名称，如 wx3>
set -euo pipefail

PROFILE_NAME="${1:-}"
if [ -z "$PROFILE_NAME" ]; then
  echo "用法: $0 <profile名称，仅限小写字母和数字，例如 wx3>"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/.local/bin:$PATH"

if [ ! -d "$HOME/.hermes/profiles/$PROFILE_NAME" ]; then
  echo "==> [1/3] 从 default 克隆创建 profile: $PROFILE_NAME"
  hermes profile create "$PROFILE_NAME" --clone --description "初一学习助手（微信号 $PROFILE_NAME）"
else
  echo "==> [1/3] profile '$PROFILE_NAME' 已存在，直接重新绑定微信"
fi

echo "==> [2/3] 生成微信扫码登录二维码（请在手机微信扫码确认）..."
HERMES_PY="$(find "$HOME/.hermes/tools" -maxdepth 3 -name python3 2>/dev/null | head -n 1)"
QR_PNG="/tmp/weixin_qr_${PROFILE_NAME}.png"
"$HERMES_PY" -I "${SCRIPT_DIR}/weixin_qr_login.py" "$QR_PNG" "$PROFILE_NAME"

echo "==> [3/3] 重启复用网关，让所有微信号同时在线..."
hermes gateway restart
echo "✅ 微信号 profile '$PROFILE_NAME' 已上线！"
