# 玩家可见回合战报

[输入模块](../liveboard/battle_report/)读取有阵营标签的中文战报、看板已确认的观测行，或 [reader.decode](../liveboard/reader.py) 输出的帧。只用 Python 标准库和项目已有的图鉴、看板代码。模块不采集窗口、不操作游戏、不调用模型、不改对战规则，不将观测写入训练集。

## 先选入口

| 已有输入 | 单次读取 | 同一局连续输入 |
| --- | --- | --- |
| 玩家可见战报文字或已识别文本 | `parse_report(text, turn=None, source='text')` | `report.push_text(text, turn=None, source='text', seq=None)` |
| [Session](../liveboard/session.py) 的稳定行、网页 `battle-screen-v1` 或对应 JSONL 反序列化的字典 | `parse_row(row)` | `report.push_row(row, row_id=None, seq=None)` |
| 已解码、尚未连续帧确认的 HUD 字典 | 单张截图使用 `report.push_frame(data, source='image')` | `report.push_frame(data, source='live', seq=None)`，录屏使用 `source='video'` |

除第一个参数外均按关键字传参。每局创建一个 `BattleReport()`，换局调用 `reset()`。已有 Session 时直接读稳定行，同一套 HUD 只走一种入口。三个 `push_*` 方法都返回本次新增或更新的事件列表。按局内 `event_id` 覆盖同编号记录，可以将同一局的文字补录与 HUD 观测合并。

```python
from liveboard.battle_report import BattleReport, parse_report, parse_row

report = BattleReport()
log = {}
for seq, text in enumerate([
    '第4回合 对方释放静默（待核）',
    '第4回合 对方天奔流·东辉释放静默；我方红伤−204',
    '第4回合 对方天奔流·东辉释放静默；我方红伤−204',
]):
    for event in report.push_text(text, seq=seq):
        log[event['event_id']] = event

assert len(log) == 2
assert log[1]['skill_id'] == 36141 and log[1]['confidence'] == 'observed'
assert log[2]['side'] == 'me' and log[2]['amount'] == 204
assert parse_report('我方使用修', turn=5)[0]['item_id'] == 300749
assert parse_row({'turn': 5, 'enemy': {'pct': 56.8}})[0]['pct'] == 56.8
```

桌面版可在现有 `session.push(...)` 返回 `added` 或 `updated` 时调用下行。后者可能只在原行末尾追加一笔横幅、伤害或回复，行号不变。校对改写历史后，清空并按原行号重新读入该局。

```python
updates = report.push_row(session.last, row_id=len(session.rows) - 1)
```

- `report.visible` 返回最近一次输入中最后一个有效回合的读数副本，不含事件编号。它只覆盖这一条输入。缺失字段保持未知，遮挡、无法解析或等待确认时可能为空。连续读取同一条稳定记录时，记录仍包含本行已确认过的横幅和飘字。
- `report.turn` 是最近接受的回合号。`report.events` 返回带编号的整局历史副本，包含待核记录。不能从历史恢复当前缺失的血量、状态、PP 或精灵身份。
- `seq` 是整局输入的非负递增序号。传入时拒绝相同或倒退的序号。回合倒退、行号倒退、网页视频的 `media_time` 倒退也会被忽略。无行号时使用带时区的 ISO 时间 `at`。连续导入 JSONL 推荐使用行下标，避免把同毫秒内的两条观测合并。行号和时间都缺失时，同回合按同一行处理。
- 文本窗口按回合分组，滚动时去除前后重叠的状态读数。出招、药剂、换人和飘字按回合、侧别、名称或数值及出现次数去重。稳定行能保留同额多段和不同记录的重现。独立文本中没有行号，分两次只看到相同的一行时会合并，无法判断是否又释放了一次。候选事件得到确认、或已见技能补到精确编号时复用原事件编号。
- 原始帧沿用 Session 连续两帧确认与持续横幅去重。单图直接读取。丢失 HUD 时传入 `None` 打断确认。输入顺序只表示观察顺序，同一帧中的动作无法确定先后。

## 事件含义

每条都有 `turn`（1 至 999）、`side`（`me` 或 `enemy`）、`kind`、`source` 和 `confidence`。只做单次解析时没有 `event_id`。

| kind | 字段及边界 |
| --- | --- |
| `active` | 场上名称 `name`，可选 `pet_id`、队内 `slot`（1 至 6）。两次出现不同名称无法确定玩家主动换人或被动补位。 |
| `switch` | 文本明确换上或派出，`name` 为新精灵，图鉴精确匹配时可有 `pet_id`。 |
| `skill` | `name`，可选 `owner`。只有精灵与技能组合精确且编号唯一时才附 `skill_id`。横幅不证明玩家主动选择、命中或效果生效。 |
| `item` | `item_id` 和 `name`。只记明确使用，不自动写入药效、库存或冷却。 |
| `damage`、`heal` | `side` 为承受方，`amount` 为数值绝对值。伤害另有 `color`（`red`、`pink`、`true`）。明确红伤 −0 保留 0，缺字不补零。现有桌面飘字采集只提交正数，零值需有明确文本或结构化记录。 |
| `hp` | 我方为实读 `hp` 和 `max_hp`，对方为实读 `pct` 和可选小数位数 `digits`。忽略估算上限、净扣血和摘要。 |
| `pp` | `pp` 和 `slot`（技能槽 1 至 5）或 `name`。HUD 需成对确认 `pp/max_pp`，近似技能名不绑定。文本可只给余量，不补上限。PP 变化不生成出招。 |
| `condition` | `condition` 为 `controlled`、`normal` 或 `immune`。只读明确状态，图标相似度提示单独留在看板。 |

`observed` 表示从指定输入直接读到。它可能有识别错误，也不能证明正式服机制。`candidate` 保留疑似、近似匹配、身份待核、预览等信息。调用方应逐项检查置信等级和来源。图鉴只为文字核对提供词表，120 只中的命中不改变标准 24 只范围。两类记录均不作为自动训练或正式评测依据。

### 文本示例

每条信息写明我方或对方，支持己方和敌方。用换行、分号或逗号分隔。回合可由同一段文字内的标题或调用参数给出，不沿用上次调用的回合。残缺回合标题会中断继承。下列为语法示例。

```text
第4回合 对方天奔流·东辉释放静默；我方受到红伤204
我方技能1 PP 0/5；我方瀚·星火灼夜 PP 4；对方疑似受控
第5回合 我方使用全能恢复；对方换上无极圣武
```

四药按 [SeerAPI 固定提交 4c7b35c4](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/item/id/shards/0002.json) 核对。支持全名、短名和编号。名称和编号同时提供时须一致。

| 编号 | 全名 | 短名 |
| --- | --- | --- |
| 300701 | 全能恢复药剂 | 全能恢复 |
| 300749 | 修的神奇药水 | 修 |
| 300750 | 龙的振奋药水 | 龙 |
| 300751 | 雷诺的急救包 | 雷诺 |

## 离线验证

```sh
python3 -X utf8 -B -m unittest tests.liveboard.test_battle_report tests.liveboard.test_battle_report_replay -v
```

- [首局八回合](../replays/field/README.md)按既有人工转录回测。双方 16 次横幅、16 个回合末血条、40 个我方 PP 余量及 5 次明确红伤均与记录一致。第 4 回合我方红伤 204，第 5 回合星火 PP 仍为 4，第 6 回合两格归零，第 8 回合我方红伤 0。技能编号只用于转回图鉴名称，未补写屏幕未记录的 PP 上限或槽号。
- [公开预览横幅](../replays/banners.jsonl)涉及 84 局共 281 条。271 条有回合提示，全部保留为候选。其余 10 条缺回合号，跳过。回测使用已有转录，无法衡量原视频 OCR 准确率。
- 接入测试覆盖合成 OCR 词块、连续帧、跨回合持续飘字、同额多段、换人返场、倒退及校对。未验证正式服、Windows 原生采集或新的视频像素。
