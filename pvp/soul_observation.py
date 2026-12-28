"""2520. The once-only rebirth and the current entry's records are separate."""

from .trial_extra_a_common import inflict

MARKS = {
    mark: (
        4915,
        2520,
        args,
        '开局进入事象观测，首次致死消强、消回合并重生。记录异常与技能类型，按版本结算附伤、强化、先制和回复',
        '观测补录换下后保留、同回合多招的记录覆盖、重生和封魂交互待核',
    )
    for mark, args in ((2108, (60, 1, 3, 1, 1)), (2100, (40, 1, 4, 0, 1)))
}


def initialize(b, u, v):
    u.memory['事象观测'] = 1


def _category(move):
    return 0 if not move.attack else 2 if move.special else 1


def entered_status(b, u, v, target, status):
    if target is u and not u.temp['观测异常']:
        u.temp['观测异常'] = status
    elif target is v and u.memory['事象观测'] and not u.temp['观测异常']:
        u.marks.setdefault('观测补录异常', status)


def opponent_use(b, u, v, c):
    u.temp['观测招式'] = _category(c.move)


def used(b, c):
    u, v = c.user, c.target
    if not u.hp or not v.hp or v is not b.enemy(u) or c.target_entry != v.entries:
        return
    kind = _category(c.move)
    status, recorded = u.temp.get('观测异常'), u.temp.get('观测招式')
    if u.memory['事象观测']:
        # 529 only fills an empty slot. An attribute move has category 0.
        if recorded is None:
            recorded = u.marks.setdefault('观测补录招式', kind)
        status = status or u.marks.get('观测补录异常')
    if (
        not c.invalid
        and not c.missed
        and not c.interrupted
        and status
        and recorded == kind
        and not inflict(b, u, v, status)
    ):
        b.inflict(u, u, '凝滞')


def use(b, u, v, c):
    if pct := u.value('事象附伤'):
        b.damage(u, v, u.stat('spa') * pct // 100, '百分比')


def priority_bonus(b, u, mid):
    return u.value('事象先制')


def finish(b, u, v):
    pct, num, denom, bonus, stage = MARKS[u.soul][2]
    if v.hp and v.status:
        b.change(u, stage, ('spa', 'spe'))
        u.give('事象附伤', 1, pct, later=True, removable=False)
    else:
        b.heal(u, u.maxhp * num // denom, skill=False)
        if bonus:
            u.give('事象先制', 1, bonus, later=True, removable=False)


def turn_end(b, u, v):
    if u.temp['观测异常'] and '观测招式' in u.temp:
        b.cleanse(u)


def leave(b, u, v, reason):
    for key in ('观测补录异常', '观测补录招式'):
        u.marks.pop(key, None)
    for key in ('观测异常', '观测招式'):
        u.temp.pop(key, None)


def survive_damage(b, u, v, kind, loss, cast):
    if (
        u.hp
        or loss <= 0
        or kind not in ('攻击', '固定', '百分比', '真实', '属性')
        or u.temp['主动退场']
        or u.temp['不触发遗愿']
        or u.reserve
        or u.memory['消逝']
        or not u.memory.pop('事象观测', 0)
    ):
        return
    leave(b, u, v, None)
    b.set_hp(u, u.maxhp, '复活', reason='事象观测')
    if v.hp:
        b.clear_stages(v)
        b.purge(v)


HOOKS = {
    sid: dict(
        initialize=initialize,
        enter_status=entered_status,
        opponent_use=opponent_use,
        use=use,
        used=used,
        priority_bonus=priority_bonus,
        finish=finish,
        turn_end=turn_end,
        leave=leave,
        survive_damage=survive_damage,
    )
    for sid in MARKS
}
