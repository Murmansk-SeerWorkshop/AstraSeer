# Mac 开发交接

2026-12-28 · 总控 ① · 主线 `main` · 对战规则 4 · 最近一次 Windows 发布 [v2026.12.27-1850](https://github.com/Yozakur4/seer-pvp-ai/tree/v2026.12.27-1850)

**今晚从 `main` 做实战复核，继续暂停模型训练和机制改动。** 先看帝皇之戎对天奔流·东辉第 4 回合的红伤、第 5 回合的 PP。规则 5 和强化学习均留在独立分支，复现这局无需合并它们。

## 在 Mac 上开始

首次使用，在终端执行以下命令。建议用 CPython 3.12，核对实战只用标准库，仓库已含所需的精灵、配置和逐回合数据。

```sh
git clone https://github.com/Yozakur4/seer-pvp-ai.git
cd seer-pvp-ai
python3 --version
python3 -X utf8 -B -m tools.audit_field --sweep 32 --html
open "build/field-compare/实战逐回合核对.html"
```

已有仓库时，在原目录运行 `git status -sb` 和 `git fetch origin --tags`。工作区干净再运行 `git switch main` 和 `git pull --ff-only origin main`。如果有未提交改动，先保留原目录，可用 `git worktree add --detach ../seer-review origin/main` 单独查看。若 Python 版本太旧，将示例里的 `python3` 换成已安装的 `python3.12`。

### 可选的图形界面

要手动选招、查看魂印、逐步播放推演，在仓库根目录安装一次 Qt。已有合适的 `.venv` 可跳过第一行。

```sh
python3 -m venv .venv
.venv/bin/python3 -m pip install "PySide6-Essentials>=6.8,<6.11"
./tools/macos/文字模拟器.command
```

以后也可以双击 [文字模拟器.command](../tools/macos/文字模拟器.command)。打开「可视化推演 → 示例 · 规则 4」，可逐步查看 52 个阶段。这个示例用固定阵容和动作演示结算。上面的 HTML 另列真实录像与模拟之间的差异。

| 其他入口 | 用途 |
| --- | --- |
| `python3 -B -m pvp --both --trace` | 终端控制双方，展开每次伤害、回复和触发判定 |
| `python3 -B -m pvp --skills 4950` · `python3 -B -m pvp --terms effect 738` | 查戎的配招和指定效果的来源、参数 |
| `python3 -B -m pvp --audit` | 查标准配招、录像留出核对等汇总 |
| `python3 -B -m liveboard.server` 或 [战局看板.command](../tools/macos/战局看板.command) | 本机网页版看板。可导入截图、视频或共享游戏窗口。终端按 Ctrl+C 关闭 |
| [启动.command](../tools/macos/启动.command) | 综合菜单，内含旧版实验入口 |

Mac 网页 OCR 会尝试用 Apple 命令行开发工具中的 `clang` 编译 [Vision 辅助程序](../liveboard/vision.m)，共享窗口还需浏览器的屏幕录制权限。离线复核和文字模拟器均无需读屏。原生游戏窗口停靠、Windows OCR、`.exe` 打包仍在 Windows 上验证。切换平台时重新创建虚拟环境，构建产物、本地完整录像、运行记录及外部参考应用不随 Git 同步。

## 项目全貌

| 模块 | 当前进度与边界 |
| --- | --- |
| [文字模拟器](../pvp/README.md) | 标准池 24 只。规则 4 按双方动作结算先后手、技能、魂印、伤害、补位与终局。保存时写入规则版本，打开回放重新结算。可查看逐击账本和随机记录。 |
| [精灵与技能数据](../data/roster/ranked120/) | 已提交使用中的 SeerAPI 提取数据。标准默认配招 120 招、465 条效果，29 个可选魂印已核对 EID。参数、归属可查，触发条件与结算顺序由本地代码实现，仍需独立验证。 |
| [双榜 120 试验池](../pvp/双榜120覆盖.md) | 24 只标准精灵加 96 只扩展精灵。扩展部分默认配招已接入 898/1,682 条，其中第五 160/352 条。全部可选招式 2,022/3,380 条，126 个魂印中 11 个部分接入。未实现分支会跳过，试验结果不进入正式评测。 |
| [实战证据](../replays/field/README.md) | 原始观测与模拟预测分开。连续推演暴露误差累积，逐回合校准只恢复可见体力及我方 PP，隐藏状态仍会累积。另有[历史样本与字段说明](../replays/复现与字段.md)。 |
| [看板](../liveboard/README.md) | Windows 原生版和本机网页版。双方各 6 格，按血条上方名称识别，返场复用原格。估血参考伤害和百分比，技能看双方横幅，保留 PP、状态和导出记录。玩家控制游戏。 |
| [独立配置抽样](../training/README.md) | 六维、刷法、刻印、抗性按整套抽取。首选 97 只 238 组，含待核背包 112 只 260 组，再加模板 120 只 269 组。标准池首选仅 21 只 53 组。王之哈莫为双防方向，具体模板仍待核。 |
| [出招建议](../pvp/advice.py)与训练 | 现有离线建议读取模拟状态，用于推演。评分不能当实战胜率。12 个实体槽、10 个动作、单侧观测、GRU(256)、带掩码 PPO 和 PFSP 历史池保存在暂停草稿。尚无验收通过的实战策略、阵容胜率器或 BP 搜索。 |
| [旧版实验](legacy.md) | 保留旧引擎、练习与历史记录。后续机制复核以 `pvp/` 为基准。 |

查代码时从 [Match.play](../pvp/session.py) 进入 [Battle.step](../pvp/engine.py)，再查 [技能与魂印注册](../pvp/registry.py)、[伤害判定](../pvp/attack_rules.py)、[效果结算](../pvp/effects.py) 和[逐击账本](../pvp/ledger.py)。[试验技能](../pvp/trial_effects.py)和[试验魂印](../pvp/trial_souls.py)单列。看板的读数、对应推测和模拟器内部状态要分开记录。

### 已确认口径

- 双方同时主动换人，先换好双方位置，再对新对手结算登场效果。50 回合按存活数判定，同数平局。额外精灵通常不计入，薇尔诗的「黄金万象」有例外。现有计数支持该例外，生成和消耗效果仍缺。
- 戎首次登场先手使用「钺·破夜黎明」，2588 增伤 200%，钺主位另加 50%。击败对手后追加的星皇仅提供回血，不占出战格、不参与补位，也不重开三回合免控。
- 索伦森抵挡覆盖本招全部攻击段，命中产生的固伤等附效仍可触发。历史确认和版本变化见[总控日志](CHANGELOG.md)。

## 本轮实战复核

[归山老犬的首局录像](https://www.bilibili.com/video/BV12BS3zSEg2/?t=29)发布于 2026-12-25。按[独立记录](../replays/field/alpha_opening.json)复刻首发 8 回合、双方 16 次出招，换人前截止。`--sweep 32` 对同一局尝试 1,536 组条件，288 组能连续执行到第 8 回合，**0 组全程吻合**。首个体力差异出现在第 1 回合，录像戎为 907，模拟为 957。

| 优先级 | 已观测与待核事项 |
| --- | --- |
| 1 · [第 4 回合](https://www.bilibili.com/video/BV12BS3zSEg2/?t=55) | 东辉「静默」对戎造成红伤 204，模拟均为 0。对照 738 的挂载、续期和解除，区分攻击受抑制与触发 1861 的整招无效。第 8 回合的零伤害也可能来自「御」的转化。 |
| 2 · [第 5 回合](https://www.bilibili.com/video/BV12BS3zSEg2/?t=63) | 星火 PP 实测 4 → 4，校准模拟结束为 5。核对 2533 的回复时点、扣 PP 顺序和上限。第 6 回合六项强化消失、两格 PP 归零的数量相符。 |
| 3 · [第 3 回合](https://www.bilibili.com/video/BV12BS3zSEg2/?t=47) | 「宇·列卿如阳」遇到东辉将百分比伤害减到零时，回复依据技能请求值还是实际扣血，玩家明确保留待核。当前引擎按实际扣血，另一算法只作对照。宝石、抗性取整和完整面板也未确定。 |

下一步先找第二段可见双方技能、状态图标、PP 和前后血量的独立实战。保留视频编号、发布时间和时间点，分开写画面直接读数、推算值、模拟值。不要用模拟器补写录像缺失的事实，也不要根据单局直接改通用机制。

## 分支地图与接手方式

下表记录交接时的提交。三个开发窗口各有独立工作树，先读 [AGENTS.md](../AGENTS.md)、[四窗口说明](modules/README.md) 和对应分支的模块日志。

| 远端分支 | 交接内容 |
| --- | --- |
| `main` | ① 总控。规则 4、可视化推演、独立配置池、八回合复核和本指南。实战核对基线 `c05b90d`。 |
| [codex/engine](https://github.com/Yozakur4/seer-pvp-ai/tree/codex/engine) | ② `c5d4496`，规则 5 候选。下次攻击忽略双防、后继减体力上限、按招免伤反真。尚未合入。 |
| [codex/pets](https://github.com/Yozakur4/seer-pvp-ai/tree/codex/pets) | ③ `c13d70a`，规则 5 候选。新增 38 类试验词条和 8 枚魂印的部分分支，依赖引擎联调。该分支单独运行仍默认规则 4。 |
| [codex/liveboard](https://github.com/Yozakur4/seer-pvp-ai/tree/codex/liveboard) | ④ `b273065`，每方一行、伤害与回复分色、去重。已合入主线，该分支落后于 `main`。 |
| [codex/engine-paused](https://github.com/Yozakur4/seer-pvp-ai/tree/codex/engine-paused) | `05ff9c0`，基于②的 6 文件草稿。含 195、761 和 67、840 的未完测试。652 项中 4 个错误、2 个失败，均在 `KnockoutEntryEffects`。缺 `reduce_next_entry_hp_fraction`、`drain_next_entry` 及对应入场处理。 |
| [codex/rl-paused](https://github.com/Yozakur4/seer-pvp-ai/tree/codex/rl-paused) | `f11bf36`，基于 `c05b90d` 的 18 文件草稿。包括赛季表、配置切分、环境、策略和测试。684 项中 12 项 PyTorch 测试跳过，其余通过。本次未训练，未提交新模型权重。 |

两份 `-paused` 分支只作快照。可从总控目录只读比较，或在新克隆中按需建立独立目录。以下最后一行仅在本机还没有 `codex/engine` 分支时执行。

```sh
git fetch origin --tags
git worktree list
git diff --stat origin/codex/engine...origin/codex/engine-paused
git diff --stat origin/main...origin/codex/rl-paused
git worktree add --track -b codex/engine ../seer-engine origin/codex/engine
```

### 回归与判读

```sh
python3 -X utf8 -B -m unittest discover -s tests/pvp -t . -q
python3 -X utf8 -B -m tools.audit_field --strict
```

- 主线基线为 653 项模拟器、证据和配置相关测试通过。第二行遇到已知差异会输出「仍有实战差异」并返回 1。单测通过表明现有逻辑可以复现，实战吻合程度由独立录像衡量。
- 改网页时可运行 `node --test liveboard/test_model.cjs`。完整 Windows 回归与打包按[根目录说明](../README.md#windows-构建与验证)执行。提交前检查 `git diff --cached --check` 和暂存内容，推送自己的分支，核对远端提交。原始录像、个人记录、缓存和构建产物留在本地。

### 在 Mac 新会话中继续

> 我在 Mac 上接手总控。先读 AGENTS.md、docs/MAC_HANDOFF.md、docs/CHANGELOG.md 最新记录和 replays/field/README.md，确认分支和本地改动。先在 main 复现 8 回合基线，再用独立实战核对第 4 回合星火与静默、第 5 回合 PP。把画面事实、推算、模拟结果和仍缺的证据分开列出。吸取回血基数保留待核。暂不修改机制，不合入规则 5 或两份暂停快照，不训练模型。
