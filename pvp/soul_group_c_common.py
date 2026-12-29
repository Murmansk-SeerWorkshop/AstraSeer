"""Checks and accounting shared only by the group C trial callbacks."""


def members(b, side):
    """Ordinary defeats still count. Older rule-5 engines lack Battle.members."""
    if hasattr(b, 'members'):
        return b.members(side)
    return (p for p in b.teams[side] if not p.memory['消逝'])


def active(b, u, marks):
    row = marks.get(u.soul)
    return (row is not None and b.rules_version >= 5 and b.experimental and u.trial_only
            and u.hp > 0 and not u.memory['消逝'] and b.front(u.side) is u
            and (u.uid, u.soul_eid) == row[:2])


def current_cast(b, c):
    # A forced return to the original slot is a new stay. A knocked-out
    # target, however, remains valid for the original attack's verdict.
    return (not c.bonus and b.front(c.user.side) is c.user and b.enemy(c.user) is c.target
            and c.user.entries == c.user_entry and c.target.entries == c.target_entry)


def landed(c, *, allow_bypass=False):
    # A pre-impact reaction may end an otherwise valid move. It still
    # counts as a use and can secure a KO, but no hit took place.
    return (not getattr(c, 'interrupted', False)
            and ((allow_bypass and c.bypass) or not (c.invalid or c.missed)))


def recorder(marks):
    def record(b, u, label):
        b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
        if b.ledger is not None:
            _, eid, args, *_ = marks[u.soul]
            b.ledger.rule(b, u, '试验·魂印·' + label, True, soul=u.soul, eid=eid, args=list(args))
    return record


def attack_bonus(u, percent):
    # temp can survive a forced same-turn return. Replace only the ordinary
    # bonus from this soul, preserving other sources of attack damage.
    u.temp['增伤'] += (percent - u.temp['魂印攻伤百分数']) / 100
    u.temp['魂印攻伤百分数'] = percent
