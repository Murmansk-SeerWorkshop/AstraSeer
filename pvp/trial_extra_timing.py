"""738 on the three trial owners. The two standard users keep their own hooks."""
from .primitives import suppress_next_attacks

TAGS = {738: 'iconHit'}
WINDOWS = {25171: (3, 2), 28211: (4, 1), 38225: (2, 1)}


def compile_clause(sid, eid, args):
    if eid == 738 and sid in WINDOWS and args == WINDOWS[sid]:
        return 'hit', 'opponent_used'


def hit(b, c, eid, args):
    c.user.give('属性技反制', args[0], c.id, missed_window=c.target.acted)
    return True


def opponent_used(b, u, v, sid, eid, args, c):
    if u.value('属性技反制') != sid or c.move.attack or not v.hp:
        return False
    suppress_next_attacks(v, args[1])
    return True
