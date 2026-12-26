"""艾夏拉."""


def start(b, u):
    v = b.enemy(u)
    if not v.up:
        u.temp['先制'] += 1
    elif b.clear_stages(v):
        b.inflict(u, v, '睡眠')


def fallen_at_end(b, u, v):
    timed = b.purge(v)
    if b.clear_stages(v) or timed:
        b.inflict(u, v, '睡眠', later=True)


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 32336:
        success = False
        for key, n in b.clear_stages(u, False).items():
            if b.change(v, -n, (key,)):
                success = True
        if success:
            b.change(u, 1)
    elif sid == 32338:
        b.heal(u, b.rng.randint(150, 300))
        if b.chance(.3):
            b.pp(v, -99, b.rng.sample(list(v.pp), 3))
    elif sid == 26274:
        u.give('弹控', 4, later=v.acted)
        u.give('虚妄幻境', 3, later=v.acted)
    elif sid == 32339:
        if u.hp and v.hp:
            u.hp, v.hp = max(1, v.hp*u.maxhp//v.maxhp), max(1, u.hp*v.maxhp//u.maxhp)
            b.note(u, '与对手交换体力比例')
    elif sid == 26275:
        b.change(u, 2 if c.first else 1)
        u.give('吸取', 4, 3)
        u.give('先制', 2, 2, later=True)
        u.give('必暴', 2, later=True)
    elif sid == 32340:
        b.purge(v)
        b.inflict(u, v, '睡眠', chance=.8+.05*((u.maxhp-u.hp)*5//u.maxhp))
    elif sid == 32341:
        if b.purge(v):
            b.party[u.side]['免异常次数'] = 1
        v.give('禁疗', 2, later=v.acted)
        b.damage(u, v, (u.stat('spa')+u.stat('spe'))*min(4, 1+u.uses[sid])//10, '百分比')
    else:
        return False
    return True
