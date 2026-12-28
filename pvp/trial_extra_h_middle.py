"""Multi-phase trial clauses, H 1172–2021. SeerAPI 4c7b35c4."""
from .oracle import draw as draw_statuses
from .peak_terms import stage_change
from .trial_extra_b_middle import _STATUS_POOL
from .trial_extra_h_common import actual_use, applied, spend_attack


_PULSE = ('hit', 'used')
CLAUSES = {
    1226: ('iconHit', ('hit', 'incoming_damage', 'turn_end'), {
        25635: (3, 300, 300), 29230: (3, 200, 200), 29349: (3, 300, 300),
    }),
    1240: ('iconHit', ('verdict', 'used'), {31143: (1, 3)}),
    1294: ('iconHit', ('hit', 'turn_end'), {28906: (), 31614: (), 38064: (), 38451: ()}),
    1303: ('iconHit', _PULSE, {25899: (), 28885: ()}),
    1378: ('iconHit', ('hit', 'turn_end'), {28442: (1, 50, 3, 1, 0, 0, 0, 1, 1)}),
    1785: ('iconHit', _PULSE, {29056: (4, 3, 100)}),
    1842: ('iconHit', _PULSE, {28936: (4, 250, 350)}),
    1849: ('iconHit', _PULSE, {36390: (1, 3), 38228: (2, 3)}),
    1855: ('iconHit', _PULSE, {29426: (4, 2, 3)}),
    2021: ('iconHit', _PULSE, {28907: (4, 350, 2, 350)}),
}
_KEYS = {
    1226: '抵减攻击或吸取', 1294: '异常未触发后吸取', 1303: '低血吸取满血援护',
    1378: '逐回合攻速命中', 1785: '随招吸取满血援护', 1842: '随招比血吸取',
    1855: '随招恢复无强化附伤', 2021: '随招定额恢复或吸取',
}


def _clear(b, u, v, *, shields):
    changed = False
    for p in (u, v):
        for positive in (True, False):
            changed |= bool(b.clear_stages(p, positive))
        if shields:
            changed |= bool(b.clear_shield(p))
    return changed


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1226:
        # Glossary 313. A late cast can still earn the current turn's drain
        # unless the user has already lost HP to an attack.
        later = v.acted and bool(u.temp['技能承伤'])
        u.give(_KEYS[eid], args[0], c.id, later=later)
    elif eid == 1294:
        if not _clear(b, u, v, shields=True):
            return False
        if v.hp:
            # Like 36134 / 786. One genuine application is enough. The failed
            # branch is nested under a successful clear in the formatted text.
            results = [applied(b, u, v, s, 1) for s in draw_statuses(b, u, _STATUS_POOL, 2)]
            if not any(results):
                u.give(_KEYS[eid], 1, c.id, removable=False)
    elif eid == 1378:
        doubled = b.chance(args[1]/100)
        changed = b.change(u, args[0]*(2 if doubled else 1))
        if not (doubled and changed):
            u.give(_KEYS[eid], args[2], c.id)
    elif eid == 1849:
        if not _clear(b, u, v, shields=False):
            return False
        c._trial_h_next_attack = c.id, eid
    elif eid in (1303, 1785, 1842, 1855, 2021):
        u.give(_KEYS[eid], 4 if eid == 1303 else args[0], c.id)
    else:
        return False
    return True


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if eid == 1226 and kind == '攻击' and u.value(_KEYS[eid]) == sid:
        return max(0, amount-args[1])
    return amount


def turn_end(b, u, v, sid, eid, args):
    if u.value(_KEYS[eid]) != sid:
        return False
    if eid == 1226 and not u.temp['技能承伤'] and v.hp:
        return bool(b.drain(u, v, args[2], '固定'))
    if eid == 1294:
        del u.effects[_KEYS[eid]]
        return bool(v.hp and b.drain(u, v, v.maxhp//3))
    if eid == 1378:
        return b.change(u, *stage_change(args[3:]))
    return False


def verdict(b, c, eid, args, ko):
    if eid != 1240 or ko:
        return False
    c.user.charges[f'未击败后附伤·{c.id}'] = args[0]
    return True


def _drain_and_support(b, u, v, eid, args):
    # The literal 1303 uses the same pre-drain full-HP condition as 29420.
    if not v.hp:
        return False
    divisor, heal = (3, 100) if eid == 1303 else args[1:]
    full = u.hp == u.maxhp
    amount = v.maxhp*(2 if eid == 1303 and u.low else 1)//divisor
    loss = b.drain(u, v, amount)
    if full:
        restored = sum(b.heal(p, heal) for p in b.teams[u.side] if p is not u and p.hp)
        return bool(restored or loss)
    return bool(loss)


def used(b, u, v, sid, eid, args, c):
    if eid == 1849:
        return (spend_attack(u, v, c, sid, eid, args[0])
                and bool(b.damage(u, v, v.maxhp//args[1], '百分比')))
    if not actual_use(u, v, c):
        return False
    if eid == 1240:
        return u.spend(f'未击败后附伤·{sid}') and bool(b.damage(u, v, u.maxhp//args[1], '百分比'))
    if u.value(_KEYS[eid]) != sid:
        return False
    if eid in (1303, 1785):
        return _drain_and_support(b, u, v, eid, args)
    if eid == 1842:
        return bool(b.drain(u, v, args[2] if u.hp < v.hp else args[1], '固定'))
    if eid == 1855:
        # Same EID as 28091. A blocked heal does not prevent the extra damage.
        healed = b.heal(u, u.maxhp//args[1])
        loss = 0 if u.up else b.damage(u, v, v.maxhp//args[2], '百分比')
        return bool(healed or loss)
    if eid == 2021:
        if u.hp*args[2] < u.maxhp:
            return bool(b.drain(u, v, args[3], '固定'))
        return bool(b.heal(u, args[1]))
    return False
