# seer-pvp-ai

赛尔号巅峰对战工具，提供 Windows 实时看板、离线文字模拟器和录像核对。看板记录可见信息，出招由玩家操作。离线建议与录像片段只供对照，不能直接换算为实战胜率。

**在 Mac 上继续开发**　从[项目交接与启动指南](docs/MAC_HANDOFF.md)开始。主分支使用规则 5，可直接[核对八回合实战](replays/field/README.md)。源码支持[四种练习药](pvp/README.md)、[BP 建议](docs/BP.md)、[战报胜平负](docs/ODDS_PANEL.md)、[网页胜率走势](docs/WEB_ODDS.md)、[人机对练和示范录入](docs/DEMONSTRATIONS.md)和[强化学习前的自检与预演](pvp/rl/README.md)。尚无经实战校准的策略。

## 打开应用

1. 双击 `dist\赛尔号战局看板.exe`。单文件可以复制到可写目录运行，无需安装 Python。若从 Git 获取源码，请先按下方说明[构建 Windows 版](#windows-构建与验证)。
2. 将游戏切到窗口模式，点击「接入游戏」。左上角操作游戏，底部看双方阵容及体力，右侧每回合上排为我方、下排为对方。红、粉、白色负数分别表示红伤、粉伤和真实伤害，绿色正数表示回复量，仅能确认回血时显示绿色「回复」。悬停查看明细。技能从双方出手横幅识别，PP 变化仅供导出核对。按 F11 切换全屏。在「更多」中可校对名称或进入网页版。桌面读屏需要 Windows 简体中文 OCR 语言包。
3. 离线推演从「更多 → 巅峰文字模拟器」进入。标准模式有 24 只精灵。选择「阵容与配招 → 对战模式 → 试验版 · 120 只」可使用扩展池。金色提示区分「部分接入」和「未实现」，具体范围见[试验池覆盖清单](pvp/双榜120覆盖.md)。试验结果不进入正式评测。打开旧回放后，撤销和重开沿用原规则。通过「阵容与配招」新建对战可用当前规则。
4. 在「回合记录」旁点击[可视化推演](pvp/README.md#可视化推演)。可播放规则 4 示例、逐步回看已结算的对局，或让双方按建议在副本中继续对战。点击阶段列表或拖动进度条即可回看任意已生成阶段。

EXE 支持 `--menu` 打开离线菜单、`--web` 打开网页版、`--no-open` 只启动本机网页服务。输出保存在 EXE 旁的「运行记录」目录。菜单 13 兼容 EXE 旁的「规则实验」目录。

## 项目导航

| 目录 | 内容 |
| --- | --- |
| [liveboard/](liveboard/) | [看板说明](liveboard/README.md)，包括窗口接入、OCR、阵容、估血和截图校准 |
| [pvp/](pvp/) | [文字模拟器说明](pvp/README.md)，包括巅峰对战规则、技能魂印、逐击明细与实战证据 |
| [training/](training/README.md) | 离线训练配置抽样，按精灵编号整套抽取六维、刷法、刻印和抗性，附首选与待核数据清单 |
| [data/](data/) | [精灵图鉴](data/roster/)、[榜单快照](data/rankings/)和[旧版练习规则](data/rules/规则说明.md) |
| [replays/](replays/) | [逐回合核对页](replays/逐回合核对.html)、[复现与字段](replays/复现与字段.md)、[结算核对](replays/结算核对.md) |
| [legacy/](legacy/) | [旧版训练指南](docs/legacy.md)，包括早期 3v3、数值练习、事件模式和自博弈记录 |
| [tests/](tests/) · [tools/](tools/) | 分模块回归测试、数据导入、词条审计与开发脚本 |
| [docs/](docs/) | [四窗口分工与提示词](docs/modules/README.md)、[版本日志](docs/CHANGELOG.md)、[协作规则](AGENTS.md) |

## 从源码运行

以下命令在仓库根目录运行。Windows PowerShell 中如遇中文乱码，先执行 `$env:PYTHONUTF8="1"`。macOS 和 Linux 可用 `python3` 替换 `python`。macOS 也可以双击 [tools/macos/](tools/macos/) 下的启动器。

```sh
python -B -m pvp --list                # 查看标准精灵池
python -B -m pvp --experimental --list # 查看试验池
python -B -m pvp --audit               # 核对留出样本
python -B -m tools.audit_field --html  # 生成实战逐回合核对页
python -B -m liveboard.server          # 启动网页版
python -B -m start                     # 打开离线菜单
```

macOS 安装 PySide6-Essentials 后可双击 [文字模拟器.command](tools/macos/文字模拟器.command)，直接进入离线推演。安装和验证步骤见 [Mac 开发交接](docs/MAC_HANDOFF.md)。

## Windows 构建与验证

在 Windows x64 上使用 64 位 CPython 3.12、系统 .NET Framework 编译器和 WinMetadata。下面的 PowerShell 命令创建独立环境，避免 Qt 加载其他 Python 环境的 DLL。网页测试还需要支持 `node --test` 的 Node.js。

```powershell
python -m venv build\desktop-venv
.\build\desktop-venv\Scripts\python.exe -m pip install "pyinstaller>=6.12,<7" "PySide6-Essentials>=6.8,<6.11" -r .\replays\preview\requirements.txt
.\tools\check_module.ps1 -Scope all
.\build_windows.ps1
```

更新前关闭正在运行的看板。打包脚本在 `build\release` 运行 EXE 内置测试，通过后才替换 `dist\赛尔号战局看板.exe`。构建和测试失败会保留旧包。发布记录使用 Git 标签 `vYYYY.MM.DD-HHmm`，可检出对应标签按当版说明重建。个人录像、运行记录及构建产物不提交。
