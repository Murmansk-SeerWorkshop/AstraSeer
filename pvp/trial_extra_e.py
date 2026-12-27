"""Reviewed group E clauses from SeerAPI 4c7b35c4, for rules-5 trial casts.

The caller owns learnset and tag validation, slot order and trigger logging.
Only the exact observed (skill, effect, arguments) triples are eligible.
"""
from . import trial_extra_e_early as early, trial_extra_e_late as late, trial_extra_e_middle as middle
from .catalog import STAGES


_PREPARE = {
    132: {35742: ()},
    606: {30908: (0,), 33694: (1,)},
    1086: {32178: (50,)},
    1252: {33950: (2, 2, 3, 3), 37918: (2, 2, 4, 4), 38676: (2, 2, 3, 3)},
}
_HIT = {664: {38452: ()}, 1867: {36132: (4,)}, 2592: {38550: (0, 1)}}
_HANDLERS = {eid: group.hit for group in (early, middle, late) for eid in group.CASES}
_CASES = {**_PREPARE, **_HIT, **early.CASES, **middle.CASES, **late.CASES}
TAGS = {eid: 'iconHit' for eid in _CASES}


def compile_clause(sid: int, eid: int, args: tuple) -> str | None:
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args) or _CASES.get(eid, {}).get(sid) != args):
        return None
    return 'prepare' if eid in _PREPARE else 'hit'


def _enabled(b, c, eid, args, phase):
    return (b.rules_version >= 5 and c.user.trial_only and c.id in c.user.skills
            and (c.bypass or not (c.invalid or c.missed or c.hit_muted))
            and compile_clause(c.id, eid, args) == phase)


def prepare(b, c, eid, args) -> bool:
    if not c.move.attack or c.invalid or c.missed or not _enabled(b, c, eid, args, 'prepare'):
        return False
    u, v = c.user, c.target
    if eid in (132, 606):
        # Parameter 7 maps 0 to higher and 1 to lower. Equal HP never qualifies.
        matches = u.hp > v.hp if eid == 606 and args[0] == 0 else u.hp < v.hp
        if not matches:
            return False
        c.power *= 2
    elif eid == 1086:
        if u.hp >= v.hp:
            return False
        c.multiplier *= 1 + args[0]/100  # Same wording and phase as 1021.
    else:  # 1252. The lower HP tier replaces the first multiplier.
        divisor, factor, lower, stronger = args
        if u.hp*divisor >= u.maxhp:
            return False
        c.multiplier *= stronger if u.hp*lower < u.maxhp else factor
    return True


def hit(b, c, eid, args) -> bool:
    if not _enabled(b, c, eid, args, 'hit'):
        return False
    if eid in _HANDLERS:
        return _HANDLERS[eid](b, c, eid, args)
    u, v = c.user, c.target
    if eid == 2592:
        # Parameters 4[0] and 2[1] select the user's current defense.
        return c.damage == 0 and bool(b.damage(u, v, u.stat(STAGES[args[1]]), '固定'))
    # 664 / 1867 follow 30516 / 37194. Only direct damage is prevented.
    if not c.first:
        return False
    if eid == 1867:
        b.drain(u, v, v.maxhp//args[0])
    u.give('免攻击', 1)
    return True
