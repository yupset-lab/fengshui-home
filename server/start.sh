#!/usr/bin/env bash
# Start the local analysis backend.
# Python lookup order: $FENGSHUI_PYTHON, <repo>/.venv, server/.venv, python3
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
if [ -n "${FENGSHUI_PYTHON:-}" ]; then
  PY="$FENGSHUI_PYTHON"
elif [ -x "$ROOT/.venv/bin/python" ]; then
  PY="$ROOT/.venv/bin/python"
elif [ -x "$HERE/.venv/bin/python" ]; then
  PY="$HERE/.venv/bin/python"
else
  PY="python3"
fi
export FENGSHUI_DATA="${FENGSHUI_DATA:-$ROOT/data}"
export FENGSHUI_HOST="${FENGSHUI_HOST:-0.0.0.0}"
export FENGSHUI_PORT="${FENGSHUI_PORT:-8790}"
exec "$PY" "$HERE/app.py"
