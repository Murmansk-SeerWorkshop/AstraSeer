"""Rule 11. SeerAPI terms 103, 184, 214, 507 and 508."""

MARKS = {
    875: (
        3575,
        1162,
        (1, 50, 40, 1),
        "高体先制增伤、每回合40%攻伤转化或阶段末按承伤附伤；鳞片触发后移除",
        "邪龙之噬附着位置、转化与鳞片同时发生待核",
    ),
    1612: (
        4394,
        1998,
        (100, 3, 3, 1),
        "满体免异常和增伤，战阶末按异常吸取并封属或附加百分比伤害",
        "混合附属状态是否计入待核",
    ),
    1660: (
        4445,
        2045,
        (100, 360, 100, 1),
        "回合初中毒或解异常恢复，战阶末寄生或消回合",
        "中毒已存在时的续期判定待核",
    ),
    1668: (
        4454,
        2052,
        (40, 100, 200, 400, 1),
        "登场流血和爵刻，使用攻击概率增伤或吸取，带爵命中后吸取并恢复全场场下体力",
        "增伤与未命中、非满血阵亡成员是否参与待核",
    ),
}


def enter(b, u, v):
    n = 1 + sum(p is not u and 0 < p.hp < p.maxhp for p in b.teams[u.side])
    b.inflict(u, u, '流血', n)
    u.memory['爵刻'] = min(6, u.memory['爵刻'] + n)


def priority_bonus(b, u, mid):
    return int(bool(u.memory['爵刻']))


def use(b, u, v, c):
    if c.move.attack:
        c.jazz_miss = not b.chance(0.4)
        if not c.jazz_miss:
            c.multiplier *= 2


def used(b, c):
    u, v = c.user, c.target
    if getattr(c, 'jazz_miss', False):
        b.drain(u, v, b.rng.randint(200, 400), skill=False)
    if u.memory['爵刻']:
        u.memory['爵刻'] -= 1
        b.drain(u, v, v.maxhp // 3, skill=False)
        for side in (0, 1):
            for p in b.teams[side]:
                if p.hp and p is not b.front(side):
                    b.heal(p, 100, skill=False)


def start(b, u, v):
    if u.soul == 875:
        if u.hp > v.hp:
            u.temp['攻击先制'] += 1
            u.temp['增伤'] += 0.5
        if b.chance(0.4):
            u.give('攻击转化', 1, removable=False)
        else:
            u.temp['邪龙补偿'] = 1
    elif u.soul == 1660 and not b.inflict(u, v, '中毒'):
        b.cleanse(u)
        b.heal(u, 360, skill=False)
    elif u.soul == 1612 and u.hp == u.maxhp:
        u.give('免异常', 1, removable=False)
        u.temp['增伤'] += 1


def absorb(b, u, kind, amount=None):
    if u is not b.front(u.side) or not u.hp:
        return False
    if kind == '弱化':
        label = '蓝色龙鳞'
    elif kind == '攻击' and amount and amount != u.maxhp:
        label = '金色龙鳞' if amount > u.maxhp else '玄色龙鳞'
    else:
        return False
    if not u.memory[label]:
        return False
    u.temp['已触发' + label] = u.entries
    return True


def finish(b, u, v):
    if u.soul == 1660:
        if '中毒' in v.status:
            b.inflict(u, v, '寄生')
        else:
            b.purge(v)
    elif u.soul == 1612:
        if u.status:
            b.drain(u, v, v.maxhp // 3, skill=False)
            v.give('封属', 1, later=True, removable=False)
        else:
            b.damage(u, v, u.maxhp // 3, '百分比')
    elif u.soul == 875:
        if u.temp['邪龙补偿']:
            b.damage(u, v, u.temp['实受攻击伤害'], '固定')
        for label in ('蓝色龙鳞', '金色龙鳞', '玄色龙鳞'):
            if u.temp.pop('已触发' + label, None) != u.entries or not u.memory.pop(label, None):
                continue
            if label == '蓝色龙鳞':
                b.clear_shield(v)
                b.clear_cover(v)
            elif label == '金色龙鳞':
                b.heal(u, u.maxhp // 5, skill=False)
            else:
                n = u.maxhp // 5
                u.charges['玄鳞上限'] += n
                b.adjust_hp_stat(u, n, '玄色龙鳞', raise_current=False)


def leave(b, u, v, reason):
    if n := u.charges.pop('玄鳞上限', 0):
        b.limit_hp(u, max(1, u.maxhp - n), src=u, reason='玄色龙鳞消失')


HOOKS = {
    875: dict(start=start, finish=finish, leave=leave),
    1612: dict(start=start, finish=finish),
    1660: dict(start=start, finish=finish),
    1668: dict(enter=enter, use=use, used=used, priority_bonus=priority_bonus),
}
