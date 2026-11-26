#!/usr/bin/env bash
# 备份或恢复初一错题本数据（SQLite 数据库 + 原题图片 + 导出的 HTML）
# 用法：
#   ./backup_data.sh backup  [输出压缩包路径]
#   ./backup_data.sh restore <压缩包路径>
set -euo pipefail

DATA_DIR="${HOME}/.hermes/data/grade7_tutor"
ACTION="${1:-backup}"

case "$ACTION" in
  backup)
    OUT="${2:-grade7_tutor_backup_$(date +%Y%m%d_%H%M%S).tar.gz}"
    if [ ! -d "$DATA_DIR" ]; then
      echo "未找到题库目录: $DATA_DIR"
      exit 1
    fi
    tar -czf "$OUT" -C "${HOME}/.hermes/data" grade7_tutor
    echo "✅ 错题本数据已备份到: $OUT"
    ;;
  restore)
    ARCHIVE="${2:-}"
    if [ -z "$ARCHIVE" ] || [ ! -f "$ARCHIVE" ]; then
      echo "请指定有效的备份压缩包路径，例如：./backup_data.sh restore grade7_tutor_backup.tar.gz"
      exit 1
    fi
    mkdir -p "${HOME}/.hermes/data"
    tar -xzf "$ARCHIVE" -C "${HOME}/.hermes/data"
    echo "✅ 错题本数据已恢复到: $DATA_DIR"
    ;;
  *)
    echo "用法: $0 {backup [out.tar.gz] | restore <archive.tar.gz>}"
    exit 1
    ;;
esac
