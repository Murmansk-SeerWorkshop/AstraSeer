"""万霆神律·雷伊. 辰律 belongs to a side, lit 雷辰 belong to its current user."""


def named(u):
    return all(m.name.startswith('雷') for m in u.skills.values())


def gain(b, u):
    side = b.party[u.side]
    if side.get('辰律', 0) < 4:
        side['辰律'] = side.get('辰律', 0)+1
        side['辰律待触发'] = True
        b.note(u, f"辰律 {side['辰律']}/4")


def observe(b, caster, chance):
    for u in b.teams[1-caster.side]:
        if (u.uid == 4946 and u.hp and u is not b.front(u.side) and named(u)
                and chance < u.hp/u.maxhp):
            gain(b, u)


def team_phase(b, side):
    if not b.party[side].pop('辰律待触发', False):
        return
    u = next(p for p in b.teams[side] if p.uid == 4946)
    v = b.enemy(u)
    if v.hp and (u is b.front(side) or b.bench_target(u, v)):
        b.purge(v)
        b.clear_stages(v)
        b.inflict(u, v, '麻痹', later=True)


def start(b, u):
    v = b.enemy(u)
    if v.up:
        u.temp['雷霆'] = 70*v.up
    else:
        u.temp['攻击先制'] += 1
        u.temp['减伤上限'] = 1
    if u.value('觉醒'):
        return
    if u.memory['觉醒截止'] and b.turn >= u.memory['觉醒截止']:
        u.memory['雷辰'] = u.memory['觉醒截止'] = 0
    for party in b.party:
        n = min(4-u.memory['雷辰'], party.get('辰律', 0))
        if n:
            party['辰律'] -= n
            u.memory['雷辰'] += n
            b.note(u, f"转化雷辰 {u.memory['雷辰']}/4")
    if v.uid == 4946 and not v.value('觉醒'):
        n = min(4-u.memory['雷辰'], v.memory['雷辰'])
        u.memory['雷辰'] += n
        v.memory['雷辰'] -= n


def battle_end(b, u, v):
    if u.hp*3 < u.maxhp and not u.memory['涅槃']:
        u.memory['涅槃'] = 1
        b.heal(u, u.maxhp, skill=False)
        b.purge(v)
        b.clear_shield(v)
        u.memory['雷辰'] = 4
        b.note(u, '体力低于三分之一，点亮四颗雷辰')
    if u.hp and u.memory['雷辰'] >= 4 and not u.value('觉醒') and not u.memory['觉醒截止']:
        b.cleanse(u)
        b.clear_stages(u, False)
        u.give('觉醒', 3, later=True, removable=False)
        u.memory['觉醒截止'] = b.turn+4
        b.note(u, '雷辰连成ㄣ，接下来三回合觉醒')


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in (30944, 38536):
        if b.purge(v):
            v.give('封属', 2, later=v.acted)
        if b.clear_stages(v):
            u.give('免攻击', 2, later=v.acted)
    elif sid == 25581:
        u.give('弹控', 5, later=v.acted)
        u.charges['粉减半'] = 1
        b.inflict(u, v, '麻痹', chance=.5+.08*u.up)
    elif sid == 30947:
        n = sum(sum(b.clear_stages(x, sign).values()) for x in (u, v) for sign in (True, False))
        b.damage(u, v, n*50, '固定')
        u.give('免弱化', 2, later=v.acted)
    elif sid == 25582:
        b.change(u, 2 if u.hp*2 > u.maxhp else 1)
        u.give('用招回复', 2, u.maxhp)
        u.give('锁回合', 2+int(not c.first))
    elif sid == 30948:
        v.give('概率封属', 3, .7, later=v.acted)
        b.damage(u, v, min(350, 50+100*u.streak), '固定')
    elif sid == 29455:
        for key in ('弹控', '锁强化', '鸣天'):
            u.give(key, 4, later=v.acted)
        u.give('粉伤上限', 4, 70, later=v.acted)
        u.charges['天锻'] = 1
    elif sid == 29456:
        b.change(u, 2 if u.hp*2 > u.maxhp else 1)
        u.give('雷怒', 3)
        u.give('锁回合', 2+int(not c.first))
        u.give('免弱化', 3, later=v.acted)
        u.give('先制', 2, 2, later=True)
    elif sid == 38537:
        if b.clear_stages(u, False):
            u.charges['免异常'] = 1
        if not c.damage:
            b.purge(v)
            b.inflict(u, v, '麻痹')
        v.give('封属', 3, later=v.acted)
    elif sid == 38538:
        if b.immune(v, '百分比'):
            b.inflict(u, v, '瘫痪')
        else:
            b.drain(u, v, v.maxhp//3)
        for party in b.party:
            party['隔绝'] = b.turn+2
    else:
        return False
    return True


def used(b, c):
    u, v = c.user, c.target
    if c.id == 38536 and c.invalid:
        b.purge(v)
        b.heal(u, u.maxhp)
    if c.move.attack:
        if u.marks.get('秒杀对象') == v.slot:
            del u.marks['秒杀对象']
            b.ko(u, v)
        b.damage(u, v, u.temp['雷霆'], '固定')
        if u.hp and v.hp and named(u) and not b.inflict(u, v, '麻痹', chance=u.hp/u.maxhp):
            n = v.hp*7//10
            if b.immune(v, '百分比'):
                v.hp -= n
                b.note(u, f'汲取 {n} 点体力')
                b.heal(u, n, skill=False)
            else:
                b.drain(u, v, n, skill=False)
    if u.value('雷怒'):
        if u.low:
            b.damage(u, v, u.maxhp, '百分比')
        b.heal(u, u.maxhp)


def verdict(b, c, ko):
    u, v = c.user, c.target
    if c.id == 38537:
        if ko:
            b.inflict(u, u, '雷解', later=True)
            gain(b, u)
        elif u.memory['雷辰']:
            u.memory['雷辰'] -= 1
            u.marks['秒杀对象'] = v.slot
            b.note(u, '指定秒杀对象 ' + v.name)
    elif c.id == 38538:
        if ko:
            b.party[v.side]['后继失先'] = True
        else:
            b.pp(u, 1)
            u.give('增伤', 1, 1, later=True)
