"""Timed reactions stay on the originating field slot until expiry, purge or exit."""


def key(sid, eid):
    return f'试验反制·{sid}·{eid}'


def arm(b, u, sid, eid, duration, *, later=False):
    if not u.hp or b.front(u.side) is not u:
        return False
    u.give(key(sid, eid), duration, sid, later=later)
    return True


def active(b, u, sid, eid):
    return bool(u.hp and b.front(u.side) is u and u.value(key(sid, eid)) == sid)


def applied(b, u, v, name, percent=100, turns=1, *, later=False):
    # Glossary 319. Conversion to 星赐 does not extend the requested ailment.
    before = v.status.get(name, 0)
    return (b.inflict(u, v, name, turns, chance=percent/100, later=later)
            and v.status.get(name, 0) > before)
