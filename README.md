# 赛尔号巅峰文字模拟器与对局助手

面向个人研究和对局复盘的非官方工具。支持 Windows 实时看板、离线文字对战、逐击结算、公开图鉴和录像核对。看板只读取画面，游戏内操作由玩家完成。

**仅限非商业使用。** 本项目按[非商业使用许可](LICENSE)提供源码。允许在许可范围内学习、修改和免费分享，禁止售卖、付费服务、商业代练和其他营利用途。第三方内容与依赖分别遵循其权利人的授权。公开版不包含 AI 出招、模型训练、权重或胜率预测。

## 快速开始

| 需要的功能 | 入口 |
| --- | --- |
| Windows 实时读屏 | 打开本机构建的 `dist\赛尔号战局看板.exe`，游戏切到窗口模式后点击「接入游戏」。见[看板说明](liveboard/README.md) |
| 离线文字对战 | 「更多 → 巅峰文字模拟器」。选择双方精灵、面板和配招，每回合手动选择双方动作，可撤销、保存、复算 |
| 可视化推演 | 回合记录旁选择「可视化推演」，播放已结算步骤、固定规则示例或副本演示。见[模拟器说明](pvp/README.md#可视化推演) |
| BP 参考 | 「更多 → BP 建议」按公开榜单、属性及配招排序。见[计算依据](docs/BP.md) |
| 录屏与校对 | 「更多 → 打开网页版」选择本地录屏，或打开[逐回合核对页](replays/逐回合核对.html)的本地副本 |
| macOS | 见[独立环境与启动器](docs/MAC_HANDOFF.md)，支持文字模拟器、BP 和本机网页看板 |

EXE 支持 `--menu` 打开离线工具、`--pvp` 进入文字对战、`--web` 打开网页看板、`--no-open` 只启动本机网页服务。许可全文可在「更多 → 非商业使用许可」中查看。个人导出留在本机，发布包和个人录像不入库。

## 命令行

在项目根目录使用 Python 3.12。以下操作只使用 Python 标准库。

```sh
python -B -m pvp --list
python -B -m pvp --both --items --trace
python -B -m pvp --experimental --both --left 4950,4000 --right 4422,3432
python -B -m pvp --skills 4950
python -B -m pvp --terms effect 2588
python -B -m pvp --audit
python -B -m tools.audit_field --sweep 32 --html
```

默认启用[标准 24 只](pvp/README.md)。通过 `--experimental` 使用[双榜 120 只试验池](pvp/双榜120覆盖.md)，未接入效果会标出并跳过。新对局使用规则 5，旧回放按记录的规则版本复算。`--auto` 仅按合法动作列表的首项做固定演示。

模拟器使用[本地 SeerAPI 资料](data/roster/ranked120/)、可核实的实战证据及项目内的规则实现。测试通过说明当前实现可复现。正式服差异、未确定项和来源见[帝皇之戎对东辉八回合核对](replays/field/README.md)、[战报记录](docs/VISIBLE_REPORTS.md)和[逐招验证](docs/EXERCISE_ROSTER.md)。

## 开发与发布

每个新克隆先运行 `git config --local core.hooksPath .githooks`。公开贡献请先阅读[协作约定](AGENTS.md)、[四窗口操作](docs/modules/README.md)与[开发日志](docs/CHANGELOG.md)。只暂存经检查的公开文件。执行 `python -B -m tools.check_public` 核对暂存区，提交与推送钩子会再次检查。向上游贡献可通过 GitHub 的 Pull Request 提交。

Windows x64 推荐 64 位 CPython 3.12、系统 .NET Framework 编译器、WinMetadata、简体中文 OCR 和支持 `node --test` 的 Node.js。以下命令在 PowerShell 中执行。

```powershell
python -m venv build\desktop-venv
.\build\desktop-venv\Scripts\python.exe -m pip install "pyinstaller>=6.12,<7" "PySide6-Essentials>=6.8,<6.11" "numpy>=1.24" "Pillow>=9.1"
.\tools\check_module.ps1 -Scope all
.\build_windows.ps1
```

发布前关闭运行中的看板。构建要求已跟踪文件与暂存区一致且没有待核对的未跟踪文件。打包只收录[明确列出的项目资源](tools/public_assets.py)。脚本会检查候选 EXE 的资源与模块，并运行冻结包内置测试。全部通过后替换正式包。版本标签使用 `vYYYY.MM.DD-HHmm`。
