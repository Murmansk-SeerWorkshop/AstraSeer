"""ID-based move selection, level-100 stats and elemental matchups.

Data provenance, rounding and scope are documented in pvp/README.md.
"""
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
import json
from pathlib import Path


# Four regular slots and a separate fifth. No synthetic moves or fallback names.
DEFAULT = {
    4950: (38566, 29466, 29467, 38567, 38568),
    4766: (37909, 29045, 29046, 37910, 37911),
    3788: (32907, 26542, 26543, 32911, 32912),
    3432: (38551, 25652, 29465, 38552, 38553),
    4946: (38536, 29455, 29456, 38537, 38538),
    3586: (31894, 26056, 26057, 38119, 31897),
    3673: (32336, 26274, 26275, 32340, 32341),
    3711: (38317, 26358, 29299, 38318, 38319),
    4930: (38483, 29419, 29420, 38484, 38485),
    4500: (36632, 36633, 36634, 28327, 28328),
    3056: (19366, 24779, 24780, 19368, 19369),
    4797: (38018, 29107, 29108, 38019, 38020),
    4676: (37509, 28808, 28809, 37510, 37511),
    3311: (38633, 29506, 29507, 38634, 38635),
    3524: (38074, 25892, 29142, 38075, 38076),
    4903: (38391, 29351, 29352, 38392, 38393),
    3613: (37193, 28646, 26131, 37194, 37195),
    3414: (30992, 25604, 25605, 30994, 30995),
    4643: (37349, 28722, 28723, 37352, 37353),
    4510: (36613, 36614, 28316, 28317, 28318),
    3291: (30376, 25294, 25295, 30380, 30381),
    4422: (36141, 28090, 28091, 36146, 36147),
    4661: (37458, 28780, 28781, 37459, 37460),
    4354: (35788, 27923, 27924, 38118, 38348),
}
ORIGINAL = {
    4354: (35788, 27923, 27924, 35792, 35793),
    3613: (32042, 26130, 26131, 32044, 32045),
    3524: (31565, 25892, 25893, 31569, 31570),
    3311: (30466, 25338, 25339, 30468, 30469),
    3711: (32516, 26358, 26359, 32518, 32519),
    3432: (31086, 25652, 25653, 31090, 31091),
}
# The local species table lacks the advanced forms listed in SeerAPI pet_advance.
# Only missing numeric move data and short display names are supplied here.
ADVANCE_STATS = {3432: (143, 124, 80, 124, 139, 180)}
ADDITIONS = {
    3311: (
        (38633, '盛凌', '物理', 90, 20, 100, 3, False, 0, False),
        (29506, '谳世还生', '属性', 0, 5, 95, 0, True, 0, False),
        (29507, '诸魔挽章', '属性', 0, 5, 95, 0, True, 0, False),
        (38634, '众我的凯歌', '物理', 160, 5, 95, 1, True, 0, False),
        (38635, '神诏之诀别', '物理', 0, 7, 95, 0, True, 0, True),
    ),
    3432: (
        (29465, '丧月之夜', '属性', 0, 5, 100, 0, True, 0, False),
        (38551, '雾影界天', '物理', 85, 20, 100, 3, False, 1/16, False),
        (38552, '王·融冬诉死', '物理', 150, 5, 95, 0, True, 1/16, False),
        (38553, '王·冥津哑噤', '物理', 160, 5, 95, 0, True, 1/16, True),
    ),
}
NAMES = {'atk': '攻击', 'def': '防御', 'spa': '特攻', 'spd': '特防', 'spe': '速度', 'hp': '体力'}
STAGES = ('atk', 'def', 'spa', 'spd', 'spe', 'acc')
# Attack -> strong, weak, ineffective. Neutral pairs omitted.
_CHART = {
    '草': ('水 地面 光', '火 草 飞行 机械 圣灵 远古 混沌 神灵', ''),
    '水': ('火 地面', '水 草 圣灵 自然 混沌 神灵', ''),
    '火': ('草 机械 冰', '火 水 圣灵 自然 混沌 神灵', ''),
    '飞行': ('草 战斗 虫', '电 机械 次元 邪灵 自然 混沌', ''),
    '电': ('水 飞行 暗影 次元 混沌 虚空', '草 电 神秘 圣灵 自然 神灵', '地面'),
    '机械': ('冰 战斗 远古 邪灵 神灵', '火 水 电 机械 次元', ''),
    '地面': ('火 电 机械 王 轮回', '草 超能 暗影 龙 圣灵 自然 神灵 虫', '飞行'),
    '普通': ('', '', ''),
    '冰': ('草 飞行 地面 次元 远古 轮回 虫', '火 水 机械 冰 圣灵 混沌 神灵', ''),
    '超能': ('战斗 神秘 自然', '机械 超能 虫', '光'),
    '战斗': ('机械 冰 龙 圣灵', '超能 战斗 暗影 王 邪灵', ''),
    '光': ('超能 暗影 虫', '机械 冰 光 圣灵 邪灵 自然 神灵 轮回 虚空', '草'),
    '暗影': ('超能 暗影 次元', '机械 冰 光 圣灵 邪灵 神灵', ''),
    '神秘': ('电 神秘 圣灵 自然 王 神灵 轮回', '地面 战斗 邪灵 混沌 虫', ''),
    '龙': ('冰 龙 圣灵 邪灵', '火 水 草 电 远古 虫', ''),
    '圣灵': ('火 水 草 电 冰 远古 虚空', '战斗 龙 神秘 轮回', ''),
    '次元': ('飞行 机械 超能 邪灵 自然 虫 虚空', '冰 王 混沌 神灵 轮回', '暗影'),
    '远古': ('草 飞行 龙 神秘 虚空', '机械 冰 王 轮回', ''),
    '邪灵': ('暗影 光 神秘 次元 自然', '机械 冰 超能 圣灵 王 混沌 轮回', '神灵'),
    '自然': ('火 水 草 飞行 电 地面 光 王 轮回', '机械 超能 战斗 暗影 神秘 次元 邪灵 混沌 虚空', ''),
    '王': ('战斗 暗影 次元 邪灵', '超能 自然 虫', ''),
    '混沌': ('飞行 冰 神秘 次元 邪灵 自然 神灵', '电 机械 战斗 轮回', '虚空'),
    '神灵': ('火 水 草 电 冰 远古 邪灵 混沌', '机械 战斗 龙', ''),
    '轮回': ('暗影 光 圣灵 次元 邪灵 混沌', '冰 超能 自然 虚空', ''),
    '虫': ('草 地面 战斗 混沌 虫', '火 水 冰 光', ''),
    '虚空': ('超能 战斗 光 神秘 自然 轮回', '飞行 暗影 圣灵 次元', ''),
}
_PAIRS = {(element, target): factor
          for element, row in _CHART.items()
          for factor, targets in zip((2, .5, 0), row)
          for target in targets.split()}


@lru_cache(None)
def parts(element):
    name = element.removesuffix('系').replace('·', '')
    if name in _CHART:
        return (name,)
    for first in _CHART:
        second = name[len(first):]
        if name.startswith(first) and second in _CHART and second != first:
            return first, second
    raise ValueError(f'未知系别 {element}')


def same_type(owner, move):
    return set(parts(move)).issubset(parts(owner))


def _combine(a, b):
    if a == b == 2:
        return 4
    return (a+b) / (4 if min(a, b) == 0 else 2)


@lru_cache(None)
def effectiveness(attack, defense):
    a, d = parts(attack), parts(defense)
    def against(target):
        q = _PAIRS.get((a[0], target), 1)
        return q if len(a) == 1 else _combine(q, _PAIRS.get((a[1], target), 1))
    x = against(d[0])
    if len(d) == 1:
        return x
    y = against(d[1])
    return _combine(x, y) if len(a) == 1 else (x+y)/2


def best_type(options, defense):
    return max(effectiveness(part, defense) for name in options for part in (name, *parts(name)))


def scaled(value, stage):
    return value * (2+stage) // 2 if stage >= 0 else 2*value // (2-stage)


def base_damage(power, attack, defense, multiplier, roll):
    if power <= 0 or not multiplier:
        return 0
    return int((42*power*attack + 100*defense)*multiplier*roll/(50*defense*255))


@lru_cache(None)
def data():
    path = Path(__file__).resolve().parents[1] / '图鉴数据' / '双榜120' / 'facts.json'
    rows = {r['id']: r for r in json.loads(path.read_text(encoding='utf8')) if r['id'] in DEFAULT}
    # The chart has no slot labels for 3056. The fifth is explicit in pet/3056.
    for entry in rows[3056]['skills']:
        if entry['id'] == 19369:
            entry['role'] = '第五'
    for uid, additions in ADDITIONS.items():
        row = rows[uid]
        known = {m['id'] for m in row['skills']}
        for sid, name, kind, power, pp, acc, priority, sure, crit, fifth in additions:
            if sid not in known:
                row['skills'].append(dict(id=sid, name=name, element=row['element'] if kind != '属性' else '普通',
                                          kind=kind+'攻击', power=power, pp=pp, accuracy=acc, priority=priority,
                                          sure=sure, crit=str(crit), role='追加第五' if fifth else '追加'))
    return rows


def profile(uid):
    if uid not in data():
        raise ValueError(f'当前规则还未收录编号 {uid}。')
    return data()[uid]


def stats(uid, *, iv=31, effort=None, nature=None, extra=None, advanced=True):
    """Level 100. Equipment is an explicit flat modifier, never guessed from species."""
    r = profile(uid)
    effort, extra = effort or {}, extra or {}
    if type(iv) is not int or not 0 <= iv <= 31:
        raise ValueError('个体应为 0 至 31 的整数。')
    if (not isinstance(effort, dict) or not effort.keys() <= NAMES.keys()
            or any(type(n) is not int or not 0 <= n <= 255 for n in effort.values())
            or sum(effort.values()) > 510):
        raise ValueError('学习力单项最多 255，合计最多 510。')
    if (not isinstance(extra, dict) or not extra.keys() <= NAMES.keys()
            or any(type(n) is not int for n in extra.values())):
        raise ValueError('面板加成需要六项能力的整数值。')
    if nature and (len(nature) != 2 or nature[0] == nature[1] or not set(nature) <= set(STAGES[:5])):
        raise ValueError('性格需要一项加成和一项削减。')
    values = {}
    for i, (key, cn) in enumerate(NAMES.items()):
        base = r['stats'][cn]
        if advanced:
            base = ADVANCE_STATS[uid][i] if uid in ADVANCE_STATS else base + (r['bonus'][cn] or 0)
        raw = base*2 + iv + effort.get(key, 0)//4 + (110 if key == 'hp' else 5)
        if nature and key in nature:
            raw = raw * (110 if nature[0] == key else 90) // 100
        values[key] = raw + extra.get(key, 0)
        if values[key] <= 0:
            raise ValueError('面板数值必须大于零。')
    return values


@dataclass(frozen=True)
class Skill:
    id: int
    name: str
    element: str
    attack: bool
    special: bool
    pp: int
    power: int
    priority: int
    accuracy: float
    sure: bool
    crit: float
    fifth: bool


@lru_cache(None)
def skill(uid, sid):
    for row in profile(uid)['skills']:
        if row['id'] != sid:
            continue
        atk = row['kind'] != '属性攻击'
        element = row['element'].removesuffix('系')
        if atk:
            parts(element)
        return Skill(sid, row['name'], element, atk, row['kind'] == '特殊攻击',
                     row['pp'], row['power'], row['priority'], row['accuracy']/100,
                     row['sure'], float(Fraction(row['crit'] or '0')), '第五' in (row['role'] or ''))
    raise ValueError(f'{profile(uid)["name"]} 不会技能 {sid}。')


def loadout(uid, ids=None, *, advanced=True):
    profile(uid)
    preset = DEFAULT[uid] if advanced else ORIGINAL.get(uid, DEFAULT[uid])
    if ids is None:
        ids = preset
    if len(ids) == 4:
        ids = (*ids, preset[-1])
    if len(ids) != 5 or len(set(ids)) != 5:
        raise ValueError('请选择四个不同的普通技能和一个独立第五技能。')
    skills = tuple(skill(uid, sid) for sid in ids)
    if any(s.fifth != (i == 4) for i, s in enumerate(skills)):
        raise ValueError('第五技能只能放在第五格。')
    return skills
