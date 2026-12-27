# 离线训练配置抽样

给定精灵编号，在每局开始时抽一套战前配置，换人再上场也沿用。背包配置中的性格、个体、学习力、刻印、六维和抗性来自同一条公开分享，未知套装留空。待核模式可用独立训练模板补足没有背包的精灵。模块只用 Python 3.10+ 标准库，复制整个 `training/` 即可离线使用。抽样不导入战斗引擎、看板或旧版训练器。

## 开始使用

在仓库根目录运行。命令行输出 UTF-8 JSON。用于训练时同时指定 `--standard-only --split train`。只指定标准名单仍会在全部 53 组首选配置中抽取，可能提前用到保留给验证或最终测试的配置。

```powershell
python -X utf8 -B -m training --seed 42 --standard-only --split train 4950 3056 4766 3711 4500 4946
python -X utf8 -B -m training --standard-only --split train --coverage
```

以下命令单独核对待核资料和扩展名单，仅供查询。待核配置、模板和试验精灵都不进入正式训练或评测。

```powershell
python -X utf8 -B -m training --seed 42 --standard-only --review 3414 4510 4661
python -X utf8 -B -m training --seed 42 --review 3022 3437 4377 2724
python -X utf8 -B -m training --review --no-templates --coverage
python -X utf8 -B -m training --review --coverage
```

| 可用范围 | 可抽精灵 | 配置组 | 有多套可抽 |
| --- | ---: | ---: | ---: |
| 默认，首选 | 97 / 120 | 238 | 77 |
| `--review --no-templates`，含待核背包 | 112 / 120 | 260 | 82 |
| `--review`，另允许训练模板 | 120 / 120 | 269 | 83 |
| `--standard-only`，首选 | 21 / 24 | 53 | 15 |
| `--standard-only --split train`，首选训练组 | 21 / 24 | 29 | 3 |
| `--standard-only --review` | 24 / 24 | 58 | 16 |

`standard_only` 约束精灵名单，`review` 允许待核数据。`Sampler(review=True, templates=False)` 仅使用首选和待核背包。正式训练和评测只使用标准名单的首选数据。含待核样本、训练模板或扩展精灵的实验单独记录。

```python
from training import Sampler, resistance_percentages

sampler = Sampler(seed=42, standard_only=True, split='train')
team = sampler.sample_team([4950, 3056, 4766, 3711, 4500, 4946])
opponent = sampler.sample_team([3788, 3432, 3586, 3673, 4930, 4797])
lead = team[0]
print(lead["sprite_name"], lead["group_id"], lead["base_snapshot"])
print(lead["damage_reduction_pp"], resistance_percentages(lead))
gaps = [r for r in sampler.coverage() if not r["groups"]]
```

- 调用方先确定阵容。每个进程用独立种子创建一次 `Sampler`，连续调用 `sample(id)` 或 `sample_team(ids)`。同一数据版本、种子和调用顺序可复现。两队返回的嵌套对象相互独立。
- 每只精灵内部按去重组等概率抽取。相同编号、六维、三减免、异常编号与抗性和全局加成的多份分享只计一组。单组精灵总是返回原配置。分享数不代表出场率。
- `sample_team` 保留 1～6 个编号的输入顺序。名单内无配置抛出 `MissingBuild`，名单外或长度有误抛出 `ValueError`。失败时不会返回半队或消耗随机数。阵容合法性与 BP 由调用方负责。
- `coverage()` 列出编号、名称、是否属于标准名单、可抽组数 `groups` 和来源层 `tier`。空缺时 `tier` 为 `null`，`gap` 解释首选缺失原因。启用待核后仍保留该说明。
- 双方真实配置供环境初始化。策略端应屏蔽对方未公开的面板、刷法、抗性、组号和分享号。双方每局均使用同一分组。以上两队均通过当前练习赛季的阵容检查。完整仓库可运行[训练预检](../pvp/rl/README.md#一条命令预检训练计划)，核对训练抽样和决策前观测。

## 标准名单的训练、验证和测试

仅在 `standard_only=True, review=False` 时可选 `split='train'`、`'validation'` 或 `'test'`。原有 `split='all'` 保留给独立配置查询。对战脚本只接受前三种，每局双方选自同一分组。可用 `python -B -m training --standard-only --split validation --coverage` 检查覆盖。

| 用途 | 精灵数 | 独立配置组 |
| --- | ---: | ---: |
| 训练 | 21 | 29 |
| 验证与概率校准 | 11 | 11 |
| 最终测试 | 13 | 13 |

同一精灵内按组号升序，只有一组时留给训练。两组时第一组训练，第二组按组号 UTF-8 字节的 SHA-256 首字节奇偶分入测试（奇）或验证（偶）。三组及以上的末两组依次进入验证与测试，其余训练。关联分享号不得跨组。同一精灵可出现在多个分组，未见配置与未见精灵的泛化能力应分开理解。样本池更新后需重新检查分组并重建相关模型和评测基线。

`sampler.group_ids(uid)` 查询当前分组可用的组号，`sampler.build(uid, group_id)` 只返回指定原始整套配置的独立副本，不消耗随机数。查不到精确组号会抛出 `MissingBuild`。离线模拟、单侧战报和动作接口见[策略脚本](../pvp/rl/README.md)。

### 标准名单中三只精灵的待核证据

[仓库待核池](data/review.jsonl)保留五份公开背包快照。分享号来自项目已归档的 [SEER 图鉴](https://crispww.cn/SEER/)记录。[作者的分享说明](https://www.bilibili.com/video/BV1nFG463EU8/)提到游戏内和自定义两种配置，本表只引用标为 `game_bag_share` 的记录。固定版 SeerAPI 可核对精灵、刻印与魂印条目，不能代替该玩家实际佩戴的称号或同局战斗画面。

| 精灵与分享号 | 已核对的数据 | 仍需什么证据 |
| --- | --- | --- |
| [3414 混沌魔君索伦森](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/pet/id/shards/0009.json)，2177 | 种族总和 750，[魂印 728 / EID 1011](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/soulmark/id/shards/0002.json)。原记录缺称号信息。 | 同套配置的完整称号记录，或明确显示未佩戴称号的证据。复算时暂按零加成吻合，仍无法确定实际称号。 |
| [4510 卫岳](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/pet/id/shards/0014.json)，2446、2324、1162 | 种族总和 745。[魂印 1723 / EID 2107](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/soulmark/id/shards/0001.json)规定在场双防取双攻中较低的一项。现有三份为战前原值。 | 同套配置的出场前后面板和强化、弱化前后的双攻双防，核对生效顺序。另核 2324 的异常编号，保留原始抗性槽。 |
| [4661 无为觉者](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/pet/id/shards/0014.json)，2396 | 固定数据的六项种族值均为 0。[魂印 1862 / EID 2260](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/soulmark/id/shards/0001.json)在开战时将六维变为原六维总和的一半。 | 同一只精灵的背包原值、入战与换下返场面板，确认快照时点、取整方式和只生效一次。不能把已变换数值再作战前输入。 |

上述记录的刻印编号及名称分别与固定版 [41291、41704、42319、42365](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/mintmark/id/shards/0001.json) 和 [42451](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/mintmark/id/shards/0002.json) 相符。刻印资料不能证明某份背包的所有配装细节。可用 `python -X utf8 -B -m training --standard-only --review --coverage` 核对记录数。所有正式分组继续排除这五份记录，不拼接不同分享、不补猜称号。今后补齐证据再按独立配置整组划分，重核版本指纹和回归基准。

## 数值口径

`base_snapshot` 为背包分享的原始六维或训练模板的推算六维，按字段名读取。已有学习力和刻印贡献。保留套装信息用于追溯，抽样时不推算额外套装数值、战中魂印或形态变化。帝皇之戎（4950）首选 6 组，体力 916～1020。每次只取该组的一个体力值。

`damage_reduction_pp` 的 `critical`、`fixed`、`percent` 分别表示致命、固定和百分比伤害减免，35 表示 35%。`resistance` 同时保留六槽原等级和推算百分数。按[客户端抗性表](https://github.com/SeerAPI/config-sources/blob/c7a4b0b74afe69c342004e6db39cda0afedd3b2a/unity/resistance.json)换算，推算消耗 200 绿宝石时已计入 5 个百分点全局加成。`resistance_percentages(build)` 展开为 29 种异常，未绑定的异常只取全局加成。编号 0 的麻痹、等级 0、个体 0 和重复刻印均有效。这些推算还需正式服核验。

## 23 只首选缺口

[待核池](data/review.jsonl)保留 15 只的 22 组原始快照。表内编号为公开分享号，可以用 `reference_share_id` 追溯。保留来源数值，未按猜测改写。

| 层级 | 精灵与分享号 | 待核事项 |
| --- | --- | --- |
| `hp_review`，8 只 13 组 | 重生之翼 1647、841，大威势明王 1658，格劳恩斯 1672，帝皇之御 1693，天启帝君 1704，上古魔尊·库贝萨 1748、801，杰特洛 1852、1404、758，圣灵谱尼 2043、666 | 缺体力上限加成字段。按 0 复算时，原体力高 20，其余五维吻合。抽样直接用原体力，不再加 20。 |
| `title_review`，2 只 2 组 | 混沌魔君索伦森 2177，不灭地威·萨瑞卡 2169 | 缺称号，假定称号加成为零时六维吻合。 |
| `special_review`，2 只 4 组 | 卫岳 2446、2324、1162，无为觉者 2396 | 原面板可复算，需要另核战中变化。2324 的异常编号按类别和名称唯一匹配。 |
| `custom_review`，1 只 1 组 | 阿尔蒂克 1667 | [种族值可以自定义](https://news.7k7k.com/51seer/20170503-883342.html)。按[总和 715](https://news.4399.com/gonglue/seer/tujian/749255.htm)反推，攻、防、特攻、特防、速、体为 70、106、140、100、129、170 时可复现。原始分配与体力上限加成待核。 |
| `gear_review`，1 只 1 组 | 星光·鲁斯王 532 | 三枚刻印、六维和抗性来自同一背包。套装 `id` 和 `name` 均为 `null`，表示信息缺失。体力保留 684。麻痹按类别和名称对应编号 0。 |
| `hp_conflict_review`，1 只 1 组 | 莱布缇 1294 | 原体力 740，按记录上限加成 20 复算为 758。保留原值和差额 18，不校正刻印或体力。 |

## 低频精灵的训练模板

[9 套备用配置](data/templates.jsonl)只在待核模式下填补缺少背包的 8 只扩展精灵。王之哈莫按确认的双防方向建立两套，其余 7 只每只保留一套。下表的配点、性格、刻印和抗性均为训练假设。用户确认的是王之哈莫的培养方向。每次选中整套模板，阵容选择及出场率由调用方管理。

| 精灵 | 性格 | 学习力 | 模板体力 |
| --- | --- | --- | ---: |
| 3022 王之哈莫 | 顽皮 / 慎重 | 防御 254、特防 252、体力 4 或防御 252、特防 254、体力 4 | 748 |
| 2724 幻影蝶 | 开朗 | 速度 254、体力 252、特防 4 | 798 |
| 3389 费德约克 | 胆小 | 速度 254、特攻 252、防御 4 | 577 |
| 3437 艾欧丽娅 | 固执 | 攻击 254、体力 252、速度 4 | 856 |
| 4344 潘克多斯 | 固执 | 攻击 254、体力 252、速度 4 | 1037 |
| 4377 蒂朵 | 大胆 | 防御 254、体力 252、特防 4 | 991 |
| 4502 迹 | 大胆 | 防御 254、体力 252、特防 4 | 1057 |
| 4636 西塔伦 | 保守 | 特攻 254、体力 252、速度 4 | 774 |

- 模板单独标为 `source=training_template` 和 `tier=template_review`，分享号、日期留空。王之哈莫的物防 / 特防分别为 597 / 566 和 566 / 597，各占一半。两套均采用两枚锦·湖蓝和一枚偃月之云。真实背包一旦补入，相应模板不再参与抽样。
- 模板按 SeerAPI 种族与满级刻印数据离线计算，含隐藏值一次。假设 100 级、个体 31。体力取两倍种族加 31、110 和学习力四分之一的整数部分。其余五项取两倍种族加 31、5 和学习力四分之一，再乘性格倍率并向下取整。最后计入三枚刻印及以下固定加成，抽样时不再重算。
- `panel_inputs` 假设体力上限加成 20、VIP 各 10、漫游者-AH 目镜（99）、王之哈莫用岁业祓除（82），其余用星光之旅（9）。战队双攻双防各 15、速度 10、体力 30，排除 `team_excluded` 指向的非主攻项。套装统一记录晨曦之星，数值未加套装。
- 允许培养抗性的模板假设三减免各 35%，六个异常槽为 55%、18% 和四项 10%。每套的具体异常见配置。幻影蝶标为 `resistance_applicable=false`，可培养减免贡献为 0，异常槽为空，`resistance_percentages` 返回空字典。魂印和战中免疫由战斗规则处理，训练模块不结算。

## 10 只补查记录

[补查数据](data/review_evidence.json)按编号归档。星光·鲁斯王和莱布缇各有一套待核背包。其余 8 只目前使用训练模板，禁用模板时 `groups` 为 0，抽取会抛出 `MissingBuild`。下表中的视频、手配和大肥鱼号数值只供对照，抽样器不会读取它们作为配置。

```powershell
python -X utf8 -B -m training --review --evidence 3022 4377
python -X utf8 -B -m training --review --seed 42 4648 4902
```

调用 `Sampler(review=True).evidence()` 查询全部 10 只，或传入编号列表筛选。单条 `observations` 对应一份资料。视频日期按北京时间记录，`seconds` 是第一分段的预览定位点。`visual` 标识只看预览或同时核对封面。实战体力 `max_hp`、背包六维 `panel` 和套装口径各自独立。播放器未返回可读取的清晰视频轨，本轮根据公开进度条画面和封面人工核对。模糊字段留空，不从体力倒推整套刻印和抗性。

| 编号及精灵 | 画面或资料 | 仍需核对 |
| --- | --- | --- |
| 4648 星光·鲁斯王 | [巅峰实战 08:20](https://www.bilibili.com/video/BV1ez421z74e/?t=500)上限 1140。[另一份背包](https://www.bilibili.com/video/BV1eFaWzpEBs/)体力 909。 | 需分享 532 的套装及加成信息。不同玩家与场景的数值不互填。 |
| 4902 莱布缇 | [教学封面及同场景 02:08](https://www.bilibili.com/video/BV1vhS7zUEpt/?t=128)显示 797/797。[另一份背包](https://www.bilibili.com/video/BV1DBN563Epu/)体力 840。 | 需分享 1294 的体力上限和刻印实值。 |
| 4377 蒂朵 | [2022 年 6 月 00:25](https://www.bilibili.com/video/BV1JF411F7MF/?t=25)为 611/964。[8 月 01:48](https://www.bilibili.com/video/BV19S4y1p74x/?t=108)上限 978。 | 手配 905 缺同套异常，天人套装有条件加成。 |
| 3022 王之哈莫 | [实战 01:00](https://www.bilibili.com/video/BV1u99XBvEaG/?t=60)为 800/800。[教学 02:40](https://www.bilibili.com/video/BV1VEFCzFEXo/?t=160)列出两种双防刷法。 | 手配 60 缺三减免和异常。大肥鱼号中的同编号是龙神哈莫的皮肤。 |
| 3437 艾欧丽娅 | [原形态实战 02:15](https://www.bilibili.com/video/BV1Fg411J795/?t=135)上限 914。[独立攻体背包](https://www.bilibili.com/video/BV1Sj5TzREsC/)体力 816。 | 缺同套刻印与抗性，排除星光形态。 |
| 4636 西塔伦 | [玩家对战 00:30](https://www.bilibili.com/video/BV1V442197oW/?t=30)可见出场。[背包展示](https://www.bilibili.com/video/BV12f421D7fV/)特攻体力各 255。 | 血量小字不清，缺同套刻印与抗性。 |
| 3389 费德约克 | [实战 02:26](https://www.bilibili.com/video/BV1Kf4y1w7aq/?t=146)和后续多帧上限 501。 | 缺同套培养及抗性页。 |
| 2724 幻影蝶 | [玩家对战 00:30](https://www.bilibili.com/video/BV1jD421n7M3/?t=30)确认三对三出场。 | 需巅峰背包六维与刻印。图鉴标记不可开启抗性，按不适用记录。 |
| 4502 迹 | [原形态展示](https://www.bilibili.com/video/BV1qc411K7DC/)和[自爆辅助配置](https://www.bilibili.com/video/BV19h4y1K7NJ/)仅作识别及 PVE 对照。 | 需原形态巅峰整套，排除 4532 堕息·迹。 |
| 4344 潘克多斯 | [三潘配置 00:10](https://www.bilibili.com/video/BV1vb421H7XL/?t=10)和[关卡演示](https://www.bilibili.com/video/BV1s44y1T7Yn/?t=101)均为 PVE。 | 需同编号巅峰整套。 |

大肥鱼号版本 `26122604` 的 10 个目标中仅 4648 有可配装本体。其 `src/data/pets.js` 中种族总和 740，项目 SeerAPI 快照为 745。`src/data/styles.js` 依风格分配数值，`src/data/resist.js` 仅设害怕 55%。保留这份模拟器的猎手、刺客面板供复核，不换算成正式服刷法。

## 数据与复核

- 2026-12-27 整理自 [SEER 图鉴](https://crispww.cn/SEER/)的[公开配置分享](https://www.bilibili.com/video/BV1nFG463EU8)。采用 [SeerAPI 快照](https://github.com/SeerAPI/api-data/tree/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data)核对编号、种族值与刻印。仅保留训练所需字段及公开分享号。
- [首选数据](data/core.jsonl)保留 238 组原始导出。[名单](data/roster.json)按编号区分标准与扩展精灵。[异常字典](data/abnormal.json)记录名称和类型。每次补录要核对同源六维、抗性、装备与编号，先按组去重，再在同精灵内重新归一化。新增首选时同步移出对应待核组，更新名单与回归基准。
- 在根目录执行 `python -X utf8 -B -m unittest tests.pvp.test_training_randomizer`。该测试随源码全量回归运行，不进入看板打包清单。
