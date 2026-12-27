"""Validate a single side's visible, pre-decision report and encode it once."""
from functools import lru_cache
from math import isfinite

from ..catalog import DEFAULT, STAGES, effectiveness, profile, same_type, scaled, skill
from ..items import ITEMS
from ..state import CONTROL
from ..terms import references, trigger_tag
from .actions import ACTION_COUNT, ITEM_IDS, ITEM_START
from .observation import GLOBAL, PANEL, RESIST, WIDTH, hp_bounds, unpack

_COMMON = {'uid', 'position', 'pct', 'element', 'stages', 'status', 'condition', 'lead', 'last_used'}
_SELF = _COMMON | {'hp', 'max', 'panel', 'resist', 'reserve_hp', 'shield', 'cover', 'skills'}
_RIVAL = _COMMON | {'revealed', 'hits'}
_EVENTS = GLOBAL[4:12]
_REPORT = {'turn', 'me', 'enemy', 'bench', 'enemy_bench', 'skills', 'mask',
           'first', 'replacement', 'wait', 'inventory', 'own_last_item', 'foe_last_item', *_EVENTS}


def _fields(obj, keys):
    if not isinstance(obj, dict) or obj.keys() - keys:
        raise ValueError('战报含未支持的字段，不能传入对手私有信息或未来结果')
    return {k: v for k, v in obj.items() if v is not None}


def _number(value, lo=0, hi=100000, *, integer=True):
    if (type(value) not in ((int,) if integer else (int, float))
            or not lo <= value <= hi or not isfinite(value)):
        raise ValueError(f'战报数值超出范围 {value!r}')
    return value


def _list(rows, limit):
    if not isinstance(rows, (list, tuple)) or len(rows) > limit:
        raise ValueError(f'战报列表最多 {limit} 条')
    return rows


def _team(front, rest, private):
    attributes = _SELF if private else _RIVAL
    active = _fields(front, attributes)
    team = [_fields(u, attributes - {'position'}) for u in _list(rest, 5)]
    position = _number(active.get('position', 0), 0, len(team))
    team.insert(position, active)
    for u in team:
        uid = u.get('uid')
        if type(uid) is not int or uid not in DEFAULT:
            raise ValueError('战报仅支持已确认的标准名单编号')
        element = profile(uid)['element']
        if u.setdefault('element', element) != element and not (uid == 3311 and u['element'] == '神灵'):
            raise ValueError('与精灵编号不符的系别')
    if len({u['uid'] for u in team}) != len(team):
        raise ValueError('同侧精灵不能重复')
    return team, position


def _health(u, private):
    bar = _number(u['pct'], 0, 100, integer=False) / 100 if 'pct' in u else None
    if private and {'hp', 'max'} <= u.keys():
        cap = _number(u['max'])
        hp = _number(u['hp'], 0, cap)
        return hp / cap if cap else 0., (cap, cap)
    lo = hi = 0
    for item in _list(u.get('hits', ()), 16):
        if len(_list(item, 3)) != 3:
            raise ValueError('伤害观测应为前后血条和一次可见伤害')
        bounds = hp_bounds(*(_number(n) for n in item))
        if bounds:
            a, b = bounds
            if lo and max(lo, a) <= min(hi, b):
                a, b = max(lo, a), min(hi, b)
            lo, hi = a, b
    return bar, (lo, hi)


@lru_cache(None)
def _skill(m, element, target):
    tags = [trigger_tag(eid) for eid, _ in references()['skills'][str(m.id)]]
    stab = m.attack and same_type(element, m.element)
    multiplier = effectiveness(m.element, target) if m.attack else 0.
    proxy = m.power/160 * multiplier * (1.5 if stab else 1.) * (1 if m.sure else m.accuracy)
    features = (m.attack, m.special, m.power/160, m.pp/20, m.accuracy, m.priority/4,
                m.sure, m.crit, m.fifth,
                *(tags.count(k)/4 for k in ('iconHit', 'iconInherent', 'iconComp', 'unmarked')),
                stab, multiplier/2)
    return features, proxy


def _moves(u, private):
    if private:
        entries = _list(u.get('skills', ()), 5)
    else:
        revealed = list(_list(u.get('revealed', ()), 5))
        if 'last_used' in u and u['last_used'] not in revealed:
            revealed.append(u['last_used'])
        entries = [dict(id=sid) for sid in _list(revealed, 5)]
    slots, seen = set(), set()
    for index, data in enumerate(entries):
        if data is None:
            continue
        row = _fields(data, {'slot', 'id', 'pp', 'max_pp'})
        slot = _number(row.get('slot', index + 1), 1, 5) - 1
        if slot in slots:
            raise ValueError('重复的技能位置')
        slots.add(slot)
        if 'id' not in row and private:
            continue
        mid = _number(row.get('id'), 1)
        m = skill(u['uid'], mid)
        if mid in seen or private and (slot == 4) != m.fifth:
            raise ValueError('技能编号重复或第五技能位置有误')
        seen.add(mid)
        maximum = _number(row.get('max_pp', m.pp), 0, 99)
        pp = _number(row['pp'], 0, maximum) if 'pp' in row else None
        yield slot, m, None if pp is None else pp / max(1, maximum)


def _write_unit(parts, i, u, active, target):
    ids, entities, skills, moves, _, _ = parts
    private = i < 6
    ids[i] = u['uid']
    element = u['element']
    hp, (lower, upper) = _health(u, private)
    status = _list(u.get('status', ()), 64)
    if any(not isinstance(s, str) for s in status):
        raise ValueError('异常状态应为名称列表')
    stages = _fields(u.get('stages', {}), set(STAGES))
    condition = u.get('condition', 'unknown')
    if condition not in ('unknown', 'normal', 'immune', 'controlled'):
        raise ValueError('未知的受控状态')
    lead = u.get('lead', '')
    if lead not in ('', '钺', '御') or lead and u['uid'] != 4950:
        raise ValueError('无效的主位')
    control = condition == 'controlled' or not set(CONTROL).isdisjoint(status)
    row = entities[i]
    row[:12] = (active, hp is not None and hp > 0, hp or 0., lower/1200, upper/1200,
                lead == '钺', lead == '御', control, '沉默' in status, len(status)/5,
                effectiveness(element, target)/2, effectiveness(target, element)/2)
    row[15:19] = (hp is not None, 'status' in u or condition != 'unknown',
                  len(stages) == len(STAGES), 'lead' in u)
    row[19:25] = [_number(stages.get(k, 0), -6, 6)/6 for k in STAGES]
    panel = _fields(u.get('panel', {}), set(PANEL))
    if private:
        cap = _number(u.get('max', 0))
        row[12:15] = (_number(u.get('reserve_hp', 0))/cap if cap else 0.,
                      _number(u.get('shield', 0))/600, _number(u.get('cover', 0))/600)
        resist = _fields(u.get('resist', {}), set(RESIST))
        row[25:31] = [_number(panel.get(k, 0)) / (1200 if k == 'hp' else 600) for k in PANEL]
        row[31:-5] = [_number(resist.get(k, 0), 0, 100)/100 for k in RESIST]
        row[-5:] = (len(panel) == 6, bool(resist), 'reserve_hp' in u and cap > 0,
                    'shield' in u, 'cover' in u)
    last = u.get('last_used')
    priority = None
    if last is not None:
        priority = skill(u['uid'], _number(last, 1)).priority
    for j, m, remaining in _moves(u, private):
        skills[i, j] = m.id
        features, proxy = _skill(m, element, target)
        # Use only this report. Unit.stat() may consult a rival through its live pointer.
        key = 'spa' if m.special else 'atk'
        if m.attack and key in panel:
            base = panel[key] + (100 if key == 'atk' and lead == '钺' else 0)
            proxy *= scaled(base, stages.get(key, 0))/600
        moves[i, j] = (*features, proxy, remaining or 0., m.id == last, remaining is not None)
    return priority


def _inventory(report):
    raw = report.get('inventory', {})
    if not isinstance(raw, dict):
        raise ValueError('库存应为以药剂编号为键的字典')
    result = {}
    for key, amount in raw.items():
        if type(key) not in (str, int) or str(key) not in {str(i) for i in ITEM_IDS}:
            raise ValueError('未知的药剂编号')
        if int(key) in result:
            raise ValueError('重复的药剂编号')
        maximum = ITEMS[int(key)].maximum
        result[int(key)] = None if amount is None else _number(amount, 0, maximum)
    return [result.get(key) for key in ITEM_IDS]


def _mask(report, slots, bench, inventory):
    raw = _list(report.get('mask', ()), ACTION_COUNT)
    if len(raw) == ITEM_START and all(n == 0 for n in inventory):
        raw = [*raw, *([0] * len(ITEM_IDS))]
    if any(v is not None and (type(v) not in (int, bool) or v not in (0, 1)) for v in raw):
        raise ValueError('动作掩码只接受 0、1、布尔值或未知')
    if len(raw) != ACTION_COUNT or None in raw or not any(raw):
        return (False,) * ACTION_COUNT
    if report.get('wait'):
        if not raw[0] or any(raw[1:]):
            raise ValueError('等待只能占用第一个动作槽')
    elif report.get('replacement') and (any(raw[:5]) or any(raw[ITEM_START:])):
        raise ValueError('补位时不能出招')
    elif any(raw[5+len(bench):ITEM_START]) or any(on and not sid for on, sid in zip(raw[:5], slots)):
        return (False,) * ACTION_COUNT
    if any(enabled and not n for enabled, n in zip(raw[ITEM_START:], inventory)):
        return (False,) * ACTION_COUNT
    return raw


def encode_report(report):
    """Accept only visible facts. A zero mask means outcome-only inference."""
    import numpy as np
    data = _fields(report, _REPORT)
    turn = _number(data.get('turn'), 1, 50)
    if any(type(data.get(k, False)) is not bool for k in ('replacement', 'wait')):
        raise ValueError('补位和等待标记须为布尔值')
    own, me = _team(data.get('me'), data.get('bench', ()), True)
    enemies, foe = _team(data.get('enemy'), data.get('enemy_bench', ()), False)
    if 'skills' in data:
        if 'skills' in own[me]:
            raise ValueError('请只提供一套当前我方技能')
        own[me]['skills'] = data['skills']
    row = np.zeros(WIDTH, dtype=np.float32)
    parts = unpack(row)
    _, units, skills, _, context, valid = parts
    priorities = []
    for offset, team, active, target in ((0, own, me, enemies[foe]), (6, enemies, foe, own[me])):
        for i, u in enumerate(team):
            priority = _write_unit(parts, offset+i, u, i == active, target['element'])
            if priority is not None:
                priorities.append(priority)
    first = data.get('first')
    if first not in (None, 'me', 'enemy'):
        raise ValueError('先动方应为 me 或 enemy')
    same = len(priorities) == 2 and priorities[0] == priorities[1]
    order = (1 if first == 'me' else -1) if same and first else 0
    events = [_number(data.get(k, 0), 0, 100 if k.endswith('loss') else 1, integer=False)
              for k in _EVENTS]
    inventory = _inventory(data)
    item_history = (data.get('own_last_item'), data.get('foe_last_item'))
    if any(key is not None and (type(key) is not int or key not in ITEMS) for key in item_history):
        raise ValueError('上一动作中的药剂编号无效')
    context[:] = (turn/50, data.get('replacement', False), data.get('wait', False), order,
                  *events, units[:6, 1].sum()/6, len(enemies)/6,
                  ((units[6:, 15] > 0) & (units[6:, 1] == 0)).sum()/6,
                  *((n or 0)/10 for n in inventory), *(n is not None for n in inventory),
                  *(last == key for last in item_history for key in ITEM_IDS))
    valid[:] = _mask(data, skills[me], data.get('bench', ()), inventory)
    return row
