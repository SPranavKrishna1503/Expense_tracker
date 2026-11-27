#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNTIME="$ROOT/.runtime"
for name in backend frontend; do
  pid_file="$RUNTIME/$name.pid"
  if [[ -f "$pid_file" ]]; then
    pid="$(cat "$pid_file")"
    if [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; then
      command_line="$(ps -p "$pid" -o command= 2>/dev/null || true)"
      if [[ "$name" == "backend" && "$command_line" == *"app.main:app"* ]] ||
         [[ "$name" == "frontend" && "$command_line" == *"vite.js"* ]]; then
        kill "$pid"
      else
        echo "PID $pid no longer matches the managed $name command; leaving it untouched." >&2
      fi
    fi
    rm -f "$pid_file"
    echo "Stopped $name."
  fi
done
