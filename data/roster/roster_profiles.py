"""把分条核对的数值接入原创训练规则，技能和被动的文字不参与转换。"""
import json
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent
KEYS = {"攻击": "atk", "防御": "def", "特攻": "spa",
        "特防": "spd", "速度": "speed", "体力": "hp"}
NAMES = ("灯翼蛾", "潮石兽", "苔原鹿", "赤栎熊", "云汐雀", "榛果狸",
         "铃砂狐", "冰湾獭", "青栖鸦", "炽鬃狮", "浮灯鱼", "翠翅蜂")
CHANNELS = {"物理攻击": "physical", "特殊攻击": "special",
            "物攻": "physical", "特攻": "special"}
TRAITS = (
    ("防护", {"护盾", "免伤", "减伤"}, {"entry_guard": 0.22}),
    ("抗控", {"免疫异常", "免控"}, {"enter_immune": 1}),
    ("续航", {"恢复", "回复", "回血"}, {"end_heal": 0.035}),
)
# 辅助槽仅从已有的原创招式中挑选。标签只决定类别，不还原效果。
EXTRAS = (
    ("薄雾", {"防御", "护盾", "减伤", "免伤"}),
    ("蓄势", {"强化", "提升能力"}),
    ("回春", {"恢复", "回复", "回血"}),
    ("藤结", {"制敌", "控制", "异常"}),
    ("拦风", {"消强", "消除强化"}),
    ("积光", {"免疫异常", "免控"}),
    ("热涌", {"吸取", "吸血"}),
)


def _valid(m):
    """缺少数值的索引记录只计入资料总量，不作为决策依据。"""
    if not all(isinstance(m.get(k), (int, float)) for k in ("id", "pp", "power", "priority")):
        return False
    acc = 100 if m.get("sure") else m.get("accuracy")
    return (isinstance(acc, (int, float)) and 0 < acc <= 100
            and m["pp"] > 0 and m["power"] >= 0)


def _hit(m):
    return 1.0 if m.get("sure") else m["accuracy"] / 100


def _pick(rows, stats, fast):
    """按本方攻值、威力和命中率计算比较量。并列时先看先制，再按编号。"""
    pool = [m for m in rows if m["power"] > 0 and m.get("kind") in CHANNELS
            and (m["priority"] > 0 if fast else m["priority"] == 0)]

    def key(m):
        channel = CHANNELS[m["kind"]]
        attack = stats["spa" if channel == "special" else "atk"]
        return (m["power"] * attack * _hit(m), m["priority"], -m["id"])

    return max(pool, key=key, default=None)


def _trait(souls):
    tags = {t for soul in souls for t in soul.get("tags") or ()}
    for kind, matches, effect in TRAITS:
        if tags & matches:
            return kind, dict(effect), sorted(tags & matches)
    return "中性", {}, []


def _extras(rows, stats):
    """按自身完整技能的标签频次排序，缺少标签时按自身数值挑选原创方案。"""
    counts = Counter()
    for row in rows:
        labels = set(row.get("tags") or ())
        labels.add(row.get("role"))
        for name, match in EXTRAS:
            if labels & match:
                counts[name] += 1
    ranked = [k for k, n in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]
    status_pp = sum(m["pp"] for m in rows if not m["power"])
    attack_pp = sum(m["pp"] for m in rows if m["power"])
    defaults = [
        "薄雾" if stats["def"] + stats["spd"] >= 2 * stats["speed"] else "蓄势",
        "回春" if status_pp >= attack_pp else "积光",
        "拦风" if stats["atk"] >= stats["spa"] else "藤结",
        "骤响", "回春", "薄雾",
    ]
    return list(dict.fromkeys(ranked + defaults))


def profiles(records):
    records = list(records)
    template = json.loads((BASE.parents[1] / 'legacy/rules.json').read_text(encoding="utf8"))
    default_moves = template["moves"]
    moves = {"空手": dict(default_moves["空手"])}
    units, seen = [], set()
    summary = dict(total_records=len(records), eligible=0, excluded_zero=[], skills=0,
                   souls=0, numeric_skills=0, missing_regular=[], missing_quick=[],
                   trait_allocation={}, mapped_attacks=0)
    for r in records:
        rid = int(r["id"])
        if rid in seen:
            raise ValueError(f"重复的资料编号 {rid}")
        seen.add(rid)
        skills, souls = r.get("skills") or [], r.get("souls") or []
        rows = [m for m in skills if _valid(m)]
        summary["skills"] += len(skills)
        summary["souls"] += len(souls)
        summary["numeric_skills"] += len(rows)
        stats = {key: r["stats"][title] for title, key in KEYS.items()}
        if min(stats.values()) <= 0:
            summary["excluded_zero"].append(rid)
            continue
        # 名称和属性分配只依赖编号，不随榜单重新排序而变化。
        name = f"{NAMES[rid % len(NAMES)]}·{rid}"
        element = ("晴", "雨", "苔")[rid % 3]
        trait, passive, labels = _trait(souls)
        selected = []
        for fast, label, missing in ((False, "弦击", "missing_regular"),
                                     (True, "疾闪", "missing_quick")):
            src = _pick(rows, stats, fast)
            if src is None:
                summary[missing].append(rid)
                continue
            move = f"{element}{label}·{rid}"
            moves[move] = dict(source_skill_id=src["id"], channel=CHANNELS[src["kind"]],
                               element=element, power=max(1, round(src["power"] * 0.32)),
                               pp=src["pp"], priority=src["priority"], accuracy=_hit(src))
            selected.append(move)
            summary["mapped_attacks"] += 1
        # 没有可核对的攻击记录时仍保留至少一个可用的原创攻击。
        choices = _extras(rows, stats)
        if not selected:
            choices = ["骤响"] + [k for k in choices if k != "骤响"]
        for original in choices[:4 - len(selected)]:
            model = dict(default_moves[original])
            key = original
            if model.get("power"):
                special = stats["spa"] > stats["atk"]
                model["channel"] = "special" if special else "physical"
                key += "·波" if special else "·刃"
            moves[key] = model
            selected.append(key)
        units.append(dict(stats, name=name, source_id=rid, element=element,
                          trait=trait, trait_tags=labels, passive=passive, moves=selected))
    if len(units) < template["team_size"]:
        raise ValueError("基础六项均为正数的样本不足一队")
    summary["eligible"] = len(units)
    summary["trait_allocation"] = dict(Counter(u["trait"] for u in units))
    rules = dict(template, title="岚屿演练场 · 独立数值练习", units=units,
                 moves=moves, stat_profile="numeric-v2")
    return rules, summary
