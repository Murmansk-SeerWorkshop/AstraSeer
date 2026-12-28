"""3994's skill listeners consume critical-source facts from the soul hook."""

CLAUSES = {
    (38677, 2654, (2, 1)): ('prepare', 'hit', 'enter', 'used'),
    (29539, 2655, (1, 3, 1)): ('hit', 'used'),
}
_CHARGES = '尘缨涣灭·狂怒余次'
_LAST = '彻霄之钟·上次攻击封属回合'


def observe_charges(u):
    # 2176 assigns these on entry and spends one per attack, even on a miss.
    # Both enter and used run after the corresponding soul handler.
    if u.soul == 2176 and u.charges['狂怒必暴']:
        u.charges[_CHARGES] = u.charges['狂怒必暴']
    else:
        u.charges.pop(_CHARGES, None)
    return False


def source_count(b, c, charged, innate):
    """607. Count distinct guarantees before accuracy and spending, even on failure."""
    u = c.user
    party = b.party[u.side]
    return sum(map(bool, (charged, innate, u.value('必暴'), u.value('觉醒'),
                          party.get('辛之印记', 0) >= b.turn, party.get('下次命中必暴'),
                          u.charges['个人下次必暴'], u.value('冰呪'), u.charges['破晓'])))


def prepare(b, c):
    # Glossary 607. Snapshot the same independent guarantees as 2176's
    # _rage_sources before the next-hit grant is spent. A charged guarantee
    # and a successful type conversion are two distinct sources. 1253 has
    # a different, chance-based guarantee recorded on this very cast.
    u = c.user
    grants = b.party[u.side]
    charged = u.soul == 2176 and u.charges[_CHARGES] > u.charges['狂怒必暴']
    innate = getattr(c, '_rage_source' if u.soul == 2176 else '_rage_lightning', False)
    count = sum((charged, bool(innate), bool(u.value('必暴')), bool(u.value('觉醒')),
                 grants.get('辛之印记', 0) >= b.turn, bool(grants.get('下次命中必暴'))))
    if b.rules_version >= 6:
        count = source_count(b, c, getattr(c, '_rage_charged', charged), innate)
    c._trial_2654 = (u.turn, count)
    return False  # Observe only. The actual critical result gates the hit.


def used(b, u, v, sid, eid, args, c):
    # The 2176 used hook runs first. It supplies the same source facts even
    # when an attack missed or was invalid and never reached prepare.
    if (c is None or c.bonus or not c.move.attack
            or c.user is not u or c.target is not v or c.id not in u.skills
            or c.user_entry != u.entries or c.target_entry != v.entries):
        return False
    if eid == 2654:
        return observe_charges(u)
    # Glossary 607. Use the threshold observed on that cast. Its
    # critical result alone cannot tell us whether it had three sources.
    if getattr(c, '_rage_source', False) and hasattr(c, '_rage_triple'):
        turns, _, extra = args
        u.charges[_LAST] = turns + (extra if c._rage_triple else 0)
    else:
        u.charges.pop(_LAST, None)
    return False


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2654:
        turn, sources = c.__dict__.pop('_trial_2654', (None, 0))
        count = sources // args[0] * args[1]
        if turn != u.turn or not c.crit or count <= u.charges['免异常']:
            return False
        u.charges['免异常'] = count
        return True
    if eid != 2655 or not v.hp or not u.charges[_LAST]:
        return False
    v.give('封属', u.charges[_LAST], missed_window=v.acted)
    return True
