# -*- mode: python ; coding: utf-8 -*-
import sys

sys.path.insert(0, SPECPATH)
from windows_app import TOOLS
from tests import CORE_TESTS, DESKTOP_TESTS

# Include project resources only. Never bundle personal logs or recordings.
resources = [('legacy/rules.json', 'legacy'), ('legacy/weights.json', 'legacy'), ('liveboard/web', 'liveboard/web'),
             ('data/roster/名单.csv', 'data/roster'), ('data/roster/seed.json', 'data/roster'),
             ('data/rules/练习模板.json', 'data/rules'), ('data/rules/自定义规则.txt', 'data/rules'),
             ('data/rules/draft/peak_pool.json', 'data/rules/draft'),
             ('replays/preview/review_marks.json', 'replays/preview'),
             ('replays/preview/*.npz', 'replays/preview'),
             ('replays/逐回合核对.html', 'replays'), ('replays/viewer.html.in', 'replays')]
for directory in ('data/roster/sample10', 'data/roster/ranked120', 'data/rules/default'):
    resources.append((directory, directory))
for directory in ('replays', 'replays/holdout'):
    for ext in ('json', 'jsonl'):
        resources.append((f'{directory}/*.{ext}', directory))

a = Analysis(['windows_app.py'], datas=resources,
             binaries=[('build/ocr/WindowsOCR.exe', 'liveboard')],
             hiddenimports=[*TOOLS.values(), *CORE_TESTS, *DESKTOP_TESTS])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [('X utf8', None, 'OPTION')],
          name='赛尔号战局看板', icon='build/board.ico', console=True, hide_console='hide-early', upx=False)
