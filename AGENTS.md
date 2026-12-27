# 赛尔号项目协作规则

## 先确认窗口

每次开始任务先运行 `git rev-parse --show-toplevel`、`git status -sb` 和 `git branch --show-current`。各工作树都有整套代码，按当前分支选择职责。开始修改前先读本行的说明和最新日志，遵循用户本次指定的范围。

| 分支 | 窗口 | 必读说明 | 本窗口唯一维护的日志 |
| --- | --- | --- | --- |
| `main` | ① 总控与发布 | 本文件、[四窗口操作](docs/modules/README.md) | [总控日志](docs/CHANGELOG.md) |
| `codex/engine` | ② 文字模拟器核心 | [引擎 AGENTS.md](docs/modules/engine/AGENTS.md) | [引擎日志](docs/modules/engine/LOG.md) |
| `codex/pets` | ③ 精灵技能与魂印 | [精灵 AGENTS.md](docs/modules/pets/AGENTS.md) | [精灵日志](docs/modules/pets/LOG.md) |
| `codex/liveboard` | ④ 看板与读屏 | [看板 AGENTS.md](docs/modules/liveboard/AGENTS.md) | [看板日志](docs/modules/liveboard/LOG.md) |

分支与窗口角色不一致、处于游离 HEAD 或存在他人改动时，先检查 `git worktree list` 和差异，不覆盖已有工作。不要在总控目录来回切开发分支，不把其他工作树用作自己的输出目录。新会话不会自动接收别的会话里的决定，以仓库记录和用户明示为准。

## 目录约定

- 根目录仅保留启动与构建入口、说明和 Git 配置。使用英文目录名。测试放在 `tests/pvp/`、`tests/liveboard/` 或 `tests/legacy/`，跨测试导入写完整包名。集合清单在 `tests/__init__.py`。
- 图鉴在 `data/roster/`，榜单在 `data/rankings/`，练习模板在 `data/rules/`。旧版实验在 `legacy/`，回放和校准在 `replays/`。查看 [项目导航](README.md)。

## 三个开发窗口

- 各自维护模块代码、对应回归测试和本模块日志。先复现问题，再做最小改动。共用文件按下方职责分配。确需另一模块支持时，在自己的日志写明接口、输入输出、最小例子和影响，反馈给总控，可独立完成的部分继续。
- 正式服行为以可核实的证据为准。先查项目 SeerAPI 数据和来源，区分数据、实战观测、用户确认、暂定假设。模拟结果本身不能证明正式服机制。标准 24 只和试验 120 只保持隔离，未实现效果要标出，试验结果不进入正式训练或评测。
- 在本工作树运行 `.\tools\check_module.ps1`，另跑新增的用例。记录结果、跳过项、未验证风险和交接事项。只暂存本任务文件，检查 `git diff --cached --check` 及暂存差异。按用户授权每次完成更新后提交、推送本分支并核对远端。初始化和纯咨询无需空提交。
- 只推送自己的开发分支。不要强推、跨树改文件、给模块打正式标签或覆盖总控 EXE。个人录像、截图、账号信息、缓存、运行记录及构建产物不入库。测试失败或推送受阻要如实报告，保留现场。

## ① 总控与发布

- 负责跨模块接口、合并、根目录说明与版本日志、`tools/check_module.ps1`、`start.py`、`seer.spec`、`build_windows.ps1` 和正式 `dist`。只有总控将就绪改动合入 `main`、创建版本标签并推送到远程。总控支持用户随时指定的单独修复，先核对开发窗口是否也在改相关文件。
- 引擎拥有通用结算和注册入口。精灵拥有专属逻辑、词条数据和试验覆盖报告。看板拥有界面、读屏和显示。涉及公用数据结构时一并检查 `pvp/session.py`、`pvp/catalog.py`、`liveboard/text_arena.py`、`liveboard/reference.py` 及回放兼容性。
- 先审查模块日志、变更范围、实战依据和测试，再按依赖顺序合并。新增测试模块要检查 `tests/__init__.py` 的打包清单和 `start.TESTS` 和冻结包收录。验证步骤见[四窗口操作](docs/modules/README.md)。仅协作文档或工具更新不重打应用包。发布应用时保留唯一入口 `dist/赛尔号战局看板.exe`，现有打包脚本验证成功后才替换旧包。
