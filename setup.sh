#!/usr/bin/env bash
# One-command setup for a new estimator machine or Claude cloud environment (Ubuntu/Debian). Safe to re-run.
#   bash setup.sh            -> installs system + Python packages, browser, fonts; ends with doctor.py READY
set -euo pipefail
cd "$(dirname "$0")"
SUDO=""; if [ "$(id -u)" != "0" ] && command -v sudo >/dev/null; then SUDO="sudo"; fi
if command -v apt-get >/dev/null; then
  $SUDO apt-get update -qq || true
  $SUDO apt-get install -y -qq tesseract-ocr poppler-utils >/dev/null
fi
PIP="python3 -m pip install -q -r engine/requirements.txt"
$PIP 2>/dev/null || $PIP --break-system-packages
if [ ! -x /usr/bin/google-chrome ]; then
  python3 -m playwright install --with-deps chromium >/dev/null 2>&1 || python3 -m playwright install chromium
fi
cd engine && python3 doctor.py
