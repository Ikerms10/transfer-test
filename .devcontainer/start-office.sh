#!/usr/bin/env bash
# Starts the office in the background each time the Codespace starts (port 3000, private to your GitHub account).
cd "$(dirname "$0")/../office-ui" || exit 0
if curl -s --max-time 1 http://localhost:3000/health >/dev/null 2>&1; then exit 0; fi
nohup sh -c "node tools/ensure-build.js && node server.js" > /tmp/est-office.log 2>&1 &
