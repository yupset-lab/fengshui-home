#!/usr/bin/env bash
# Start the Studio3D modelling backend.
# Python lookup order: $STUDIO3D_PYTHON, <studio3d>/.venv, python3
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ -n "${STUDIO3D_PYTHON:-}" ]; then
  PY="$STUDIO3D_PYTHON"
elif [ -x "$HERE/.venv/bin/python" ]; then
  PY="$HERE/.venv/bin/python"
else
  PY="python3"
fi
export STUDIO3D_HOST="${STUDIO3D_HOST:-0.0.0.0}"
export STUDIO3D_PORT="${STUDIO3D_PORT:-8791}"
export STUDIO3D_MODEL="${STUDIO3D_MODEL:-opencode-go/deepseek-v4.1-flash}"
exec "$PY" "$HERE/app.py"
