#!/usr/bin/env bash
# Code Archaeologist: portable live server launcher for Linux, macOS and Termux (Android).
# Built by ZetaGo-Aurum.
#
# First run: creates a local virtual environment in .venv and installs the dependencies.
# Every run: starts the dashboard on 127.0.0.1 (port 8765, override with CA_PORT / CA_HOST).
set -euo pipefail
cd "$(dirname "$0")"

HOST="${CA_HOST:-127.0.0.1}"
PORT="${CA_PORT:-8765}"
PY=".venv/bin/python"
MARKER=".venv/.ca-installed"
# Community index with prebuilt Android wheels (pydantic-core and others), used on Termux only.
TUR_INDEX="https://termux-user-repository.github.io/pypi/"

say() { printf '[Code Archaeologist] %s\n' "$*"; }

is_termux() {
    [ -n "${TERMUX_VERSION:-}" ] && return 0
    case "${PREFIX:-}" in *com.termux*) return 0 ;; esac
    return 1
}

TERMUX=0
if is_termux; then
    TERMUX=1
    say "Termux detected."
    missing=""
    command -v python >/dev/null 2>&1 || missing="$missing python python-pip"
    command -v git >/dev/null 2>&1 || missing="$missing git"
    command -v clang >/dev/null 2>&1 || missing="$missing build-essential"
    if [ -n "$missing" ]; then
        say "Installing Termux packages:$missing"
        pkg install -y $missing
    fi
fi

PYTHON_BIN="$(command -v python3 || command -v python || true)"
if [ -z "$PYTHON_BIN" ]; then
    say "Python 3.12+ was not found. Install it first (Termux: pkg install python)."
    exit 1
fi

if [ ! -f "$MARKER" ]; then
    if [ ! -x "$PY" ]; then
        say "No local .venv found. Creating a portable environment..."
        "$PYTHON_BIN" -m venv .venv
    fi
    "$PY" -m pip install --upgrade pip >/dev/null
    if [ "$TERMUX" = "1" ]; then
        say "Installing dependencies for Termux (prebuilt wheels where available)..."
        export DISABLE_SQLALCHEMY_CEXT=1
        # --only-binary keeps pip from compiling pydantic-core with Rust: it picks a version that has a wheel.
        "$PY" -m pip install --prefer-binary --only-binary=pydantic-core \
            --extra-index-url "$TUR_INDEX" -r requirements-termux.txt
        say "Installing optional tree-sitter grammars (JavaScript, TypeScript, Go, Rust, Java)."
        say "This compiles C code on the phone and can take a few minutes."
        if ! "$PY" -m pip install --prefer-binary -r requirements-termux-treesitter.txt; then
            say "tree-sitter could not be built. Python analysis still works;"
            say "other languages are counted but not parsed into symbols."
        fi
    else
        say "Installing dependencies from requirements.txt ..."
        "$PY" -m pip install -r requirements.txt
    fi
    touch "$MARKER"
fi

say "Starting local server at http://$HOST:$PORT"
say "Data directory: $(pwd)/data"
if [ "$TERMUX" = "1" ]; then
    say "Keep Termux open. Run termux-wake-lock first if Android stops the server in the background."
fi
exec "$PY" -m code_archaeologist serve --host "$HOST" --port "$PORT" --open "$@"
