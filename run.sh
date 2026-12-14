#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Setup: creating venv ..."
  # Normales venv bevorzugen; --without-pip nur als Fallback für Hosts ohne
  # python3-venv/ensurepip (get-pip dann mit Fehleranzeige statt stillem Fail).
  if ! python3 -m venv .venv 2>/dev/null; then
    rm -rf .venv
    python3 -m venv --without-pip .venv
    curl -fsSL https://bootstrap.pypa.io/get-pip.py | .venv/bin/python
  fi
  .venv/bin/pip install -r requirements.txt
fi
mkdir -p data
exec .venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
