"""Rule-5 fields, attack history and party effects, SeerAPI 4c7b35c4."""
from .catalog import STAGES
from .trial_extra_k_basics import inflict


CASES = {
    1562: {35847: (100, 0, 3, 100, 28), 37135: (100, 28, 2, 100, 28)},
    1600: {37357: (100, 0, 2, 2, 100, 0)},
    1800: {27949: (10, 10, 50, 50)},
    1801: {35846: (3,), 37340: (3,)},
    1802: {35846: (1,)},
    1813: {35916: (130, 130, 130, 5, 130, 5)},
    2056: {36745: (1, 1)},
    2235: {28885: ()},
    2289: {37908: (160, 100)},
    2290: {29044: ()},
    2296: {37913: ()},
}
PHASES = {
    1562: ('hit', 'enemy_entry'),
    1600: ('hit', 'enemy_entry'),
    1800: ('hit', 'incoming_damage'),
    1801: ('hit', 'after_turn'),
    1802: ('hit', 'after_turn', 'incoming_damage'),
    1813: ('hit', 'start'),
    2056: 'verdict',
    2289: 'prepare',
}

_SWITCH = '主动切换追击'
_POOL, _STAGE = '灵籁泳馆', '星璨舞台'


def enemy_entry(b, u, v, sid, eid, args):
    # Glossary 334. In Battle.step only chosen switches run in 切换.
    # The engine sets 已切换 *after* enter. Forced arrivals and replacements
    # are different events, even when the new opponent also knows this move.
    slot = b.previous[v.side]
    if (u.value(_SWITCH) != sid or b.phase != '切换' or slot is None
            or slot == v.slot or not b.teams[v.side][slot].hp or not v.hp):
        return False
    return inflict(b, u, v, *args[-2:])


def _living(p):
    # As in trial_effects._living, a paired unit occupies a single live slot.
    return not p.memory['消逝'] and bool(p.hp or (p.reserve and p.reserve.hp))


def _flowers(b, u, v, rate, extra_rate, drain, extra_drain):
    team = b.teams[u.side]
    alive = sum(p is not u and _living(p) for p in team)
    fallen = sum(p is not u and p.out and not p.memory['消逝'] for p in team)
    # Skill 27949 and glossaries 498/499 name the stackable mark 群芳.
    # Only the formatting override substitutes the single-use 群辉.
    layers = u.charges['群芳加护']
    reduction = min(100, alive*rate + layers*extra_rate)
    previous = u.charges['芳缀山河减粉']
    if reduction > previous:
        u.charges['芳缀山河减粉'] = reduction
    amount = fallen*drain + layers*extra_drain
    taken = amount and b.drain(u, v, amount, '固定')
    return bool(taken or reduction > previous)


def after_turn(b, u, v, sid, eid, args):
    # Both clauses observe the same fact. Recording it neither grants a
    # charge nor reports a hit. Field counters discard all history on leave.
    u.charges['星谱承伤回合'] = u.turn
    u.charges['星谱承伤'] = u.temp['技能承伤']
    return False


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if amount <= 0 or sid not in CASES.get(eid, {}) or sid not in u.skills:
        return amount
    if eid == 1800 and kind in ('固定', '百分比'):
        percent = u.charges.pop('芳缀山河减粉', 0)
        return amount * (100-percent) // 100
    if (eid == 1802 and kind == '攻击' and u.charges['繁星限伤次数']
            and b._current_attack(c, v, u) and c.id in v.skills):
        # Same bypasses as the engine's ordinary attack caps. Resolve the
        # engine helpers only at dispatch, after provider registration.
        from . import passives, registry
        if (not v.value('穿限') and not passives.ignores_caps(c)
                and not registry.trial_attack_has(c, 697, rules_version=b.rules_version)):
            u.spend('繁星限伤次数')
            return min(amount, u.charges.pop('繁星限伤'))
    return amount


def _field_hit(b, c, args):
    shield, cover, drain, _, percent, _ = args
    u, v = c.user, c.target
    stage = bool(u.value(_STAGE))
    u.shield += shield if stage else shield*2
    u.cover += cover*2 if stage else cover
    if stage:
        b.heal(u, c.damage*percent//100)
    else:
        b.drain(u, v, drain, '固定')
    # Read the field now. Its timer may expire before the next start.
    u.give('次元之琴·'+(_POOL if stage else _STAGE), 1, c.id, later=True, removable=False)
    return True


def start(b, u, v, sid, eid, args):
    # Soul 1601 owns each field's damage and battle-end effects. Withdraw
    # only the non-removable sure-hit clock granted with the old pool.
    for field, duration in ((_STAGE, args[3]), (_POOL, args[5])):
        key = '次元之琴·'+field
        if u.value(key) != sid:
            continue
        del u.effects[key]
        pool = u.effects.pop(_POOL, None)
        if pool and not pool.removable and u.effects.get('必中') == pool:
            del u.effects['必中']
        u.effects.pop(_STAGE, None)
        u.give(field, duration, removable=False)
        if field == _POOL:
            u.give('必中', duration, removable=False)
        return True
    return False


def verdict(b, c, eid, args, ko):
    if not ko or not c.user.hp or c.target.hp or c.target.reserve or c.target.temp['主动退场']:
        return False
    u = c.user
    recovered = b.heal(u, u.maxhp)
    # Glossaries 230/231. Both marks persist and share one fifty-layer cap.
    step, count = args
    layers = u.memory['堕龙残怨']
    room = max(0, 50-layers-u.memory['黯龙余恨'])
    gain = min(room, layers//step*count)
    if gain:
        u.memory['黯龙余恨'] += gain
    return bool(recovered or gain)


def prepare(b, c, eid, args):
    power, floor = args
    if lit := c.user.memory['雷辰']:
        c.power += power*lit
        return True
    minimum = floor * sum(map(_living, b.teams[c.user.side]))
    if minimum <= c.floor:
        return False
    c.floor = minimum
    return True


def _equalize(b, u, v):
    # Resolve tied minima in roster order. The reduction uses cap growth,
    # regardless of recovery prevention or the recipient's current health.
    target = min((p for p in b.teams[v.side] if p.hp and not p.memory['消逝']),
                 key=lambda p: p.maxhp, default=None)
    if not target or target.maxhp >= u.maxhp:
        return False
    gain = u.maxhp-target.maxhp
    b.limit_hp(target, u.maxhp, src=u, reason='劫数·限界归无')
    b.heal(target, gain)
    for key in STAGES[:5]:
        target.base[key] = max(1, target.base[key]-min(50, gain))
    return True


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid in (1562, 1600):
        if inflict(b, u, v, *args[:2]):
            u.give(_SWITCH, args[-3], c.id, later=True)
            return True
        if eid == 1600:
            u.give('必暴', args[2], later=True)
            return True
    if eid == 1800:
        return _flowers(b, u, v, *args)
    if eid in (1801, 1802):
        if u.turn <= 1 or u.charges['星谱承伤回合'] != u.turn-1:
            return False
        taken = u.charges['星谱承伤']
        if eid == 1801 and not taken:
            return bool(b.damage(u, v, v.maxhp//args[0], '百分比'))
        if eid == 1802 and taken:
            u.charges['繁星限伤次数'] = args[0]
            u.charges['繁星限伤'] = taken
            return True
    if eid == 1813:
        return _field_hit(b, c, args)
    if eid == 2235:
        return b.change(u, 2 if u.memory['命运晨星'] else 1)
    if eid == 2290 and u.memory['雷辰']:
        return b.change(u, u.memory['雷辰'])
    if eid == 2296:
        return _equalize(b, u, v)
    return False
