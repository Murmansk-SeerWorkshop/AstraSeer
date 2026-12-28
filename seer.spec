# -*- mode: python ; coding: utf-8 -*-
import sys

sys.path.insert(0, SPECPATH)
from windows_app import TOOLS
from tests import CORE_TESTS, DESKTOP_TESTS

from pathlib import PurePosixPath
from tools.public_assets import ASSETS

# Collect only explicitly reviewed public data.
resources = [(path, str(PurePosixPath(path).parent)) for path in ASSETS]

a = Analysis(['windows_app.py'], datas=resources,
             binaries=[('build/ocr/WindowsOCR.exe', 'liveboard')],
             hiddenimports=[*TOOLS.values(), *CORE_TESTS, *DESKTOP_TESTS])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [('X utf8', None, 'OPTION')],
          name='赛尔号战局看板', icon='build/board.ico', console=True, hide_console='hide-early', upx=False)
