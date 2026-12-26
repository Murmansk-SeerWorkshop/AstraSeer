# -*- mode: python ; coding: utf-8 -*-
import sys

sys.path.insert(0, SPECPATH)
from windows_app import TOOLS
from start import TESTS

# Include project resources only. Never bundle personal logs or recordings.
resources = [('rules.json', '.'), ('weights.json', '.'), ('liveboard/web', 'liveboard/web'),
             ('图鉴数据/名单.csv', '图鉴数据'), ('图鉴数据/seed.json', '图鉴数据'),
             ('规则实验/练习模板.json', '规则实验'), ('规则实验/自定义规则.txt', '规则实验'),
             ('回放校准/提取工具/review_marks.json', '回放校准/提取工具'),
             ('回放校准/提取工具/*.npz', '回放校准/提取工具'),
             ('回放校准/逐回合核对.html', '回放校准'), ('回放校准/viewer.html.in', '回放校准')]
for directory in ('图鉴数据/首批样本', '图鉴数据/双榜120', '规则实验/默认练习'):
    resources.append((directory, directory))
for directory in ('回放校准', '回放校准/六月独立复测'):
    for ext in ('json', 'jsonl'):
        resources.append((f'{directory}/*.{ext}', directory))

a = Analysis(['windows_app.py'], datas=resources,
             binaries=[('build/ocr/WindowsOCR.exe', 'liveboard')],
             hiddenimports=[*TOOLS.values(), *TESTS, 'test_fastocr', 'test_desktop'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [('X utf8', None, 'OPTION')],
          name='赛尔号战局看板', icon='build/board.ico', console=True, hide_console='hide-early', upx=False)
