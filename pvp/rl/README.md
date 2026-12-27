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

[赛季表](banlist.json)摘录自 [SeerAPI 固定分片](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/peak_pool/id/shards/0000.json)，资源版本 `73edecd4`，北京时间 2026-12-11 10:00 至 2027-01-08 10:00。按同组最多允许的精灵数筛选，每队独立打乱后依次取合法编号。模拟的是固定版本下的练习分布，未按真实出场率、阵容协同或 BP 流程取样。换赛季时需要显式复核来源及分组。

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

## 人工整局示范

建议先用人工控制的文字对战记录真实选择。记录器需保存初始分组、原始配置、双方每一步实际选择和人工操作者阵营。拍摄到的技能横幅无法说明没有执行的选择，画面中不完整的阵容、私有配置或 PP 不能用模拟补齐。局部视频和自动对战保留独立来源，不能改标为已确认的人工示范。

```sh
python -X utf8 -B -m pvp.rl.demonstrations .cache/human/games.jsonl --output .cache/human/audit.json
```

验收只需要标准库，逐行检查并重算至当前规则的完整终局。整份文件通过后，输出按分组汇总的局数、来源数、观察侧数及动作类别计数。任意一行失败会指出原始行号，不产生部分结果。请把三组记录一起验收，避免同一来源跨文件重复使用。

- 每行一个 UTF-8 JSON 对象，必填 `game_id`、`source_id`、`split`、`confirmed`、`pool`、`rules_version`、`setup`、`group_ids`、`steps`、`sides`。可附 `winner`，值 0 为左胜、1 为右胜、`null` 为平局。使用去标识的稳定字符串标记对局和来源。同局只允许一行，同一来源只能在一组。只有人工复核后才设 `confirmed=true`。此标记来自记录者，复算只能核验记录与规则的一致性。
- `pool` 取 `"standard"`。在开始游戏前指定 `split` 为 `train`、`validation` 或 `test`。`setup` 采用标准 `Match.setup`，含 `left`、`right`、`seed`、`host` 和当前的 `rules_version`，可附双方实际 `inventory`，缺省无药。使用默认 50 回合、随机同速和房主先结算回合结束。每方 1～6 只。
- `group_ids` 由左右两队各自按队伍位置排列的组号列表组成。每个队员字典必须与 `member(sampler.build(uid, group_id))` 完全一致。
- `steps` 中每一项的 `left`、`right` 是技能编号整数、`"switch:1"` 这样的换人命令、`"item:300749"` 这样的药剂命令或 `"wait"`。补位单列一步，可附 `turn` 和 `decision` 供重算校对。`sides` 取 `[0]`、`[1]` 或 `[0, 1]`，只列确由人操作的侧。
- Python 接口 `validate_game(row)` 和 `read_games(path)` 分别返回已检查的 `Game` 与列表，失败抛出 `ValueError`。访问 `game.episodes` 时，在读取本步命令之前生成相应阵营的观测。每一侧是独立的时序样本，属于同一局。每个样本的 `arrays()` 给出输入序列、动作槽序列和终局标签，模型只能读取第一项。
