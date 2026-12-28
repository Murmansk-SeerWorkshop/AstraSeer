"""Optional hypotheses for ambiguous catalogue rows. Never included in coverage."""

from .terms import references

# Exact skill → (owner, clause, raw args). Each hypothesis is independent.
CASES = {
    29371: (4000, 697, ()),
    36391: (4468, 1767, (3, 37)),
    37124: (4604, 1767, (0,)),
    37742: (4712, 883, (20, 100)),
    38275: (4872, 1963, (1,)),
    38625: (13311, 1962, ()),
}


def validate(b, ids):
    if ids is None:
        return ()
    if not (
        b.experimental
        and b.rules_version >= 11
        and isinstance(ids, (tuple, list))
        and all(type(i) is int and i in CASES for i in ids)
        and len(ids) == len(set(ids))
    ):
        raise ValueError('待核对照仅支持规则 11 试验对战和互不重复的待核技能编号。')
    for sid in ids:
        uid, eid, args = CASES[sid]
        rows = [a for e, a in references()['skills'][str(sid)] if e == eid]
        if rows != [list(args)]:
            raise ValueError(f'{uid} 技能 {sid} 待核参数发生变化。')
    return tuple(ids)


def selected(b, u, mid):
    if mid in b.review_terms and u.uid == CASES[mid][0] and mid in u.skills:
        return str(CASES[mid][1])
    return ''


def active(b, c):
    return (
        not c.bonus
        and not c.interrupted
        and selected(b, c.user, c.id)
        and c.user is b.front(c.user.side)
        and c.target is b.enemy(c.user)
        and c.user.entries == c.user_entry
        and c.target.entries == c.target_entry
    )


def _record(b, c, result):
    uid, eid, args = CASES[c.id]
    if b.ledger is not None:
        b.ledger.rule(
            b, c.user, '待核假设', bool(result), review=True, seerapi=[dict(effect_id=eid, args=list(args))]
        )


def prepare(b, c):
    if c.id in (36391, 37124) and active(b, c):
        c.review_defense = True
        _record(b, c, True)


def element(b, c):
    if c.id == 29371 and active(b, c):
        _record(b, c, True)
        return c


def hit(b, c):
    if (
        c.id == 37742
        and active(b, c)
        and not c.segment
        and (c.bypass or not (c.invalid or c.hit_muted or c.missed))
    ):
        _record(b, c, b.reduce_next_entry_hp(c.target, 20, 100))


def verdict(b, c, ko):
    if ko or c.id not in (38275, 38625) or not active(b, c):
        return
    if not c.bypass and (c.invalid or c.hit_muted or c.missed):
        return
    # One possible interpretation: purge all removable timers, even a seal
    # granted earlier by the same cast. It may disappear before becoming active.
    result = b.purge(c.target) if c.id == 38625 else b.clear_stages(c.target)
    _record(b, c, result)
