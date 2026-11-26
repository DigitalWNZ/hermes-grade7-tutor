#!/usr/bin/env bash
# 新机器一键部署脚本：安装 Hermes Agent + 配置 Vertex AI (gemini-4-neon, global) + 部署初一学习助手技能 + 绑定微信
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GCP_PROJECT="${VERTEX_PROJECT_ID:-cloud-llm-preview1}"
GCP_REGION="${VERTEX_REGION:-global}"
GEMINI_MODEL="${HERMES_MODEL:-google/gemini-4-neon}"

echo "============================================================"
echo "  初一微信学习助手（Hermes Agent）新机器一键部署"
echo "  Project : ${GCP_PROJECT}"
echo "  Location: ${GCP_REGION}"
echo "  Model   : ${GEMINI_MODEL}"
echo "============================================================"

export PATH="$HOME/.local/bin:$PATH"

# 1. 安装 Hermes Agent（如尚未安装）
if ! command -v hermes >/dev/null 2>&1; then
  echo "==> [1/5] 正在安装 Hermes Agent..."
  curl -fsSL https://hermes-agent.nousresearch.com/install.sh -o /tmp/hermes-install.sh
  bash /tmp/hermes-install.sh --non-interactive --skip-browser --skip-computer-use
  rm -f /tmp/hermes-install.sh
else
  echo "==> [1/5] 检测到 Hermes Agent 已安装，跳过安装"
fi

# 2. 同步 messaging 依赖（微信网关所需 aiohttp/cryptography/qrcode）
echo "==> [2/5] 同步微信网关 Python 依赖..."
HERMES_PY="$(find "$HOME/.hermes/tools" -maxdepth 3 -name python3 2>/dev/null | head -n 1 || true)"
if [ -n "$HERMES_PY" ]; then
  "$HERMES_PY" -I -c "import sys; sys.path.insert(0, '$HOME/.hermes/hermes-agent'); import hermes_bootstrap; import pm; pm.sync_venv(['messaging'], explicit=True)"
fi

# 3. 同步 SOUL.md 与 grade7-tutor 技能
echo "==> [3/5] 部署 SOUL.md 与初一学习助手技能..."
bash "${SCRIPT_DIR}/install_to_hermes.sh"

# 4. 配置 Google Cloud Vertex AI
echo "==> [4/5] 配置 Google Cloud Vertex AI..."
hermes config set model.provider vertex
hermes config set model.default "${GEMINI_MODEL}"
hermes config set vertex.project_id "${GCP_PROJECT}"
hermes config set vertex.region "${GCP_REGION}"
hermes config set stt.enabled false

# 检查 GCP ADC 凭证
if [ ! -f "$HOME/.config/gcloud/application_default_credentials.json" ] && [ -z "${GOOGLE_APPLICATION_CREDENTIALS:-}" ] && [ -z "${VERTEX_CREDENTIALS_PATH:-}" ]; then
  echo ""
  echo "⚠️  未检测到 Google Cloud ADC 凭证！"
  echo "   请先执行：gcloud auth application-default login"
  echo "   完成后再继续扫码登录微信。"
fi

# 5. 微信扫码登录 + 安装后台常驻服务
echo ""
echo "==> [5/5] 接下来请扫码绑定个人微信："
echo "    方式 A（推荐）：hermes gateway setup   （选择 Weixin 扫码）"
echo "    方式 B：        ${HERMES_PY:-python3} -I ${SCRIPT_DIR}/weixin_qr_login.py /tmp/weixin_qr.png"
echo ""
echo "扫码完成后，运行以下命令设为后台常驻服务："
echo "    hermes gateway install && hermes gateway restart"
echo ""
echo "✅ 基础环境与初一学习助手已部署完毕！"
