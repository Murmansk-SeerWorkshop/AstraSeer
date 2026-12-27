#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
export PATH="$PWD/.venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

exec python3 -X utf8 -B - <<'PY'
import sys

if sys.version_info < (3, 10):
    sys.exit("请用 Python 3.12 创建项目的 .venv，见 docs/MAC_HANDOFF.md。")
try:
    from PySide6.QtWidgets import QApplication
except ModuleNotFoundError as exc:
    if exc.name != "PySide6":
        raise
    sys.exit("缺少 PySide6。请按 docs/MAC_HANDOFF.md 的图形界面步骤安装 PySide6-Essentials。")

from liveboard.text_arena import Arena

app = QApplication(["seer-pvp-ai"])
window = Arena()
window.show()
sys.exit(app.exec())
PY
