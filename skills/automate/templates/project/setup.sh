#!/usr/bin/env bash
# One-time setup for __ENGINE_NAME__ (macOS / Linux)
set -e
cd "$(dirname "$0")"
PY="$(command -v python3 || command -v python || true)"
if [ -z "$PY" ]; then
  echo "Python 3 is not installed. macOS: brew install python   Linux: sudo apt install python3 python3-venv"
  exit 3
fi
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip -q
.venv/bin/python -m pip install -r requirements.txt -q
if grep -qi playwright requirements.txt; then .venv/bin/python -m playwright install chromium; fi
[ -f .env ] || { [ -f .env.example ] && cp .env.example .env; }
.venv/bin/python main.py doctor || true
echo "Setup finished."
