#!/usr/bin/env bash
# Code Archaeologist - portable live server launcher for Linux / macOS / Termux.
# Creates a local virtual environment on first run, then starts the dashboard on 127.0.0.1.
set -euo pipefail
cd "$(dirname "$0")"

PY=".venv/bin/python"
if [ ! -x "$PY" ]; then
    echo "[Code Archaeologist] No local .venv found. Creating portable environment..."
    python3 -m venv .venv
    "$PY" -m pip install --upgrade pip >/dev/null
    echo "[Code Archaeologist] Installing dependencies from requirements.txt ..."
    "$PY" -m pip install -r requirements.txt
fi

echo "[Code Archaeologist] Starting local server at http://127.0.0.1:8765"
echo "[Code Archaeologist] Data directory: $(pwd)/data"
exec "$PY" -m code_archaeologist serve --host 127.0.0.1 --port 8765 --open "$@"
