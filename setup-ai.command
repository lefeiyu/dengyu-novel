#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ ! -x .venv/bin/python ]]; then
  if ! python3 -c 'import sys;sys.exit(sys.version_info<(3,10))'; then
    echo '请先安装 Python 3.12 或更高版本 https://www.python.org/downloads/macos/'
    exit 1
  fi
  python3 -m venv .venv
fi
if ! cmp -s requirements.txt .venv/.installed || ! .venv/bin/python -c 'import PIL, openai, dotenv, uvicorn' 2>/dev/null; then
  .venv/bin/python -m pip install -r requirements.txt
  cp requirements.txt .venv/.installed
fi
exec .venv/bin/python -m setup_ai "$@"
