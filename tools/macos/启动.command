#!/bin/zsh
cd "$(dirname "$0")/../.." || exit 1
export PATH="$PWD/.venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
python3 -B start.py
