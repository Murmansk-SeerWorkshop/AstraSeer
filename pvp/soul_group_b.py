"""Rule-5 trial soulmarks, group B. Registration and _verified live upstream."""
from . import soul_group_b_early, soul_group_b_middle, soul_group_b_late, soul_group_b_tail


_PARTS = (soul_group_b_early, soul_group_b_middle, soul_group_b_late, soul_group_b_tail)
_BY_MARK = {sid: part for part in _PARTS for sid in part.MARKS}
MARKS = {sid: part.MARKS[sid] for sid, part in _BY_MARK.items()}


def _handler(b, u, phase):
    if (b.rules_version < 5 or not b.experimental or not u.trial_only or not u.hp
            or b.front(u.side) is not u):
        return None
    part = _BY_MARK.get(u.soul)
    if part and (u.uid, u.soul_eid) == MARKS[u.soul][:2]:
        return getattr(part, phase, None)
    return None


def _phase(b, u, v, name):
    if v is b.enemy(u) and (callback := _handler(b, u, name)):
        callback(b, u, v)


def enter(b, u, v):
    _phase(b, u, v, 'enter')


def start(b, u, v):
    _phase(b, u, v, 'start')


def finish(b, u, v):
    _phase(b, u, v, 'finish')


def after_turn(b, u, v):
    _phase(b, u, v, 'after_turn')


def priority_bonus(b, u, mid):
    if mid in u.skills and (callback := _handler(b, u, 'priority_bonus')):
        return callback(b, u, mid)
    return 0


def _current_target(b, c):
    return c.target is b.enemy(c.user) and c.target.entries == c.target_entry


def _attack(b, c, phase):
    if (c.move.attack and not c.invalid and not c.missed and c.user_entry == c.user.entries
            and _current_target(b, c) and (callback := _handler(b, c.user, phase))):
        callback(b, c)


def prepare(b, c):
    if c.target.hp:
        _attack(b, c, 'prepare')


def after_attack(b, c):
    if c.damage > 0:
        _attack(b, c, 'after_attack')


def used(b, c):
    # A target can already be gone. Individual handlers still need to settle
    # the owner's counters and restore any cast-local damage modifiers.
    if c.user_entry == c.user.entries and (callback := _handler(b, c.user, 'used')):
        callback(b, c)


def opponent_used(b, u, c):
    if (c.target is u and c.user is b.enemy(u) and c.target_entry == u.entries
            and c.user_entry == c.user.entries and (callback := _handler(b, u, 'opponent_used'))):
        callback(b, u, c)
