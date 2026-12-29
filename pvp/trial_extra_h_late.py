"""Rules 5, assignment H 2035–2396. Source signatures from SeerAPI 4c7b35c4."""
from .peak_terms import stage_change
from .terms import status_name
from .trial_extra_h_common import actual_use, applied, clear_protection, landed_attack


_PULSE = ('hit', 'used')
CLAUSES = {
    2035: ('iconHit', _PULSE, {29349: (1, 3, 1)}),
    2054: ('iconHit', _PULSE, {28381: (2, 1)}),
    2193: ('iconHit', _PULSE, {29330: (100, 14, 3, 0, 1, 1, 1, 1, 1, 1, 2)}),
    2230: ('iconHit', _PULSE, {38227: (4, 2, 100, 36)}),
    2254: ('iconHit', ('hit', 'damage_bonus'), {28942: (10, 10, 1)}),
    2318: ('iconHit', 'hit', {38010: ()}),
    2324: ('iconHit', 'hit', {38042: (50, 25)}),
    2360: ('iconHit', 'hit', {29187: (50,)}),
    2367: ('iconHit', 'hit', {29346: (1, 2, 4)}),
}


def _clear_both(b, u, v, percent):
    removed = False
    for unit in (u, v):
        for positive in (True, False):
            removed |= bool(b.clear_stages(unit, positive))
    for unit in (u, v):
        removed |= bool(clear_protection(b, unit))
    if removed:
        b.damage(u, v, v.maxhp * percent // 100, '百分比')
        b.grant_attack_reflect(u, 1)
    return removed


def _blood_sea(b, u, v, args):
    # 2367 checks both sides before any status is removed. Each later
    # condition is independent, even at the user's stage cap.
    own, foe = bool(u.status), bool(v.status)
    changed = b.change(u, args[0] * (2 if own and foe else 1))
    if foe:
        b.cleanse(v)
        v.give('禁换', args[1], later=True)
    if own:
        b.cleanse(u)
        for ally in b.teams[u.side]:
            if ally.hp and not ally.memory['消逝']:
                b.heal(ally, ally.maxhp // args[2])
    return changed or own or foe


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2035:
        u.charges[f'命中耗尽PP·{c.id}'] = args[0]
    elif eid == 2054:
        u.give('暴击后免异常', args[0], c.id, later=True)
    elif eid == 2193:
        if u.up or not v.hp:
            return False
        if applied(b, u, v, status_name(args[1]), args[0]/100):
            u.give('狂暴后随招强化', args[2], c.id)
        else:
            v.give('封属', args[10], missed_window=v.acted)
    elif eid == 2230:
        u.give('随招恢复或沸涌', args[0], c.id)
    elif eid == 2254:
        # As in 4717's soul 1919, reduce the current cap, not the base
        # panel. Only this cast's effective reduction earns whole steps.
        before = u.maxhp
        if before <= 1:
            return False
        b.limit_hp(u, before * (100 - args[0]) // 100, src=u, reason='宇宙胎动')
        u.memory['宇宙胎动增伤'] += (before - u.maxhp) // args[1] * args[2]
    elif eid == 2318:
        # The consumed shield explicitly counts as broken (111, 373).
        spent = b.consume_shield(u, broken=True)
        if not spent:
            return False
        b.damage(u, v, spent + spent // 400 * 40, '百分比')
    elif eid == 2324:
        removed = clear_protection(b, v)
        if not removed:
            return False
        partial = sum(v.pp[m.id] < m.pp for m in v.skills.values())
        amount = removed * args[0] * (100 + partial * args[1]) // 10000
        b.damage(u, v, amount, '百分比')
    elif eid == 2360:
        return _clear_both(b, u, v, args[0])
    elif eid == 2367:
        return _blood_sea(b, u, v, args)
    else:
        return False
    return True


def used(b, u, v, sid, eid, args, c):
    if eid == 2035:
        # 431, 433 and 246. The grant is already active. Suppressing the
        # next move's own hit clauses does not invalidate its attack.
        if (not landed_attack(u, v, c, require_effects=False)
                or not u.spend(f'命中耗尽PP·{sid}')):
            return False
        # The regular cast cost has already been paid. Spend only what
        # remains, without invoking the separate PP-clearing reaction.
        spent = -b.pp(u, -u.pp[c.pp_slot], (c.pp_slot,))
        if spent >= args[1] and v.hp:
            b.change(v, -(spent // args[1]) * args[2])
        return True
    if not actual_use(u, v, c):
        return False
    if eid == 2054 and u.value('暴击后免异常') == sid:
        # Suppressing hit clauses does not cancel a critical strike (113).
        if c.crit and b._current_attack(c, u, v):
            u.charges['免异常'] = max(u.charges['免异常'], args[1])
            return True
    if eid == 2193 and u.value('狂暴后随招强化') == sid:
        # skill_effect_param 4[0] = 自身, followed by the six-stage vector.
        return b.change(u, *stage_change(args[4:10]))
    if eid == 2230 and u.value('随招恢复或沸涌') == sid:
        return bool(b.heal(u, u.maxhp // args[1])) or applied(b, u, v, status_name(args[3]), args[2]/100)
    return False


def damage_bonus(b, u, v, sid, eid, args, c):
    if eid == 2254 and actual_use(u, v, c) and c.move.attack and not c.invalid and not c.missed:
        return u.memory['宇宙胎动增伤'] / 100
    return 0
