"""Rule 5 trial soulmarks for owners 4364–4706. Registration lives upstream."""
from . import soul_group_c_early, soul_group_c_late, soul_group_c_middle


_GROUPS = (soul_group_c_early, soul_group_c_middle, soul_group_c_late)
_MODULE = {sid: group for group in _GROUPS for sid in group.MARKS}
MARKS = {sid: group.MARKS[sid] for sid, group in _MODULE.items()}
if len(MARKS) != sum(len(group.MARKS) for group in _GROUPS):
    raise ValueError('C 组魂印编号重复')


def _handler(u, name):
    # 1588 and 2080 share both owner and EID. Route by mark, then validate
    # the battle and participants in the subgroup, also for its direct tests.
    return getattr(_MODULE.get(u.soul), name, None)


def _phase(name, b, u, v):
    handler = _handler(u, name)
    if handler and b.enemy(u) is v:
        handler(b, u, v)


def enter(b, u, v):
    _phase('enter', b, u, v)


def start(b, u, v):
    _phase('start', b, u, v)


def finish(b, u, v):
    _phase('finish', b, u, v)


def turn_end(b, u, v):
    _phase('turn_end', b, u, v)


def after_turn(b, u, v):
    _phase('after_turn', b, u, v)


def priority_bonus(b, u, mid):
    handler = _handler(u, 'priority_bonus')
    return handler(b, u, mid) if handler else 0


def prepare(b, c):
    if handler := _handler(c.user, 'prepare'):
        handler(b, c)


def used(b, c):
    if handler := _handler(c.user, 'used'):
        handler(b, c)


def opponent_used(b, u, c):
    if handler := _handler(u, 'opponent_used'):
        handler(b, u, c)


def verdict(b, c, ko):
    handler = _handler(c.user, 'verdict')
    if handler and (c.bypass or not (c.invalid or c.missed)):
        handler(b, c, ko)
