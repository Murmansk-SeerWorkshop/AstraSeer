"""Reviewed rule 5 skill effects that depend on one owner's named mechanics."""

from . import primitives as fx


# 4554. The matching 1764 soul owns passive immunities and any independent
# layer gained from choosing and landing an attack. Skills share these fields.
SIGILS = ('圣诰', '邪诲')
SIGIL_HITS = {
    2062: {36851: ()},
    2063: {28441: ()},
    2064: {28442: ()},
    2065: {36856: ()},
    2066: {36857: (3,)},
    2067: {28441: (3, 100, 40, 1)},
    2077: {28442: (5, 280, 2, 180)},
    2078: {36856: (280,)},
}


def _add_sigil(b, v, form):
    key = SIGILS[form]
    if not v.hp or v.memory[key] >= 3:
        return False
    v.memory[key] += 1
    b.note(v, f'{key} +1，现有{v.memory[key]}层')
    return True


def _annihilate(b, u, v, count):
    # Glossary 236. Consume a pair once, even if a packet is lethal. When
    # two types have different depths, retain all unmatched layers on the pet.
    changed = False
    for _ in range(count):
        if not u.hp or not v.hp or any(v.memory[key] <= 0 for key in SIGILS):
            break
        for key in SIGILS:
            v.memory[key] -= 1
            if v.memory[key+'已触发'] > 0:
                v.memory[key+'已触发'] -= 1
        v.give('湮灭', 1, removable=False)
        b.damage(u, v, 238, '真实', reason='湮灭')
        changed = True
    return changed


def _dual_conditions(b, u, v):
    timed, boosted = any(e.removable for e in v.effects.values()), bool(v.up)
    failed = changed = False
    if timed:
        changed = b.purge(v)
        failed = not changed
        changed |= _add_sigil(b, v, 0)
    if boosted and v.hp:
        reversed_boosts = bool(b.reverse_up(v))
        failed |= not reversed_boosts
        changed |= reversed_boosts
        changed |= _add_sigil(b, v, 1)
    if failed or (timed and boosted):
        changed |= _annihilate(b, u, v, 1)
    return changed


def sigil_hit(b, c, eid, args):
    u, v = c.user, c.target
    if (b.rules_version < 5 or not u.trial_only or u.uid != 4554 or not u.hp
            or c.id not in u.skills or SIGIL_HITS.get(eid, {}).get(c.id) != args):
        return False
    if eid == 2062:
        return bool(v.hp and _dual_conditions(b, u, v))
    if eid in (2063, 2064):
        form = eid - 2063
        changed = form != u.memory['形态']
        u.memory['形态'] = form
        if changed:
            b.note(u, '切换为'+('圣谕形态', '邪魇形态')[form])
        return changed
    if eid == 2065 and v.hp:
        if u.memory['形态'] == 0:
            effect = fx.drain_pp(2)
            result = effect.operation(b, u, v, *effect.args)
            return result.triggered if isinstance(result, fx.Outcome) else bool(result)
        v.give('封属', 2, later=v.acted)
        return True
    if eid == 2066:
        return _annihilate(b, u, v, args[0])
    if eid == 2067:
        turns, percent = args[:2]
        u.give('闪避攻击', turns, percent/100, later=v.acted)
        u.give('圣谕复苏', turns, c.id, later=v.acted)
        return True
    if eid == 2077:
        u.give('圣邪吸取', args[0], c.id, later=v.acted)
        return True
    if eid == 2078 and v.hp:
        loss = b.drain(u, v, args[0], '固定')
        if loss < 180 and _add_sigil(b, v, 1-u.memory['形态']):
            return True
        return bool(loss)
    return False


def sigil_use(b, u, v, args):
    # 2077. The threshold tests actual HP lost, not the requested amount
    # or the user's recovery. The bonus follows the current form.
    _, amount, divisor, extra = args
    loss = b.drain(u, v, amount*(2 if u.hp*divisor < u.maxhp else 1), '固定')
    if loss < 180 and v.hp:
        bonus = b.damage(u, v, extra, '真实', reason='圣邪吸取')
        added = _add_sigil(b, v, u.memory['形态'])
        return bool(loss or bonus or added)
    return bool(loss)


def sigil_expire(b, u, args):
    # 2067. Parameter 20[40] renders the full PP pool, 21[1] full HP.
    u.effects.pop('圣谕复苏')
    restored = b.pp(u, args[2])
    healed = b.heal(u, u.maxhp//args[3])
    return bool(restored or healed)
