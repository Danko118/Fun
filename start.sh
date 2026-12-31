#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then
  exec .venv/bin/python bootstrap.py "$@"
fi
if command -v python3 >/dev/null 2>&1; then
  exec python3 bootstrap.py "$@"
fi
exec python bootstrap.py "$@"
