#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNTIME="$ROOT/.runtime"
mkdir -p "$RUNTIME"
PYTHON="$ROOT/backend/venv/bin/python"
if [[ ! -f "$ROOT/.env" ]]; then
  echo "Configuration is missing. Run bash ./setup.sh first." >&2
  exit 1
fi
if [[ ! -x "$PYTHON" || ! -d "$ROOT/frontend/node_modules" ]]; then
  echo "Dependencies are missing. Run ./setup.sh first." >&2
  exit 1
fi
if [[ -f "$RUNTIME/backend.pid" || -f "$RUNTIME/frontend.pid" ]]; then
  echo "PID files already exist. Run ./stop.sh before starting again." >&2
  exit 1
fi
(cd "$ROOT/backend" && nohup "$PYTHON" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 >"$RUNTIME/backend.log" 2>&1 & echo $! >"$RUNTIME/backend.pid")
(cd "$ROOT/frontend" && nohup node node_modules/vite/bin/vite.js --host 127.0.0.1 >"$RUNTIME/frontend.log" 2>&1 & echo $! >"$RUNTIME/frontend.pid")
sleep 2
if ! kill -0 "$(cat "$RUNTIME/backend.pid")" 2>/dev/null; then
  echo "Backend process exited during startup. Check .runtime/backend.log." >&2
  exit 1
fi
if ! kill -0 "$(cat "$RUNTIME/frontend.pid")" 2>/dev/null; then
  echo "Frontend process exited during startup. Check .runtime/frontend.log." >&2
  exit 1
fi
"$PYTHON" "$ROOT/scripts/health_check.py"
echo "Backend: http://127.0.0.1:8000"
echo "Frontend: http://127.0.0.1:5173"
echo "Stop both application processes with ./stop.sh. PostgreSQL is not managed by this script."
