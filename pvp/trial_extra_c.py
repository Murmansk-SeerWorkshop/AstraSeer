"""Exact SeerAPI 4c7b35c4 signatures for the C group of trial rules 5.

The trial compiler owns clause order, native coverage, tags and trigger logs.
Only complete clauses with a single supported phase are listed here.
"""
from .catalog import STAGES, effectiveness
from .peak_terms import stage_change
from .terms import status_name


# Effect ID -> (trigger icon, phase, original skill ID -> argument tuple).
RULES = {
    36: ('iconHit', 'hit', {10210: (100,)}),
    53: ('iconHit', 'hit', {21305: (2, 2), 28647: (2, 2)}),
    64: ('iconHit', 'prepare', {14623: ()}),
    89: ('iconHit', 'hit', {24184: (2, 3), 25572: (3, 2)}),
    131: ('iconHit', 'hit', {29231: (1,)}),
    137: ('iconHit', 'hit', {22663: ()}),
    186: ('iconHit', 'hit', {13118: (1, 50, 1), 14271: (4, 100, 1)}),
    193: ('iconHit', 'prepare', {13154: (5,)}),
    404: ('iconHit', 'hit', {21699: ()}),
    436: ('iconHit', 'hit', {14104: (20,), 37003: (40,)}),
    458: ('iconHit', 'hit', {38213: (100,)}),
    501: ('iconHit', 'hit', {37916: (300, 1, 2)}),
    533: ('iconHit', 'hit', {34409: ()}),  # 28833 supplies [0] despite zero declared arguments.
    581: ('iconHit', 'hit', {32667: (600,)}),
    610: ('iconInherent', 'priority', {24319: (1,)}),
    622: ('iconHit', 'hit', {24731: (1, 1, 1, 1, 1, 1, 50)}),
    646: ('iconHit', 'hit', {37640: (-2, 0, -2, 0, -2, 0)}),
    690: ('iconHit', 'hit', {23771: (3,), 28294: (3,)}),
    706: ('iconHit', 'hit', {23837: (2,)}),
    782: ('iconHit', 'hit', {33753: (50, 2, 10, 100)}),
    788: ('iconHit', 'hit', {30906: (1,)}),
    814: ('iconHit', 'hit', {32455: (40,)}),
    838: ('iconHit', 'verdict', {18197: (200,)}),
    874: ('iconHit', 'hit', {26331: (3, 300), 37086: (3, 350)}),
    916: ('iconHit', 'hit', {29232: (100, 20)}),
    1000: ('iconHit', 'hit', {37377: (100, 1, 200)}),
    1080: ('iconInherent', 'priority', {34592: ()}),
    1131: ('iconHit', 'hit', {34592: (100, 300, 200, 400)}),
    1201: ('iconHit', 'hit', {35281: (70, 6, 1, 2)}),
    1237: ('iconHit', 'hit', {31141: ()}),
    1281: ('iconHit', 'hit', {31529: ()}),
    1352: ('iconHit', 'hit', {28209: (1,)}),
    1468: ('iconHit', 'hit', {37916: (300, 1)}),
    1549: ('iconHit', 'hit', {35647: (1,)}),
    1574: ('iconHit', 'hit', {37356: (10, 15, 40)}),
    1607: ('iconHit', 'verdict', {34598: (3,)}),
    1632: ('iconHit', 'hit', {36669: (200, 2, 200)}),
    1701: ('iconHit', 'prepare', {37000: (50,)}),
    1925: ('iconHit', 'hit', {36995: (4,)}),
    2025: ('iconInherent', 'priority', {36669: ()}),
}
TAGS = {eid: row[0] for eid, row in RULES.items()}

# Parameter 5 index 1 = 雄性. Trial panels omit gender. This is the intersection
# of the 120 roster IDs with 4c7b35c4 pet_gender/1, checked against pet.gender.
_MALE = frozenset({
    2987, 3022, 3056, 3237, 3291, 3311, 3378, 3406, 3407, 3414, 3425, 3432,
    3467, 3491, 3516, 3524, 3532, 3541, 3550, 3577, 3586, 3637, 3683, 3724,
    3739, 3741, 3788, 3847, 3886, 3896, 3940, 3941, 3994, 4004, 4125, 4126,
    4163, 4186, 4187, 4258, 4354, 4355, 4358, 4421, 4422, 4444, 4468, 4502,
    4515, 4532, 4554, 4586, 4618, 4644, 4648, 4649, 4661, 4676, 4765, 4766,
    4800, 4902, 4921, 4930, 4933, 4946, 4947, 4995, 13311,
})


def compile_clause(sid, eid, args: tuple):
    """Decline unknown combinations, including bools or floats equal to integers."""
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(x) is not int for x in args)):
        return None
    rule = RULES.get(eid)
    return rule[1] if rule and rule[2].get(sid) == args else None


def _eligible(b, u, sid, eid, args, phase):
    return (b.rules_version >= 5 and u.trial_only and compile_clause(sid, eid, args) == phase
            and sid in u.skills)


def _active(b, c, eid, args, phase):
    # All non-priority effects in this group are iconHit (glossary 246).
    return ((c.bypass or not (c.invalid or c.missed or c.hit_muted))
            and _eligible(b, c.user, c.id, eid, args, phase))


def priority(b, u, mid, eid, args):
    if not _eligible(b, u, mid, eid, args, 'priority') or not u.hp or b.front(u.side) is not u:
        return 0
    if eid == 610 and effectiveness(b.enemy(u).element, u.element) > 1:
        return args[0]
    if eid == 1080:
        # last_move is updated on actual use and cleared on departure.
        return int(u.last_move == mid)
    return int(eid == 2025 and not u.status)


def prepare(b, c, eid, args):
    if not c.move.attack or not _active(b, c, eid, args, 'prepare'):
        return False
    # Glossary 3 halves power for a burn. These multiply damage once.
    if ((eid == 64 and {'烧伤', '冻伤', '中毒'}.intersection(c.user.status))
            or (eid == 193 and status_name(args[0]) in c.target.status)
            or (eid == 1701 and b.chance(args[0] * (1 if c.first else 2) / 100))):
        c.multiplier *= 2
        return True
    return False


def verdict(b, c, eid, args, ko):
    # Glossary 327. Defer both checks until after defeat responses.
    if ko or not _active(b, c, eid, args, 'verdict'):
        return False
    if eid == 838:
        # As on 60, fixed damage at turn end, only next turn.
        c.user.give('圣甲气魄', 1, args[0], later=True)
        return True
    if eid == 1607 and c.target.hp:
        return bool(b.damage(c.user, c.target, c.user.maxhp // args[0], '百分比'))
    return False


def _clear_stages(b, u, v):
    # Each lock is independent. Do not stop at the first successful removal.
    changed = False
    for unit in (u, v):
        changed |= bool(b.clear_stages(unit))
        changed |= bool(b.clear_stages(unit, False))
    return changed


def _applied(b, u, v, code, percent):
    # Glossary 319. inflict may succeed by converting the status to 星赐.
    name = status_name(code)
    old = v.status.get(name, 0)
    return b.inflict(u, v, name, chance=percent/100) and v.status.get(name, 0) > old


def _percent(c, base, step, cap):
    # The engine already counted this cast before resolving the hit.
    return min(cap, base + step*max(0, c.user.uses[c.id]-1))


def hit(b, c, eid, args):
    if not _active(b, c, eid, args, 'hit'):
        return False
    u, v = c.user, c.target
    if eid == 36 and v.hp and b.chance(args[0]/100):
        # Glossary 354. The separate 15% accuracy check already ran.
        b.ko(u, v)
        return True
    if eid == 53:
        # Both observed multipliers are exactly two, as on 776.
        u.give('攻击伤害翻倍', args[0], later=True)
        return True
    if eid == 89:
        # 24184 describes attack damage. Reuse the after-attack marker of 417.
        u.give('吸血', args[0], 1/args[1], later=True)
        return True
    if eid == 131 and v.uid in _MALE:
        # Glossaries 322 and 410. True damage is not reducible, and a
        # current-turn grant expires this turn even when moving second.
        for key in ('免攻击', '免固定', '免百分比'):
            u.give(key, 1)
        return True
    if eid == 137:
        cost = u.hp//2
        if cost:
            b.set_hp(u, u.hp-cost, '消耗', reason=c.move.name)
        return b.change(u, 2, ('atk', 'spe')) or bool(cost)
    if eid == 186 and not c.first and b.chance(args[1]/100):
        return b.change(u, args[2], (STAGES[args[0]],))
    if eid == 404:
        own = b.heal(u, u.maxhp)
        other = b.heal(v, v.maxhp)
        return bool(own or other)
    if eid == 436:
        # Glossary 416. On 37003 the foe's missing HP is a separate row (514).
        return bool(b.damage(u, v, (u.maxhp-u.hp)*args[0]//100, '百分比'))
    if eid == 458 and c.first:
        return bool(b.heal(u, c.damage*args[0]//100))
    if eid == 501:
        threshold, index, amount = args  # skill_effect_param/2 is zero-based.
        return c.damage < threshold and b.change(v, -amount, (STAGES[index],))
    if eid == 533:
        return _clear_stages(b, u, v)
    if eid == 581 and u.element == v.element:
        return bool(b.damage(u, v, args[0], '固定'))
    if eid == 622:
        amount, keys = stage_change(args[:-1])
        return b.change(u, amount*(2 if b.chance(args[-1]/100) else 1), keys)
    if eid == 646 and u.hp > v.hp:
        return b.change(v, *stage_change(args))
    if eid == 690:
        # The same 23771 clause in radiance relies on on_boosts_cleared.
        u.give('失强封属', args[0], later=True)
        return True
    if eid == 706:
        # As on 25892 / 1289, return only the debuffs actually removed.
        applied = False
        for key, amount in b.clear_stages(u, False).items():
            applied |= b.change(v, -amount*args[0], (key,))
        return applied
    if eid == 782:
        base, code, step, cap = args
        return _applied(b, u, v, code, _percent(c, base, step, cap))
    if eid == 788 and b.clear_stages(v):
        u.give('免异常', args[0], later=v.acted)  # Glossary 313.
        return True
    if eid == 814 and c.first:
        total = u.stat('def') + u.stat('spd')
        return bool(b.damage(u, v, total*args[0]//100, '百分比'))
    if eid == 874:
        # 26331 explicitly names attack damage. Glossary 313 delays the
        # three-turn window when the opponent has finished acting.
        u.give('免小伤', *args, later=v.acted)
        return True
    if eid in (916, 1000, 1201):
        if eid == 1201 and not c.first:
            return False
        if _applied(b, u, v, args[1], args[0]):
            return True
        if eid == 916:
            return bool(b.heal(u, u.maxhp))
        if eid == 1000:
            return bool(b.damage(u, v, args[2], '固定'))
        u.give('先制', *args[2:], later=True)
        return True
    if eid == 1131:
        bounds = args[2:] if u.up else args[:2]
        return bool(b.damage(u, v, b.rng.randint(*bounds), '固定'))
    if eid == 1237:
        # Clear stages before removing timed locks. Apply every operation
        # to both fronts, including when one side has nothing to clear.
        changed = False
        for p in (u, v):
            changed |= bool(b.pp(p, -99))
        changed |= _clear_stages(b, u, v)
        for p in (u, v):
            changed |= b.purge(p)
        return changed
    if eid == 1281:
        shield = b.clear_shield(u)
        if not shield:
            return False
        b.damage(u, v, shield, '固定')
        # As in 532 and 1005, the paired damage uses the requested amount.
        amount = u.maxhp//3
        if shield < 300:
            b.heal(u, amount)
        if shield != 300:
            b.damage(u, v, amount, '百分比')
        return True
    if eid == 1352 and b.clear_stages(u, False):
        b.change(u, args[0])
        return True
    if eid == 1468:
        # Glossaries 111/112 distinguish shield from cover. Try every
        # removal, even after success, then award the two effects only once.
        removed = _clear_stages(b, u, v)
        for unit in (u, v):
            removed |= bool(b.clear_shield(unit))
        if removed:
            b.damage(u, v, args[0], '固定')
            b.pp(v, -99, b.rng.sample(list(v.pp), args[1]))
        return removed
    if eid == 1549 and not c.first:
        u.give('攻击先制', 1, args[0], later=True)
        return True
    if eid == 1574:
        # As for 1163, this cast is already in uses. Here the first stat
        # is physical attack even though the move itself is special.
        percent = _percent(c, *args)
        amount = (u.stat('atk') + u.stat('spe')) * percent // 100
        return bool(b.damage(u, v, amount, '百分比'))
    if eid == 1632:
        # Glossary 323. Two separate drains, so a one-use reduction or
        # conversion on the first does not apply to the second.
        amount, threshold, extra = args
        loss = b.drain(u, v, amount, '固定')
        if any(pp < threshold for pp in v.pp.values()):
            loss += b.drain(u, v, extra, '固定')
        return bool(loss)
    if eid == 1925:
        return bool(b.drain(u, v, v.maxhp // args[0]))
    return False
