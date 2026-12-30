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
exec .venv/bin/python run_storyforge.py
