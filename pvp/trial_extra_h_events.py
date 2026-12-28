"""Rules-5 H clauses resolved per attack segment or when a status ends."""
from .peak_terms import stage_change
from .terms import status_name
from .trial_extra_a_common import inflict


_SEGMENTS = ('prepare', 'segment_hit')
CLAUSES = {
    1139: ('iconHit', ('hit', 'status_removed'), {
        28941: (3, 30, 30), 37739: (2, 1, 1), 37810: (2, 32, 32),
    }),
    1172: ('iconHit', _SEGMENTS, {37381: (1, 5, 10, 20, 1, 0, 0, 0, 1, 1)}),
    1454: ('iconHit', _SEGMENTS, {35375: (5, 10, 20, 100)}),
}


def _attack(b, u, v, sid, eid, c):
    return (c.id == sid and sid in u.skills and u.hp and b._current_attack(c, u, v)
            and c.allows(eid))


def prepare(b, c, eid, args):
    if eid not in (1172, 1454) or not _attack(b, c.user, c.target, c.id, eid, c):
        return False
    # 1172 encodes the single turn as an extra leading argument. As for
    # native 31, choose the count once. The engine stops on a knockout.
    low, high = args[1:3] if eid == 1172 else args[:2]
    c.hits = b.rng.randint(low, high)
    return True


def segment_hit(b, u, v, sid, eid, args, c, index):
    # A shield can absorb the whole segment. Later segments have their own
    # Cast with hits=1, so c.hits is not the bound on the segment index.
    if (eid not in (1172, 1454) or not _attack(b, u, v, sid, eid, c)
            or type(index) is not int or not 0 <= index < args[2 if eid == 1172 else 1]):
        return False
    if eid == 1172:
        return b.chance(args[3] / 100) and b.change(u, *stage_change(args[4:]))
    return bool(v.hp and b.chance(args[2] / 100) and b.damage(u, v, args[3], '固定'))


def hit(b, c, eid, args):
    if eid != 1139:
        return False
    u, v = c.user, c.target
    turns, code, watched = args
    name = status_name(code)
    # Both purges precede both applications. As in 547, self goes first,
    # so an opposing reflection alone cannot arm the recovery.
    removed = b.purge(u)
    removed |= b.purge(v)
    own = inflict(b, u, u, name, turns=turns)
    if own and name == status_name(watched):
        # A field charge survives subsequent purges but not a switch. An
        # unchanged longer status or conversion to 星赐 never grants it.
        u.charges['解除回复·' + name] = c.id
    other = inflict(b, u, v, name, turns=turns)
    return removed or own or other


def status_removed(b, u, v, sid, eid, args, status, reason):
    if eid != 1139 or status != status_name(args[2]):
        return False
    key = '解除回复·' + status
    if u.charges[key] != sid:
        return False
    if reason in ('转化', '转移'):
        del u.charges[key]
        return False
    if reason not in ('解除', '到期') or status in u.status:
        return False
    # Consume before healing, including at full HP or under recovery denial.
    del u.charges[key]
    return bool(u.hp and b.heal(u, u.maxhp))
