"""Rule 5 attack clauses from SeerAPI 4c7b35c4. The provider checks bindings."""
from .terms import status_name
from .trial_extra_g_common import inflict


CLAUSES = {
    1952: ('iconHit', ('prepare', 'hit'), {37087: (100, 30)}),
    2240: ('iconHit', 'before_damage', {37751: (50,), 38515: (40,)}),
    2336: ('iconHit', 'before_damage', {38064: (100,)}),
}


def prepare(b, c, eid, args):
    if eid != 1952:
        return False
    c.ignore_positive_defense = True
    return True


def hit(b, c, eid, args):
    # Only the formula knows which positive stage was actually bypassed.
    # A critical hit may have cleared that stage before this callback.
    if (eid != 1952 or c.invalid or c.missed
            or not getattr(c, 'ignore_positive_defense', False)
            or not getattr(c, 'ignored_positive_defense', False)):
        return False
    chance, status = args
    return inflict(b, c.user, c.target, status_name(status), chance=chance / 100)


def before_damage(b, u, v, sid, eid, args, c):
    # Later segments inherit the adjustment. They must not cleanse or purge
    # a status or a timer newly applied in response to an earlier segment.
    if (not b._current_attack(c, u, v) or c.id != sid or not c.allows(eid)
            or getattr(c, 'segment', 0) or not u.hp or not v.hp):
        return False
    if eid == 2240 and (b.cleanse(u) or getattr(c, 'executor', False)):
        # Glossary 324. The engine reuses the roll after removing burn.
        c.power = c.power * (100 + args[0]) // 100
        return True
    if eid == 2336:
        # As in 1850, process both sides even if the first purge succeeds.
        # One independent factor (325), counting sides rather than effects.
        sides = b.purge(u) + b.purge(v)
        if sides:
            c.multiplier *= 1 + sides * args[0] / 100
            return True
    return False
