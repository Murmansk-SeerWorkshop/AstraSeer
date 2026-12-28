"""Personal next-attack grants. SeerAPI 4c7b35c4, glossary 131."""
from .catalog import STAGES


CLAUSES = {
    1204: ('iconHit', 'hit', {38209: (1,)}),
    1690: ('iconHit', ('hit', 'start', 'used', 'leave'), {35072: (1,)}),
}
_FLAME = '沐曦皆烬燃·灼心之焰'


def _priority(u):
    # Applies to every attack, including a different move this turn. The
    # priority of the granting attack has already been determined.
    if not u.charges[_FLAME] or u.temp[_FLAME]:
        return False
    u.temp[_FLAME] = 1
    u.temp['攻击先制'] += 1
    return True


def hit(b, c, eid, args):
    u = c.user
    grant = getattr(b, 'grant_next_crit', None)
    if not grant or not grant(u, args[0]):
        return False
    if eid == 1690:
        # The engine has spent the old critical hit before slot 1. Save its
        # flame separately for used(), after slots 2 (1221) and 3 (1694).
        c._trial_1690_previous = u.charges[_FLAME]
        u.charges[_FLAME] = args[0]
        _priority(u)
    return True


def start(b, u, v, sid, eid, args):
    return _priority(u)


def _clear(u):
    active = u.charges.pop(_FLAME, 0)
    if u.temp.pop(_FLAME, 0):
        u.temp['攻击先制'] -= 1
    return bool(active)


def used(b, u, v, sid, eid, args, c):
    # Glossaries 431/598. Count the whole landed attack once, including
    # zero HP loss. A natural or soul critical hit alone is insufficient.
    if (not u.charges[_FLAME] or not b._current_attack(c, u, v)
            or c.id not in u.skills or not getattr(c, 'personal_crit', False)):
        return False
    if c.id == sid and hasattr(c, '_trial_1690_previous'):
        if not c._trial_1690_previous:
            return False
        c._trial_1690_previous = 0  # Keep only the new grant.
    else:
        _clear(u)
    b.change(u, 1, b.rng.sample(STAGES, 2))
    return True


def leave(b, u, v, sid, eid, args, reason):
    # reset_field drops charges but retains temp on a same-turn re-entry.
    return _clear(u)
