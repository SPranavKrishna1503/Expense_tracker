#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3.11+ is required. Install it using your OS package manager or https://www.python.org/downloads/." >&2
  exit 1
fi
if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "Node.js and npm are required. Install Node.js LTS from https://nodejs.org/." >&2
  exit 1
fi
python3 "$ROOT/scripts/check_environment.py"
if [[ ! -f "$ROOT/.env" ]]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  chmod 600 "$ROOT/.env" 2>/dev/null || true
  echo "Created .env from example; existing files are never replaced."
fi
if [[ ! -x "$ROOT/backend/venv/bin/python" ]]; then
  python3 -m venv "$ROOT/backend/venv"
fi
PYTHON="$ROOT/backend/venv/bin/python"
"$PYTHON" -m pip install -r "$ROOT/backend/requirements.txt"
(cd "$ROOT/frontend" && npm install)
"$PYTHON" "$ROOT/scripts/setup_database.py"
(cd "$ROOT/backend" && "$PYTHON" -m alembic upgrade head)
"$PYTHON" "$ROOT/scripts/setup_database.py" --seed
(cd "$ROOT/backend" && "$PYTHON" -m unittest discover -s tests)
"$PYTHON" "$ROOT/scripts/setup_groq.py"
(cd "$ROOT/frontend" && npm run build)
echo "Setup complete. Start the app with ./start.sh"
