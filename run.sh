#!/usr/bin/env bash
set -e

# Always run from the project root
cd "$(dirname "$0")"

# Bootstrap .venv if someone freshly clones the repo
if [ ! -d ".venv" ]; then
  echo "Setting up virtual environment..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

exec .venv/bin/python desktop.py
