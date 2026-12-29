# 如何核对一条结算规则

[47 个检查点](SETTLEMENT.md) · [Python 用例](../tests/pvp/test_team_equipment.py) · [C++ 用例](../cpp/sbs/tests/mechanics.cpp)

从 [OpenSeer 的公开资料索引](https://github.com/hmty-CHEN/OpenSeer/blob/678f325a96e435a11ee0e551f2f4aa87ebb135ae/docs/references.md) 找到原文，再核对文章的发布日期、修复说明、适用版本和测试前提。下表是 AstraSeer 规则 13 所用的部分线索。原作者为新萌小山东，另列流风天啸的对照文章。链接指向作者页面，材料版权归原作者。

SeerAPI 的[术语](https://api.seerapi.com/v1/glossary_entry/581)、[魂印](https://api.seerapi.com/v1/soulmark/2149)、[称号表](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/title/id/shards/0000.json)与[套装表](https://github.com/SeerAPI/api-data/blob/4c7b35c49228fe433658b2287ccb80e8ae56ad65/data/v1/sharded_data/suit/id/shards/0000.json)提供客户端文本和参数。社区实测用于区分多种解释。体验服记录、旧版本、作者推测及两个离线实现的一致结果均不能单独证明当前正式服行为。

## 通用判定

| 原始材料 | 核对位置 | 可以复现的边界 |
| --- | --- | --- |
| [时点与判定流程图](https://www.bilibili.com/opus/928444519207141424)、[回合结束](https://www.bilibili.com/opus/935629436891431011) | 36–45 | 区分行动后的额外行动、行动死亡判定、异常扣减、回合末死亡与击败效果。回合末按每个效果自己的存活条件判断。 |
| [先手权](https://www.bilibili.com/opus/928816304462233623)、[先手权历史对照](https://www.bilibili.com/opus/721312321300856866) | 11 | 两边同级必先取房主，双方都不出招取挑战方。普通同先制同速沿用对战设置。各来源的必先级别仍需逐对验证。 |
| [伤害类型](https://www.bilibili.com/opus/1228100161218019337)、[伤害流程](https://www.bilibili.com/opus/1036297964167888915) | 21–30 | 区分攻击、属性直接、固定、百分比、真实和额外行动伤害。用 300 点原始伤害、50% 减伤、200 点盾区分先减伤与先抵盾。特殊锁伤和免疫另测。 |
| [2026-04-10 伤害抗性改动](https://www.bilibili.com/opus/1189601212565028898)、[抗性提升的历史差异](https://www.bilibili.com/opus/1125421688027086851) | 26 | 固定和百分比抗性减免量向下取整。101 点遇 35% 抗性扣 66 点。该改动不外推至暴击、技能减伤或护罩。 |
| [忽略与视为](https://www.bilibili.com/read/cv43252575/)、[消耗全部体力](https://www.bilibili.com/opus/1142870177373749270) | 22、24、42 | 将本招的取值和实际面板写回分开，保留消耗体力、直接致死与普通受伤的不同原因。 |
| [击败与未击败](https://www.bilibili.com/opus/1036331215763800072) | 42–46 | 该文包含体验服调整。分开检查受击方、攻击方、退场与补位，不能把文中的全部改动直接设为正式服默认。 |
| [抗性顺序与概率](https://www.bilibili.com/opus/956558988594380801)、[异常与免疫](https://www.bilibili.com/opus/928724452279058451) | 异常施加 | 区分免疫、抗性、转化、转移和到期。抗性百分数和槽位顺序分开记录。 |

## 装备与精灵

| 原始材料 | 复核重点 | 可定位的用例或待核问题 |
| --- | --- | --- |
| [晨曦套装](https://www.bilibili.com/opus/916064263100956690) | 分时检查攻击者和防守者体力。未命中仍可能产生附伤，防守方零体力不回血。 | `missed_dawn`、`test_dawn_thresholds_and_miss`。与天光减疗同时出现时要保留恢复顺序。 |
| [影翼裁决](https://www.bilibili.com/opus/1051519001822232576) | 作者在原文更正了护罩来源限制。首回合结算时合计已有护罩，本次在场额外增伤上限 40%。 | `armor_rounding`。满血携带 300 护罩，次回合合计增伤 80%。 |
| [圣芒佑界](https://www.bilibili.com/opus/1186921840154509318) | 控制和弱化同选唯一最高项。并列最高时没有胜出项。抵抗成功即时回血，普通新异常时长上限与转化、转移区分。 | `light_resistance`。两次抵抗时依次恢复上限的 30%、25%。命中修正采用一次 1.15 倍，整数边界待核。 |
| [瀚宇星皇的额外行动](https://www.bilibili.com/opus/1054548263708917763) | 一段未命中仍可触发二段。二段不重复收 PP、清除强化或触发第一段命中效果。 | `test_star_missed_attack_rolls_only_the_extra_action`。保留单独的命中效果失效分支。 |
| [帝皇之戎首发解析](https://www.bilibili.com/read/cv53160604/)、[9 月 25 日旧现象](https://www.bilibili.com/opus/1251889383786676260)、[9 月 29 日修复](https://www.bilibili.com/opus/1253455135549423620) | 主副位各自保留血量和 PP。按修复说明区分行动致死和回合末致死。讨随下场消失，连诛下场保留且不叠层。 | `GroupTiming`、`group_timing`、`group_attribute`。额外星皇不给新的开局免疫。副位不空缺时，戎在后排仍限制受益对象。双倍恢复对奇数上限的取整待实测。 |
| [10 月 9 日修复](https://www.bilibili.com/opus/1257052900811603971)、[天堂极龙兽抗性位置](https://www.bilibili.com/opus/1223299882415030305) | 戎的第五按双系和拆出的单系择优。极龙兽择优只拆自身。每个序号可同时对应一个控制槽与一个弱化槽。 | `test_dragon_uses_explicit_slots_only_on_actual_new_status`。未提供槽位则不从字典顺序猜测。登场提升对手当前体力的量待实测。 |
| [天堂极龙兽 150 技能疑点](https://www.bilibili.com/opus/1224044694214803480)、[阿尔忒弥斯](https://www.bilibili.com/opus/1051587974715670533) | 原文提到的覆盖现象及继承条件有适用范围。 | 2524 与视弱为强是否互相覆盖、猎物最大体力非整除时的取整继续待核。 |
| [无极圣武](https://www.bilibili.com/opus/1116823593031827494)、[万霆神律·雷伊和不灭战魂·盖亚](https://www.bilibili.com/opus/1251514686552145937) | 英雄之耀使用异常特性和魂印分类。两文未给出这两只同队时的开局逐层结果。 | 满血雷伊的动态概率按哪一刻判断仍需实战证据。不得依据离线胜负反推层数。 |

## 复查方法

1. 记录客户端日期、房主、双方阵容、整队装备、初始面板、抗性槽和所用技能 ID。优先用只有一个判定不同的两组条件。
2. 在 [Python 文字模拟器](../pvp/README.md) 中保存操作，按时间线检查首个发生差异的阶段。记录伤害包、当时护盾及净扣血，避免把后续治疗算入原伤害。
3. 使用 [C++ 裁判](../cpp/sbs/README.md) 复现同一输入。随机驱逐、清 PP 等按概率和候选集合单独检查。不同裁判使用相同种子也可能抽到不同目标。
4. 在实战中通过录像时间点、前后状态和可见数字核实。没有能区分不同算法的证据时保留待核标记。
