"""Trial responses to removed boosts, removed timers and incoming ailments."""
from .state import is_control
from .terms import combat, status_name
from .trial_extra_i_common import acted, active, applied, arm, key


_CLEAR = ('hit', 'boosts_cleared')
_REFLECT = ('hit', 'reflect_status')
RULES = {
    573: ('iconHit', _CLEAR, {24587: (3, 100, 8, 2), 26688: (3, 100, 7, 2),
                             27499: (3, 100, 7, 2)}),
    834: ('iconHit', _CLEAR, {27348: (3, 2)}),
    1109: ('iconHit', _CLEAR, {26920: (3, 3)}),
    1474: ('iconHit', _CLEAR, {26809: (3, 100)}),
    1687: ('iconHit', _REFLECT, {29055: (3,)}),
    1932: ('iconHit', _REFLECT, {29188: (5, 14)}),
    2039: ('iconHit', _CLEAR, {28884: (3, 100, 0, 1), 29370: (3, 100, 15, 1),
                              29426: (4, 100, 11, 1)}),
    2109: ('iconHit', ('hit', 'status_immunity'), {28586: (1,)}),
    2238: ('iconHit', ('hit', 'purged'), {28884: (3, 2), 28989: (3, 2)}),
    2260: ('iconHit', 'hit', {29256: (4, 30)}),
    2271: ('iconHit', _CLEAR, {28989: (3, 100, 19, 1), 29464: (4, 100, 9, 2)}),
    2445: ('iconHit', 'hit', {29330: (100, 8, 3)}),
}


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2271 and not callable(getattr(b, 'grant_next_crit', None)):
        return False
    if eid == 2445:
        if not u.up:
            return False
        if not applied(b, u, u, status_name(args[1]), args[0]):
            u.give('锁强化', args[2], missed_window=acted(v))
        return True
    if eid == 2109:
        # The engine spends 免异常 before notifying us. Remember the balance
        # so that unrelated immunity or resistance cannot trigger both clears.
        u.charges['免异常'] = max(u.charges['免异常'], args[0])
        u.charges[key(c.id, eid)] = u.charges['免异常']
        return True
    if eid == 2260:
        u.give('例外免异常', args[0], args[1], missed_window=acted(v))
        return True
    return arm(b, u, c.id, eid, args[0], later=acted(v))


def reflect_status(b, u, v, sid, eid, args, status):
    # Glossary 409. The engine owns duration, timing and the no-rebound guard.
    if not active(b, u, sid, eid):
        return False
    if eid == 1687:
        return is_control(b, status)
    return eid == 1932 and status in combat()['statuses'].values() and status != status_name(args[1])


def boosts_cleared(b, u, v, sid, eid, args, removed):
    if not removed or not active(b, u, sid, eid):
        return False
    # The engine sets acted only at action end. A clearing move already in
    # progress cannot itself be stopped by the resulting seal or control.
    later = acted(v) or bool(v.temp['行动开始'])
    if eid == 834:
        v.give('封属', args[1], later=later)
        return True
    if eid == 1109:
        return bool(b.drain(u, v, v.maxhp//args[1]))
    if eid == 1474:
        return bool(b.damage(u, v, len(removed)*args[1], '固定'))
    if eid == 573:
        return applied(b, u, v, status_name(args[2]), args[1], args[3], later=later)
    if eid == 2271:
        grant = getattr(b, 'grant_next_crit', None)
        if not callable(grant):
            return False
        return applied(b, u, v, status_name(args[2]), args[1], later=later) or grant(u, args[3])
    if eid == 2039:
        if not applied(b, u, v, status_name(args[2]), args[1], later=later):
            # Glossary 318 invalidates the attack, including on-hit effects.
            u.charges['免攻'] = max(u.charges['免攻'], args[3])
        return True
    return False


def purged(b, u, v, sid, eid, args, removed):
    # The marker itself has already gone. The engine supplies its active value.
    source = removed.get(key(sid, eid))
    if eid == 2238 and type(source) is int and source == sid:
        u.charges['免异常'] = max(u.charges['免异常'], args[1])
        return True
    return False


def status_immunity(b, u, v, sid, eid, args, status):
    marker = key(sid, eid)
    if u.charges['免异常'] >= u.charges[marker]:
        return False
    # Consume first. Either removal can provoke a nested status attempt.
    del u.charges[marker]
    purged = b.purge(v)
    return bool(b.clear_stages(v) or purged)
