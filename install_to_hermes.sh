#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"

echo "==> 同步初一学习助手配置到 ${HERMES_HOME}"
mkdir -p "${HERMES_HOME}/skills/grade7-tutor/scripts"
mkdir -p "${HERMES_HOME}/data/grade7_tutor/images"
mkdir -p "${HERMES_HOME}/data/grade7_tutor/exports"

cp "${SCRIPT_DIR}/SOUL.md" "${HERMES_HOME}/SOUL.md"
cp "${SCRIPT_DIR}/skills/grade7-tutor/SKILL.md" "${HERMES_HOME}/skills/grade7-tutor/SKILL.md"
cp "${SCRIPT_DIR}/skills/grade7-tutor/scripts/"*.py "${HERMES_HOME}/skills/grade7-tutor/scripts/"
chmod +x "${HERMES_HOME}/skills/grade7-tutor/scripts/"*.py

if [ ! -f "${HERMES_HOME}/config.yaml" ]; then
  cp "${SCRIPT_DIR}/config.yaml.template" "${HERMES_HOME}/config.yaml"
  echo "==> 已创建 ${HERMES_HOME}/config.yaml"
else
  echo "==> ${HERMES_HOME}/config.yaml 已存在，未覆盖（如需替换请手动参考 config.yaml.template）"
fi

echo "==> 同步完成！"
