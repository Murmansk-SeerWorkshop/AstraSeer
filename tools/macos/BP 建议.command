#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
export PATH="$PWD/.venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
exec python3 -X utf8 -B -m liveboard.draft_panel "$@"
