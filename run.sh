#!/usr/bin/env bash
set -e

# If the server is already running on port 8501, just reopen the browser and exit
if /usr/sbin/lsof -i :8501 -sTCP:LISTEN >/dev/null 2>&1; then
    open "http://localhost:8501"
    exit 0
fi

# Always run from the project root
cd "$(dirname "$0")"

# Bootstrap .venv if someone freshly clones the repo
if [ ! -d ".venv" ]; then
  echo "Setting up virtual environment..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi

nohup .venv/bin/streamlit run app.py >/tmp/spotify-library-manager.log 2>&1 &
