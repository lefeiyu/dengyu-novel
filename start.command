#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
if ! command -v python3 >/dev/null || ! python3 -c 'import sys;sys.exit(sys.version_info<(3,10))'; then
  echo "请先安装 Python 3.12 或更高版本 https://www.python.org/downloads/macos/"
  exit 1
fi
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
if ! cmp -s requirements.txt .venv/.installed; then
  .venv/bin/python -m pip install -r requirements.txt
  cp requirements.txt .venv/.installed
fi
if [ ! -f .env ] && [ -z "${LLM_API_KEY:-}${DEEPSEEK_API_KEY:-}${LLM_GGUF:-}" ]; then
  echo "首次启动可配置 DeepSeek，密钥仅保存到本机当前目录的 .env。直接回车则跳过。"
  read -r -s -p 'DeepSeek API Key: ' key
  echo
  if [ -n "$key" ]; then
    if [[ ! "$key" =~ ^[[:alnum:]_-]+$ ]]; then echo "密钥格式异常，请检查空格。"; exit 1; fi
    printf 'LLM_PROVIDER=deepseek\nLLM_MODEL=deepseek-v4-flash\nLLM_BASE_URL=https://api.deepseek.com\nLLM_API_KEY=%s\n' "$key" > .env
    unset key
  fi
fi
echo '保持此终端开启。按 Control+C 停止服务。'
exec .venv/bin/python launch.py
