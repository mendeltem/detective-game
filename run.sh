#!/usr/bin/env bash
# Start the game server and open the page. Stop with Ctrl+C.
cd "$(dirname "$0")"
PORT="${DETECTIVE_PORT:-8777}"
if [ -z "${DETECTIVE_NO_BROWSER:-}" ] && command -v xdg-open >/dev/null; then
  (sleep 1; xdg-open "http://127.0.0.1:$PORT" >/dev/null 2>&1) &
fi
exec python3 game/server.py
