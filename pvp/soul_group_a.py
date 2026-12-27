"""Optional trial soulmarks for group A. Registration belongs to trial_souls."""
from . import soul_group_a_early, soul_group_a_middle, soul_group_a_late, soul_group_a_tail


_GROUPS = (soul_group_a_early, soul_group_a_middle, soul_group_a_late, soul_group_a_tail)
_OWNERS = {sid: group for group in _GROUPS for sid in group.MARKS}
MARKS = {sid: group.MARKS[sid] for sid, group in _OWNERS.items()}


def _handler(b, u, phase):
    """Dispatch by soul ID, never by a possibly shared owner or EID alone."""
    mark = MARKS.get(u.soul)
    if (mark and b.rules_version >= 5 and u.trial_only and u.hp and u is b.front(u.side)
            and (u.uid, u.soul_eid) == mark[:2]):
        return getattr(_OWNERS[u.soul], phase, None)


def _phase(b, u, v, phase):
    handler = _handler(b, u, phase)
    if handler and v is b.enemy(u):
        handler(b, u, v)


def enter(b, u, v):
    _phase(b, u, v, 'enter')


def start(b, u, v):
    _phase(b, u, v, 'start')


def finish(b, u, v):
    _phase(b, u, v, 'finish')


def turn_end(b, u, v):
    _phase(b, u, v, 'turn_end')


def after_turn(b, u, v):
    _phase(b, u, v, 'after_turn')


def priority_bonus(b, u, mid):
    handler = _handler(b, u, 'priority_bonus')
    return handler(b, u, mid) if handler and mid in u.skills else 0


def _same_pair(b, c):
    # An expelled unit can return to the very same slot during a cast.
    return (c.user is b.front(c.user.side) and c.user.entries == c.user_entry
            and c.target is b.enemy(c.user) and c.target.entries == c.target_entry)


def prepare(b, c):
    handler = _handler(b, c.user, 'prepare')
    if handler and c.target.hp and b._current_attack(c, c.user, c.target):
        handler(b, c)


def after_attack(b, c):
    handler = _handler(b, c.user, 'after_attack')
    if handler and c.damage > 0 and b._current_attack(c, c.user, c.target):
        handler(b, c)


def used(b, c):
    # A use can be invalid or displace the foe. The owner's counters and
    # cast-local cleanup still run. Targeted effects check the foe's entry.
    handler = _handler(b, c.user, 'used')
    if handler and not c.bonus and c.user.entries == c.user_entry:
        handler(b, c)


def opponent_used(b, u, c):
    handler = _handler(b, u, 'opponent_used')
    if handler and c.target is u and _same_pair(b, c):
        handler(b, u, c)


def verdict(b, c, ko):
    handler = _handler(b, c.user, 'verdict')
    if handler and _same_pair(b, c):
        handler(b, c, ko)
