#!/bin/bash
set -e
cd "$(dirname "$0")"
if [ ! -x .venv-build/bin/python ]; then
  python3.12 -m venv .venv-build
  .venv-build/bin/python -m pip install -r requirements-build.txt
fi
exec .venv-build/bin/python app.py
