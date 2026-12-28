# 离线对战策略

本目录只供源码环境使用。在仓库根目录执行命令。战斗引擎、Qt 和看板启动时不会加载 PyTorch。旧版实验、扩展 120 只、待核背包、训练模板和残缺视频片段均不进入此处的训练或评测。所有推演遵循当前离线规则，与实战吻合程度另需独立证据。

## 检查环境和分组

```sh
python -X utf8 -B -m training --standard-only --split train --coverage
python -X utf8 -B -m unittest tests.pvp.test_rl_env -q
python -X utf8 -B -m pvp.rl.benchmark --workers 1 2 --steps 100
```

最后一项只模拟随机合法动作并计时，包含双方观测、补位及开新局。需要 NumPy。计时区间不含进程启动，步数按双方同时决策的一步计算。

[配置分组](../../training/README.md#标准名单的训练验证和测试)把 24 只标准精灵有首选配置的 21 只分成 29 组训练、11 组验证、13 组最终测试，同一配置及其所有关联分享号只在一组。开局时双方从同一分组抽取，换人及返场沿用。只用默认技能和魂印。整套战前面板已含刻印等加成，不二次叠加。异常抗性按配置库口径推算。

[与 BP 共用的赛季表](../../data/rules/draft/peak_pool.json)摘录自 [SeerAPI 固定分片](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/peak_pool/id/shards/0000.json)，资源版本 `ee1e6bb8`，分片 `73edecd4`，北京时间 2026-12-11 10:00 至 2027-01-08 10:00。按同组最多允许的精灵数筛选，每队独立打乱后依次取合法编号。模拟的是固定版本下的练习分布，未按真实出场率、阵容协同或 BP 流程取样。换赛季时需要显式复核来源及分组。

## 加速训练采样

战斗结算、合法动作、公开事件和随机数仍由 Python 负责。内部模拟直接生成双方各 2,241 个 float32 特征，按精灵、形态、系别和已知招式缓存静态部分。每步根据当前血量、能力、抗性、PP、异常和道具重新编码。对手信息只取公开记录。外部战报仍走原有校验。

使用已安装训练依赖的 CPython 环境。可选扩展需要 setuptools、Python 开发头文件和 C++17 编译器，macOS 可用 Xcode Command Line Tools，Windows 可用 MSVC。每台电脑在仓库根目录单独构建。

```sh
python -m tools.build_native
python -m unittest tests.pvp.test_rl_encoder -q
python -m pvp.rl.compare_rollout --require-cpp --workers 4 --pairs 48 --batch 12 --repeats 3
```

构建产物只放在本地 `build/native/`，按平台、架构、解释器扩展后缀和 C++ 源码摘要区分。换解释器或更新原生源码后重新构建并重启进程。未编译时省去 `--require-cpp` 仍可比较原版和优化后的 Python。程序启动时不安装依赖、不编译。模型和血条基线的版本核对包含加速源码，不包括二进制产物和本机后端选择。旧断点请留在原版程序中接续。

| 设置 | 默认行为 | 手动选择 |
| --- | --- | --- |
| `SEER_ENCODER` | `auto` 优先使用通过布局检查的 C++，缺失或加载失败则用 Python | `reference` 经单侧战报校验，`python` 使用缓存，`cpp` 要求扩展可用 |
| `SEER_TRANSPORT` | `auto` 多进程优先共享观测，申请失败走管道 | `pipe` 强制管道，`shared` 要求成功申请共享缓冲区 |

也可传入 `Arena(47, backend='python')` 或 `Vector(4, backend='cpp', transport='shared')`。单进程直接在本地运行。每个工作进程的共享区容纳 32 局，分到更多对局的进程在该批改走管道。主进程收到完成信号后拷贝整批，后续回合不会改写训练历史。`pvp.rl.diagnose` 的吞吐统计包含实际编码器及传输方式。

- `python -m pvp.rl.benchmark --backend cpp --workers 1 4 --steps 1600 --seed 47` 只计随机合法动作与环境推进。每个进程独立运行，不计模型和进程间传输。
- `compare_rollout` 使用未训练的同一份 CPU 策略和相同随机流，每轮反向交替测试顺序。预热后计入重开局、双方推理、采样、结算、通信和轨迹收集。逐批核对双方输入与动作、库存扣减、价值、对数概率、奖励、有效位和终局。比对在计时结束后进行。没有反向传播、参数更新或权重写盘。
- `steps_per_second` 按一次同时提交算一步，剔除终局填充。`voluntary_both_per_second` 合计双方至少有两项合法选择的次数。每局只采集一个学习方的轨迹。两项均为本地模拟速度，不衡量胜率或实战正确性。

## 规则环境

```python
from pvp.rl.env import Arena
from pvp.rl.observation import unpack

arena = Arena(47, split="train", inventory="none")
views = arena.reset()
while arena.result() is None:
    actions = [int(unpack(row)[-1].argmax()) for row in views]
    views = arena.step(*actions)
print(arena.result())
```

- `reset(left=None, right=None, size=6)` 也可指定双方 1～6 个精灵编号。练习代码选第一个合法动作，仅作连通性检查。双方选择在同一步提交，双方都合法后才执行。
- `commands(side)` 返回 14 个有序命令，非法位置为 `None`。0～4 为普通技能与第五，5～9 按原队伍顺序排除当前前排，失效后保留空槽。10～13 对应药剂编号 300701、300749、300750、300751，命令写作 `item:300749`。等待时只有 0 号槽有效，终局全无效。掩码以引擎当前允许的命令和本方库存为准。
- 规则 4 所有药剂槽均禁用。支持药剂的规则 5 中，`inventory="none"` 关闭道具，`practice` 双方四药各一份，默认 `mixed` 在关闭、各一份及每方每种各 0～2 份之间等概率抽取。后两项为练习假设。库存使用独立随机流。实战导入一律按已知库存，不随机补齐。
- `report(side)` 是当前一侧的决策前事实。只暴露对手出场顺序、最近可见血条、状态、公开横幅和伤害等，未行动的指令不公开。对手切走后只保留上次观测。若能看到伤害数字和对应两次血条，按千分位取整误差保留对方体力上限区间。战中体力上限变化、连续飘字或回血可能影响推算，不写回引擎。
- `observe(side)` 编码上述事实。`unpack(row)` 依次返回 12 格精灵编号、实体特征、12×5 技能编号、技能特征、上下文和 14 位动作掩码。`setup`、`group_ids`、`battle` 和完整日志供裁判与回放复核，不能交给策略。

## 单侧战报

```python
from pvp.rl.reports import encode_report

row = encode_report({
    "turn": 4,
    "me": {"uid": 4950, "hp": 857, "max": 957},
    "enemy": {"uid": 4422, "pct": 100.0, "revealed": [28090, 28091]},
    "skills": [{"slot": 2, "id": 29466, "pp": 4, "max_pp": 5}],
})
```

只传决策前已知事实。缺失值省略或设为 `null`。上例没有可靠动作表，仅能估计结局。所有编号必须来自标准名单。不要把回合结束后的读数、双方本回合选择、结局、随机种子、未公开的配招、面板或库存放入输入。

| 字段 | 含义 |
| --- | --- |
| 固定字段 | `turn` 为 1～50，`me`、`enemy` 各有 `uid`。可选 `bench`、`enemy_bench` 各至多五个同侧单位。后备顺序排除前排，前排可用 `position` 指示其在完整列表中从零开始的位置，默认首位。 |
| 双方可见 | `pct` 为百分数，`lead` 为钺、御或空，`condition` 取 unknown、normal、controlled、immune，`status` 是状态名列表，`stages` 是能力等级表，`last_used` 为上一步确实公开的技能。对方 `revealed` 按首次公开顺序列出技能编号。`hits` 可列出最多 16 笔同一体力池的观测，每笔为前后血条千分数和伤害值。 |
| 仅我方 | `hp`、`max`、`panel`、`resist`、`shield`、`cover`、`reserve_hp`、`skills`。技能从 1 开始编号，允许稀疏槽位，顶层 `skills` 是 `me.skills` 的简写。绝不按默认技能或最大 PP 补齐缺失读数。 |
| 动作 | `mask` 是 14 位零一或布尔列表。`inventory` 按药剂编号给出本方数量，数字字符串键也可。只有库存明确为正才可勾选药物。旧十位掩码要求四项库存明确为零。缺少合法目标或掩码不完整时清空建议。`own_last_item`、`foe_last_item` 为上一步公开的药剂编号，不读取对方库存。 |
| 时序 | `replacement`、`wait` 是布尔值。上步双方公开出招时传 `first` 为 me 或 enemy，仅在基础先制相同的情况下记录出手顺序。一次补位也是一次决策。 |

## 按战报更新结局估计

仅在有同版可信的本地模型时使用。加载和预测需要 NumPy 与 PyTorch。每一局的每一侧独立保存 GRU 状态，更换局或观察侧时重置为 `None`。画面重复时不重复推进，纠错时从更正处以前的状态重算，避免把未来信息写回早先的预测。

```python
from pvp.rl.inference import Predictor

predictor = Predictor.from_checkpoint(".cache/run/policy.pt", device="cpu")
state = None
for report in reports_in_decision_order:
    result = predictor.predict(report, state)
    state = result.state
    print(result.win, result.draw, result.loss, result.calibrated)
    if result.probabilities is not None:
        print(result.probabilities)
```

- 策略网络共享精灵、技能编码，用 256 维单向 GRU 保存同一侧的历史。掩码后输出 14 个动作概率，禁用槽概率为零。全空或不完整的动作表返回 `probabilities=None`。
- `value` 估计折扣后的训练回报。另一个分类头以完整对局的胜、平、负为监督目标，`outcome_logits` 按负、平、胜排列，概率属性分别为 `loss`、`draw`、`win`。平局单列。随机初始权重只用于测试，`predictor.trained` 为假时不应展示为胜率。
- `from_checkpoint(..., calibration="…/calibration.json")` 只接受当前版本和同一模型文件在验证集上得到的温度。每局总权重相同，避免长局压过短局。记录三分类负对数似然、Brier 分数、胜率的 Brier 与十组校准误差。`calibrated=True` 仅表示套用了离线验证温度。模拟规则、对手与战报完整程度改变时，这些概率仍需重新评估。
- 模型加载校验分组、标准数据、赛季、规则实现、输入版本和动作词表。只读取可信的本地权重，使用 `torch.load(..., weights_only=True)`。权重、运行目录和私人战报均留在仓库忽略的 `.cache/`。
- `predictor.checkpoint_sha256` 与 `predictor.calibration_sha256` 记录加载时实际读取的文件摘要。未加载相应文件时为 `None`。在训练进程更新同名文件后，已经加载的预测实例仍使用之前的版本，不能混用其他版本的校准温度。

## 人工整局示范

建议先用人工控制的文字对战记录真实选择。记录器需保存初始分组、原始配置、双方每一步实际选择和人工操作者阵营。拍摄到的技能横幅无法说明没有执行的选择，画面中不完整的阵容、私有配置或 PP 不能用模拟补齐。局部视频和自动对战保留独立来源，不能改标为已确认的人工示范。

```sh
python -X utf8 -B -m tools.merge_demos .cache/human/records --output .cache/human/games.jsonl
python -X utf8 -B -m pvp.rl.demonstrations .cache/human/games.jsonl --output .cache/human/audit.json
```

验收只需要标准库，逐行检查并重算至当前规则的完整终局。整份文件通过后，输出按分组汇总的局数、来源数、观察侧数及动作类别计数。任意一行失败会指出原始行号，不产生部分结果。请把三组记录一起验收，避免同一来源跨文件重复使用。

- 每行一个 UTF-8 JSON 对象，必填 `game_id`、`source_id`、`split`、`confirmed`、`pool`、`rules_version`、`setup`、`group_ids`、`steps`、`sides`。可附 `winner`，值 0 为左胜、1 为右胜、`null` 为平局。使用去标识的稳定字符串标记对局和来源。同局只允许一行，同一来源只能在一组。只有人工复核后才设 `confirmed=true`。此标记来自记录者，复算只能核验记录与规则的一致性。
- 新记录建议写入顶层 `fingerprint`，值由 `pvp.rl.artifacts.fingerprint()` 生成。存在时须与当前标准引擎、赛季、数据和输入实现一致。同一规则版本内的修订也可能改变结果。无此字段的旧记录仍需通过全局重算。种子为非负 64 位整数，不能用负号重复收录同一局。
- `pool` 取 `"standard"`。在开始游戏前指定 `split` 为 `train`、`validation` 或 `test`。`setup` 采用标准 `Match.setup`，含 `left`、`right`、`seed`、`host` 和当前的 `rules_version`，可附双方实际 `inventory`，缺省无药。使用默认 50 回合、随机同速和房主先结算回合结束。每方 1～6 只。
- `group_ids` 由左右两队各自按队伍位置排列的组号列表组成。每个队员字典必须与 `member(sampler.build(uid, group_id))` 完全一致。
- `steps` 中每一项的 `left`、`right` 是技能编号整数、`"switch:1"` 这样的换人命令、`"item:300749"` 这样的药剂命令或 `"wait"`。补位单列一步，可附 `turn` 和 `decision` 供重算校对。`sides` 取 `[0]`、`[1]` 或 `[0, 1]`，只列确由人操作的侧。
- Python 接口 `validate_game(row)` 和 `read_games(path)` 分别返回已检查的 `Game` 与列表，失败抛出 `ValueError`。访问 `game.episodes` 时，在读取本步命令之前生成相应阵营的观测。每一侧是独立的时序样本，属于同一局。每个样本的 `arrays()` 给出输入序列、动作槽序列和终局标签，模型只能读取第一项。

### 多人来源与跨文件隔离

- 先按玩家或共同操作的参与者分配固定分组。每个来源使用稳定的匿名码，同一来源可以在同一组录入多局。局号只标识一局。检查时按 Unicode NFKC 归一化并忽略大小写。更换匿名码会使同一来源难以识别，双人局也需在记录前排除已进入其他分组的参与者。
- 先用总控的 `tools.merge_demos` 联合验收所有目录，输出放在输入目录以外。建议训练、验证和最终测试共用同一份总文件。单独运行两次评估不会相互登记新来源，两份仅用于评估的文件仍需一起验收。
- 人工训练时，本地配置与权重的 `provenance.human_assignments` 按组保存匿名来源码和局号的加盐摘要。摘要不含明文标识、动作、战报或结局。控制台只打印汇总摘要。新模型通过 `--initial` 继承原有归属，再模仿、检查输入或比对留出动作前会拒绝跨组重用。摘要用于一致性检查，不能证明真实身份。模型、配置及日志仍需留在本地。
- 缺少该字段的同版旧模型仍可推理。若旧模型有人工模仿记录，只有与原联合示范文件摘要完全吻合时才能重新核对人工来源。旧权重无法核验的人工训练历史会沿用到后续模型，不能据此声称留出人工对局独立。

## 检查安装和运行准备

推荐 CPython 3.12。独立抽样、数据审计和人工示范校验支持 Python 3.10+ 标准库。训练环境单独安装依赖，源码单测会按可用依赖选择测试。

```sh
python -m pip install -r pvp/rl/requirements.txt
python -X utf8 -B -m pvp.rl.selfcheck
python -X utf8 -B -m pvp.rl.selfcheck --torch
python -X utf8 -B -m pvp.rl.train .cache/run --updates 100 --dry-run
python -X utf8 -B -m unittest tests.pvp.test_rl_env tests.pvp.test_rl_learning tests.pvp.test_rl_pipeline tests.pvp.test_rl_preflight tests.pvp.test_rl_itemcheck -q
```

- 首条自检核对配置分组和来源，输出当前赛季是否在日期范围内、特征版本及依赖可用性。历史赛季仍可按固定快照复现。加 `--torch` 后，用 4 条手写决策检查前向、合法掩码、临时权重加载和随机流恢复，参数不更新。Apple Silicon 可试 `--torch --device mps`。
- 单独运行 `python -X utf8 -B -m pvp.rl.selfcheck --optimizer-smoke` 会用同样的合成输入做**一次**小批量优化并核对保存恢复。临时文件退出时清除，无模型交付。该项与正式训练分开。
- `--dry-run` 验证参数、输入文件、规则和检查点兼容性，仅打印计划，不写运行目录。正式命令必须显式给定目标累计 `--updates`。如需先验证人工示范文件，可在同一条命令附加 `--demonstrations .cache/human/games.jsonl`。

## 一条命令预检训练计划

第一次可直接运行第一条。其余命令分别检查拟用的空目录与设备、联合人工语料与无标签战报、已有训练断点。各自独立运行。

```sh
python -X utf8 -B -m pvp.rl.preflight
python -X utf8 -B -m pvp.rl.preflight .cache/run --device cpu --workers 2 --updates 100 --output .cache/preview.json
python -X utf8 -B -m pvp.rl.preflight .cache/run --demonstrations .cache/human/games.jsonl --reports .cache/visible.jsonl
python -X utf8 -B -m pvp.rl.preflight .cache/run --resume --updates 100
```

预检复用 `train` 的参数、默认值、来源与断点检查。在目标设备创建内存模型和 AdamW，核对神经网络参数前后相同。**不反向传播、不更新参数、不落盘权重、不写训练目录。** 机器可读 JSON 送标准输出，中文摘要送标准错误。可额外用 `--output` 保存新 JSON 文件，位置须在计划的运行目录之外。重复文件、目录冲突不会覆盖旧资料。

- 退出码 0 表示本次检查通过，仍可能有 `warnings`。退出码 1 的 `blockers` 列出遇到的错误，例如依赖或设备不可用、检查点不兼容、训练示范校验失败、轨迹非法、没有自主选择、回报重算不一致或损失非有限。命令行语法错误返回 2。
- 默认种子 47、CPU、32 局、每小批 8 局，按真实训练流程抽一个对手并交替学习方座位。目标轮数只用于检查能否接续，即使给出 `--updates 100` 也只采一批、计算一遍各小批的前向损失。预检单独省略 `--updates` 时以现有进度加一为目标。仅检查行为克隆用 `--updates 0 --demonstrations …`。另有模仿轮次待执行时只能预览当前网络，后续真实选择会改变。
- 默认只抽 `train`。共享的 `core.jsonl` 由抽样器核对配置来源、分享号和分组。仅展开训练配置，`data.training_fingerprint` 只代表这一范围。显式恢复断点、核对初始模型或带全局指纹的示范时会核对全版本静态配置。任何路径都不生成验证或测试对局。联合示范文件按完整字节核验摘要，非训练行仅检查头部和匿名来源归属，不重算其动作和结局。完整验收仍用 `tools.merge_demos` 或 `pvp.rl.demonstrations`。
- 无人工示范、未覆盖的技能或药剂、胜平负类别不齐、赛季快照过期、可见战报不可用等均为质量提醒。可见战报不作训练输入。省略 RUN 时不检查输出目录。预检不取写锁，不能证明训练时仍有写权限、磁盘空间或足够的反向传播内存，也不能据此发布胜率。

| 报告字段 | 如何解读 |
| --- | --- |
| `simulation` 与 `human` | 分别统计模拟学习方、经确认的人工操作方，已去掉终局后填充。`outcomes_by_side` 以学习方视角计算，每局若双方都由人操作，共两个标签。`forward` 记录实际参与策略损失的步数、前向小批数和损失。仅用于排错。 |
| `slots` 与 `actions` | 14 槽分别给出合法和选中次数、占全部决策的比例、合法时被选中的比例及有自主选择时的计数。无分母写 `null`。槽 0 兼容等待，`actions` 将等待、技能、主动换人、补位和药剂分开。 |
| `items` 与 `effects` | 后验独立重放，区分选药、扣库存、未执行、已使用但未观察到收益。按出招前缺血、缺 PP、受控、异常、负能力等级分别统计需求步数、药物可用步数及其中的选择数。只在药剂阶段核对体力和 PP 净增量、解除状态数或恢复的能力项数。解控属于解除异常，同次用药可触发多项，不应相加当作使用总数。 |
| `by_starting_inventory` | 按学习方开局无药、四种各一、其他实际数量分组。随机库存恰好全为一也算各一。只表示采样覆盖。 |
| `input_gaps` | 每项为无标签真实战报缺失率减本批对应视角缺失率。正值表示实战输入更少。`simulation_bars` 和 `human_bars` 使用同一批的最简血条投影。合法动作表不可靠时仅能预测结局。 |
| `throughput` 与 `latency_ms` | 采样吞吐不含重算与前向损失。`trajectory_bytes` 仅含轨迹数组，不能直接当作训练峰值内存。完整战报和血条战报分别预热后计时，可用 `--iterations` 调整测量次数。 |

## 药剂场景与学习信号

```sh
python -X utf8 -B -m pvp.rl.itemcheck --output .cache/itemcheck.json
python -X utf8 -B -m pvp.rl.itemcheck --seed 47 --batches 4 --episodes 8 --output .cache/itemcheck-four.json
```

两条命令均只用标准训练组，不更新模型或保存权重。第一条检查一批 8 局，第二条分别以 47 至 50 为种子独立检查四批，定向对照只做一次。默认每个种子单独初始化临时网络。可加 `--model .cache/run/policy.pt` 保持同一可信模型，支持 `--device` 和 `--workers`。程序不会把模拟操作当成人工示范。

1. **定向对照**。`cases` 在训练池内找正常出招可达的健康、受伤、缺 PP、受控、其他异常及能力下降状态。双方优先从自己合法的技能中随机选取，没有可用技能时从非药剂槽中选择。未修改体力、状态或技能 PP。默认查 8 个开局各前 6 步，优先保留同时缺口较少、前缀较短的场景。可用 `--search-openings`、`--search-steps` 调整。没有找到时 `coverage_complete` 为假，不补造样本。
2. **动作与库存**。以相同种子、座位、指令前缀和对手当步选择，对照非药指令与不同药剂。默认双方四药各一。另复算本方零库存和库存未知两种输入，前者禁用药槽，后者与声称可用药的动作表冲突时仅允许结局推理。`policy_probabilities` 为实际 GRU 单侧预测，逐步与整段重算交叉核对。`exploration_probabilities` 为单独的覆盖参考，合法动作各有一份权重，每满足一种可改善的需求，相关药再加一份，控制与异常不重复计算。默认训练策略不使用这组权重。
3. **药效与续局**。`consumed` 核实扣库存。`gains` 记录药剂阶段实际体力、PP 净增量和移除的异常、控制及负能力项数。控制也计入异常。一次用药可能有多种效果，受控时补了 PP 也不代表解控。其后双方各按自己可见输入使用 `balanced` 续到终局。`outcome_delta` 是用药分支相对非药分支的终局分差，胜、平、负分别记 1、0、−1。`public_change_delta` 只是当步公开势能变化的差。分支会改变后续行动和随机数消耗，不能据此指定最优操作。
4. **独立训练流**。`--inventory` 只影响原采样器生成的整局，默认 `practice`，可换 `mixed` 或 `none`。首批详情在 `simulation`，分批和合计在 `sample_summary`。干预分支的指令、药效和结局不进入训练流。统计按 14 个动作槽和实际需求拆分，重点看 `at_need` 中可自主选择对应药物的步数 `available` 与实际自主选择次数 `n`。`effective` 是药剂阶段可观察到的变化次数，包含强制选择。
5. **信号解释**。每个已选自主动作在采样策略处、PPO 概率比为 1 时，单步收益项对该动作 logit 的导数是 `A × (1 − p)`，其中 A 与训练中的优势值一致，p 为现场已选动作概率。按正、负和绝对值均值统计，仅做代数计算。未计熵、价值、其他动作、批平均或参数共享的影响。非零仅说明这一选择能对出招项产生信号，不能证明已学会何时用药。不得将演示分支写为最佳标签或正式评测。

## 指定对手的换边诊断

以下命令不创建优化器、检查点或训练目录。输出为去标识的 JSON 摘要，省略 `--output` 时只打印。重复写入同名文件会报错。

```sh
python -X utf8 -B -m pvp.rl.diagnose --pairs 8 --batch 4 --workers 1 --iterations 50 --output .cache/preflight.json
python -X utf8 -B -m pvp.rl.diagnose --pairs 8 --batch 4 --workers 2 --against self --output .cache/preflight-self.json
```

默认以种子 47 初始化临时网络，面对只看单侧信息的 `balanced` 基线。也可指定 `--against random`、`--against damage` 或 `--against self`。已有可信的兼容权重时可加 `--model .cache/run/policy.pt`。诊断不访问验证或测试分组的策略结果，不报胜率，不拟合温度。结束时核对每个参数和数据指纹均未改变。

| 摘要字段 | 统计口径与使用边界 |
| --- | --- |
| `sampling` | 每个独立种子只统计一次双方共 12 个位置。两局对调学习方座位，分别与独立重建的开局逐项核对。`group_frequency` 的键是配置被抽中的次数，值是配置数，键 0 表示本批漏采。留意不可用精灵和仅有一个训练配置的精灵。后者可能让网络记住精灵编号对应的面板。 |
| `simulation` | 走真实采样通路，仅使用标准训练分组。只统计学习方的有效决策，不含终局后填充。`full` 含已选技能、换人、各药剂和等待数量。`bars` 从同一步投影，仅反映字段缺失。指定对手覆盖整个诊断批次。`training_opponent_percent` 另列正式训练中每次 PPO 更新抽取各类对手的目标占比。 |
| `latency_ms` | 单条相同开局战报预热 5 次后，重复更新独立的全量和血条视角。记录中位数、95 分位和本次最大值。包含战报编码、GRU、概率及状态转回 CPU，不含截屏、识别、加载和画面刷新。 |
| `throughput` | 包含开局、双方出招、模拟结算和轨迹收集。计时不含事后统计、核对、反向传播与写盘。每步是双方一次同时决策或补位。填充会消耗时间但不计入步数。小批次、进程启动和硬件负载均会改变结果，不能直接外推正式训练时长。 |
| `human` | 可选 `--demonstrations .cache/human/games.jsonl`。全文件先重算，统计仅限已确认的 train 整局与指定人工阵营。两侧都由人操作时计一局、两个视角。检查两侧占比、来源集中度、自选动作数。来源和视角数不能代表独立玩家人数。模型看到的是由文字模拟器重建的单侧输入。 |
| `reports` | 可选 `--reports .cache/visible.jsonl`，每行一个可直接传入 `encode_report` 的字典，仅做观察覆盖检查。没有时间序列拼接、动作或结局标签，不写入示范、采样、评测和校准。局部录像可以使用这个入口。 |

`missing` 按单侧决策记录字段缺失条数与比例。`own_skills`、`own_pp` 和 `inventory` 分别要求五个技能编号、五个 PP 和四个本方库存均已知。`mask` 表示无可靠动作表。`histograms` 保留每步可见人数、已公开敌方技能数、己方已知技能数及合法动作数的分布。没有提供真实战报或人工数据时对应字段为 `null`，不能据模拟观测的完整性推断真实读屏准确率。

## 训练流程与断点

**以下命令会更新权重。** 仅在规则及数据获准用于训练后执行。当前规则仍有实战差异。示例给出流程，不代表超参数已经调优或结果达到实战要求。

```sh
# 有符合协议的人工示范时，先进行 3 轮行为克隆，再接续自博弈
python -X utf8 -B -m pvp.rl.train .cache/run --updates 0 --demonstrations .cache/human/games.jsonl --imitate 3
python -X utf8 -B -m pvp.rl.train .cache/run --resume --updates 100 --workers 4

# 没有完整人工对局时，可在另一个空目录以单侧基线和自博弈开始
python -X utf8 -B -m pvp.rl.train .cache/selfplay --updates 100 --workers 4 --episodes 32 --batch 8 --seed 47
```

1. `--demonstrations` 先验收整份文件，优化只读其中的 `train`。每批按整局抽取，仅监督人工操作者明确选择的命令。每一侧的历史从零开始。可直接配合正的 `--updates` 连续执行行为克隆和 PPO。模仿中途续跑要重新指定完全相同的文件。
2. 自博弈按完整 6 对 6 对局取样。每次更新按 5%、10%、20%、20%、45% 选择随机合法动作、最高伤害、兼顾解控与恢复、当前模型和历史模型。固定对手只使用同样的单侧信息。前两个基线很弱，三者都不是实战水平标尺。
3. 历史池默认最多 8 份冻结快照，每 5 次 PPO 更新加入一次，超出容量移除最早的一份。PFSP 按当前学习方对该快照的得分取样，一胜得 1，平局得 0.5，加一平滑后得分率为 `p=(1+得分)/(2+局数)`。抽取权重为 `max(0.05,(1-p)²)`。当前模型和历史对手的 GRU 记忆始终独立。
4. 每个批次按整局打乱，时间顺序不动。每列截止真实终局，之后的填充不参与损失。终局回报为胜 +1、平 0、负 −1。按双方累计可见血条缺口之差的 0.15 倍构造势函数，补偿项为 `0.997 × 下一状态势值 − 当前势值`，终局势值归零。GAE 的 λ 为 0.96。等待和唯一可选动作不参与出招损失，保留价值与结局监督。
   人工示范的价值目标按同一奖励计算，等于 `0.997 ** 剩余步数 × 终局回报 − 当前势值`。势值和胜平负只用于监督，不放进策略输入。
5. 默认对同一批轨迹做 3 轮 PPO，裁剪比例 0.2、熵系数 0.012、学习率 0.0004、梯度范数上限 0.5。近似 KL 超过 0.03 提前停止当前更新剩余的小批次。结局分类按每局等权，额外用双方前排名称、体力及回合数的简化输入辅助训练。该分支权重由 `--sparse-weight` 控制，不参与出招选择。
6. 默认单进程 CPU。多进程用 spawn，仅子进程模拟规则，网络和优化器均留在主进程。默认 CPU 为复现基准。可显式选 `--device mps` 或 `--device cuda`，依赖对应硬件和可用算子。设备或运行库变化后不能假定逐位一致。

| 文件 | 用途 |
| --- | --- |
| `config.json` | 固定规则、赛季、程序与来源指纹、超参数和运行库版本。 |
| `metrics.jsonl` | 每轮记录胜平负、双方换边后学习方的得分、各槽使用数、采样吞吐、PPO 损失、熵、KL、价值误差、分类误差、梯度范数和历史池权重。训练得分受采样对手分布影响。 |
| `state.pt` | 完整断点，含模型、优化器、历史池、随机状态、轮次和指标文件已提交部分的长度与摘要。默认每次 PPO 更新及每轮模仿原子保存。可调 `--save-every`。异常中止后从最近已完成的断点恢复，后续未提交指标另存，不接在新日志中重复计数。 |
| `policy.pt` | 仅推理用的权重和来源元数据。用 `--initial` 可在新目录只载入兼容的已训练权重，重新开始优化器、对手池和计数。 |

`--resume` 继承原超参数，可调整工作进程数、保存间隔和目标累计轮数。数据、模型、程序或已提交的指标前缀不匹配时拒绝恢复。每个目录同时只允许一个写入进程。

### 动作与药剂计数

`legal_counts` 和 `action_counts` 是严格对应 14 个动作槽的合法次数与选择次数，槽 0 包括补位时的等待。按药剂编号查看 `item_selections`。训练和评测的统计范围如下。

- PPO 日志和对手评测只计学习方的有效步，包含唯一合法动作，不计终局填充。旧字段 `item_uses` 延续已选药剂总次数的口径。每种药的选择次数等于实际扣库存 `item_activations` 加未执行 `item_cancellations`。两项根据双方提交后的本方库存及公开用药消息核对，不进入网络输入。
- 行为克隆日志仅统计参与模仿的自主决策。留出人工评估用同样口径，`targets` 为指定玩家指令，`predictions` 为策略首选。联合示范验收的 `commands` 和 `item_selections` 统计指定玩家的所有已确认命令。
- 扣了药也可能没有实际收益。用训练预检的 `effects` 核对药剂阶段的具体变化。技能 PP 上限为零时不计作可补 PP 的缺口。新增统计属于训练程序版本的一部分，旧断点需在原程序下接续。

### 只读检查或重新导出

若进程在提交 `state.pt` 后、发布 `policy.pt` 前退出，可在原运行环境核对断点并单独导出。下面两个命令都不执行优化。第二条只创建显式指定的新文件。

```sh
python -X utf8 -B -m pvp.rl.checkpoint .cache/run
python -X utf8 -B -m pvp.rl.checkpoint .cache/run --export .cache/recovered.pt
```

- 核对配置、规则和训练程序指纹、Python 和依赖版本、原训练设备、随机流、当前和历史网络、AdamW 参数与动量。指标校验包含已提交部分的摘要、初始配置、模仿及 PPO 进度和累计步数。未提交的尾部字节数记作 `uncommitted_bytes`，检查时不改写原文件。
- `policy_status` 取 `current`（与断点参数和元数据一致）、`different`（版本兼容但内容不同）、`missing` 或 `invalid`。缺少独立策略文件时仍可从完整断点恢复。若断点、已提交日志或运行环境本身不兼容，停止导出。
- 导出文件仅含推理参数与原有元数据，重新读取后逐项核对。保留 `quick` 或 `smoke` 等标记。若导出的文件摘要与旧校准记录不一致，需重新用验证分组校准。不要把恢复导出当作额外训练轮次。

快速试运行应显式使用 `--purpose quick`，它会把权重标成试验用途。检查点以 `provenance.purpose` 区分 training、quick、smoke 和 untrained。只有 training 且具有正的更新或模仿轮数才设置 `Predictor.trained=True`。这项标记只说明训练流程，不能证明效果已验收。

## 换边评估、校准与复盘

先在验证集选择策略和校准温度。确定最终模型、对手和库存方案后再执行独立测试。测试分组不能用于拟合温度、挑选模型或训练。评估与复盘不更新权重。

```sh
python -X utf8 -B -m pvp.rl.eval .cache/run/policy.pt --split validation --against random damage balanced --pairs 32 --workers 2 --output .cache/validation.json --fit-temperature .cache/temperature.json
python -X utf8 -B -m pvp.rl.eval .cache/run/policy.pt --split test --against random damage balanced --pairs 32 --workers 2 --output .cache/test.json --calibration .cache/temperature.json
python -X utf8 -B -m pvp.rl.demo .cache/run/policy.pt .cache/example.json --against balanced --side 1 --inventory practice --calibration .cache/temperature.json
```

- `--against` 也接受同一规则、赛季、动作表和特征版本的策略文件。`--pairs 32` 会对每个对手使用 32 个独立种子，每个种子跑两局。两局的阵容、面板、库存、房主与引擎种子相同，策略换座位。神经网络均按合法动作最高概率选择，随机基线用独立的固定随机流。
- 报告区分纯胜率和计平局半分的得分。按原始种子整对重采样 2,000 次，记录均值得分和胜率的 95% 自助区间。单对不报区间。样本少或种子结果高度重复时区间可能退化。报告还列出座位得分、逐局结果和单侧网络推理耗时的中位数与 95 分位。耗时含概率转回 CPU，不含读屏与规则结算。
- 完整视角 `full` 和仅有两方名称与血条的 `bars` 在同一时点独立推进 GRU。两者共享同一批对局与终局标签，行动由完整视角选择。分别报告校准前后的分类指标，按单局总权重相同计算。拟合只接受验证分组、已训练权重和至少两种终局。校准输出记录样本所覆盖的结局类别。拟合时看到的分数不能替代独立测试。
- 仅有血条时，可调用 `Predictor.from_checkpoint(path, calibration=calibration, view="bars")`，保留双方前排名、己方当前体力与上限、敌方血条和回合。两侧前排固定在各侧第一个位置，克制关系仅由精灵编号推导，不沿用队伍位置或额外的变系信息。此视角只输出结局估计。切换视角时重新从各自的第一条记录更新，不要共用隐藏状态。
- 评估附加 `--demonstrations .cache/human/games.jsonl` 时，额外按当前留出分组计算人工自选动作的交叉熵、首选和前三命中率。没有自主选择的步骤另计。人工示范不参与这里的概率校准。
- 复盘输出普通 `Match` 格式的 `example.json`，以及单侧的 `example.moves.json`，后者按每步列出可选命令、概率与结局预测。策略局与独立审计局逐步比对状态和随机流，回放落盘后再次复算。以相同的 `--seed`、`--inventory`、`--against`、`--split` 和 `--side` 可定位对应评估局。每个种子的 0 侧排在 1 侧之前。
- 诊断流程可附加 `--diagnostic` 在 validation 使用快速实验或随机权重，报告中保留 `diagnostic=true`。该模式不能使用测试分组或拟合校准参数。重复输出同名报告或回放会报错，请另取文件名。
