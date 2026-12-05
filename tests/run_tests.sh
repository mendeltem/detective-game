#!/usr/bin/env bash
# All checks: every case is fair, its map fits the story, its dialog plays through, the server works.
set -euo pipefail
cd "$(dirname "$0")/.."
for c in cases/*/; do
  [ -f "$c/case.json" ] || continue
  echo "== $c"
  python3 tools/check_case.py "$c/case.json" | tail -1
  python3 tools/build_world.py "$c/case.json" "$c/world_plan.json" "$c/world" | tail -1
  python3 tools/check_dialog.py "$c/case.json" | tail -1
done
echo "== server"
python3 tests/test_server.py
