"""Loki on both mark rows. Only the opposing attack-end clock reaches the bench."""

MARKS = {
    1586: (
        4361,
        1944,
        (100, 2, 1, 2, 2, 2, 3, 1),
        '场下攻击结束叠堕恶，诡计神罚分支。登场双盾、流血转化和消失判定，双盾均失去时换下重置',
        '外来源护盾混合、两段检查是否叠加、重置层数上限待核',
    ),
    2055: (
        4361,
        2476,
        (1, 0),
        '场下攻击结束叠堕恶，神诗叙诡累计弧光并吸取次数。登场双盾和流血转化，战阶末检查后预约全队免攻',
        '多个护盾共存时的消失归属、吸取余数、虚饰弧光对间接伤害和多段的结算待核',
    ),
}


def attack_end(b, u, v, c):
    if (
        u is b.front(u.side)
        or not u.hp
        or u.memory['消逝']
        or not v.hp
        or c.user is not v
        or v.entries != c.user_entry
        or c.bonus
        or not c.move.attack
    ):
        return
    u.memory['堕恶神祇'] = min(3, u.memory['堕恶神祇'] + 1)
    amount = u.stat('spa') // 5
    if u.soul == 1586:
        if v.hp * 5 < v.maxhp:
            b.pp(v, -99, [c.pp_slot])
        else:
            b.damage(u, v, amount, '真实', reason='诡计神罚')
        return
    if amount >= v.hp:
        b.damage(u, v, amount, '真实', reason='神诗叙诡')
    else:
        v.memory['虚饰弧光'] += amount
        b.note(v, f'虚饰弧光 +{amount}')
    ally = b.front(u.side)
    empty = [m for m, n in ally.pp.items() if not n]
    if empty and ally.hp and v.hp:
        taken = -b.pp(v, -99, [c.pp_slot])
        if taken > 0:
            b.pp(ally, taken // len(empty), empty)


def arc(b, dst):
    if 0 < dst.hp < dst.memory['虚饰弧光']:
        dst.memory.pop('虚饰弧光')
        b.set_hp(dst, 0, '消耗', reason='虚饰弧光')


def enter(b, u, v):
    n = u.memory['堕恶神祇']
    if n:
        u.shield += 100 * n
        u.cover += 100 * n
        u.charges['神祇双盾'] = 1
    if n >= 3 and not u.memory['失去诡计']:
        u.give('堕恶庇护', 2, removable=False)


def broken(b, u, v, kind):
    if u.charges['神祇双盾']:
        u.charges['神祇失' + kind] = 1


def _check(b, u, v):
    if not u.value('堕恶庇护') or not (
        u.charges['神祇失盾'] or u.charges['神祇失罩'] or not u.shield or not u.cover
    ):
        return
    if u.soul == 1586:
        u.charges['已惩戒'] = 1
        v.charges['封攻'] = 1
    else:
        b.party[u.side]['堕恶免攻'] = (b.turn + 1, u.slot)


def immunity(b, u, v):
    pending = b.party[u.side].get('堕恶免攻')
    if not pending or pending[0] != b.turn:
        return False
    v.memory.pop('虚饰弧光', None)
    owner = b.teams[u.side][pending[1]]
    if owner is not u:
        owner.memory['堕恶神祇'] = min(3, owner.memory['堕恶重置'])
    return True


def start(b, u, v):
    if u.charges['神祇双盾'] and u.shield and u.cover and not (u.charges['神祇失盾'] or u.charges['神祇失罩']):
        u.temp['神祇流血'] = u.entries
    if u.soul == 1586:
        _check(b, u, v)


def leave(b, u, v, reason):
    if u.soul == 1586:
        if u.charges['已惩戒']:
            u.memory['失去诡计'] = 1
        if not (u.shield or u.cover):
            u.memory['堕恶神祇'] = min(3, u.memory['堕恶重置'])


HOOKS = {
    sid: dict(
        bench_attack_end=attack_end, enter=enter, start=start, finish=_check, leave=leave, shield_broken=broken
    )
    for sid in MARKS
}
