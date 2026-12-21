#!/usr/bin/env bash
# Sends this Claude Code session's activity to the 3D office (office-ui). Silent and non-blocking: when the office is
# not running (no office-ui/.runtime/office.json) it exits at once; otherwise a 1-second, fire-and-forget POST to
# http://localhost:<port>/event. Always exits 0, so it can never block or fail a Claude Code session.
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[ -f "$DIR/office-ui/.runtime/office.json" ] || { cat >/dev/null; exit 0; }
command -v node >/dev/null 2>&1 || { cat >/dev/null; exit 0; }
node "$DIR/office-ui/hooks/notify.js" >/dev/null 2>&1
exit 0
