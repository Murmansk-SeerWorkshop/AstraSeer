"""Burn perception for 2062 and explicit burn conditions on other kits."""

from .soul_terms import _verified

MARKS = {
    2062: (
        4875,
        2481,
        (1, 0),
        '对手攻击时烧伤或消回合，预约一次异常转化。战阶末看实际恢复或补神惧劫炎，'
        '按对应技能的已损失次数补差，先手额外扣时并延长真实烧伤。免弱按虚拟烧伤判定',
        '虚拟烧伤与其他精灵联动、先手和叠层顺序、比例减疗取整待核',
    ),
}


def _source(b, u):
    if not u.hp or u.soul != 2062:
        return False
    if b.rules_version >= 14:
        owner, eid, args, *_ = MARKS[2062]
        if not u.trial_only or (u.uid, u.soul_eid) != (owner, eid):
            return False
        _verified(2062, eid, args)
    return True


def burning(b, v):
    return '烧伤' in v.status or (
        b.experimental
        and b.rules_version >= 11
        and v is b.front(v.side)
        and any(_source(b, m) for m in b.members(1 - v.side))
        and b.immune(v, '弱化')
    )


def matches_status(b, u, name):
    """Only named conditions. Never synthesize a status, duration or cleanse target."""
    if name == '烧伤' and b.rules_version >= 14:
        return burning(b, u)
    return name in u.status


def opponent_use(b, u, v, c):
    if not c.move.attack:
        return
    if not b.inflict(u, v, '烧伤'):
        b.purge(v)
    if not burning(b, u):
        u.charges['劫炎转化'] = 1


def finish(b, u, v):
    if burning(b, v):
        u.temp['劫炎续期'] = 1 if u.charges['神惧劫炎'] else 3
    else:
        gain = b.heal(u, u.maxhp // 3, skill=False)
        if not gain or not b.damage(u, v, gain, '百分比', reason='永烬劫炎'):
            u.shield += u.maxhp // 3


def use(b, u, v, c):
    if c.first:
        u.temp['炎兽先手'] = u.entries


def priority_bonus(b, u, mid):
    return 2 if u.charges['神惧劫炎'] else 0


def damage_bonus(b, u, v, c):
    return 1 if u.charges['神惧劫炎'] else 0


def turn_end(b, u, v):
    # Extend a real last tick before the periodic status is taken off the board.
    if u.charges['神惧劫炎'] and u.temp['炎兽先手'] == u.entries and '烧伤' in v.status:
        v.status['烧伤'] += 1


def after_turn(b, u, v):
    time = u.charges['神惧劫炎']
    if time:
        for own, other in zip(u.pp, v.pp):
            diff = (u.skills[own].pp - u.pp[own]) - (v.skills[other].pp - v.pp[other])
            if diff > 0 and v.hp:
                b.pp(v, -min(diff, v.pp[other]), [other])
        time = max(0, time - 1 - int(u.temp['炎兽先手'] == u.entries))
    u.charges['神惧劫炎'] = min(8, time + u.temp.pop('劫炎续期', 0))


def cleanse(b, u, v):
    # 2419. Count durations before the clear. Virtual burn has no duration.
    count = len(v.status)
    burning_turns = v.remaining(v.status.get('烧伤', 0))
    other = count - int('烧伤' in v.status)
    b.cleanse(u)
    if not b.cleanse(v):
        return
    if other:
        v.give('受疗降低', 2, 100 * other // count)
    if burning_turns:
        u.charges['神惧劫炎'] = min(8, u.charges['神惧劫炎'] + burning_turns)


HOOKS = {
    2062: dict(
        opponent_use=opponent_use,
        finish=finish,
        use=use,
        priority_bonus=priority_bonus,
        damage_bonus=damage_bonus,
        turn_end=turn_end,
        after_turn=after_turn,
    )
}
