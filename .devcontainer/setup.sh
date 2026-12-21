#!/usr/bin/env bash
# One-time Codespace setup: engine tools (same as the CI fast lane) + the Claude Code CLI for live chat.
set -e
sudo apt-get update -q
sudo apt-get install -y -q tesseract-ocr poppler-utils
pip install -q -r engine/requirements.txt
python -m playwright install --with-deps chromium >/dev/null 2>&1 || echo "Chromium for PDF builds not installed (QA fast lane does not need it)"
(cd office-ui && npm ci --no-audit --no-fund && npm run build) || echo "Office build failed: see the log above"
npm install -g @anthropic-ai/claude-code >/dev/null 2>&1 || echo "Claude Code CLI not installed: live chat will say so; Demo Mode still works"
echo "Setup done. In a terminal run: claude   (sign in once), then refresh the office tab."
