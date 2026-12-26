"""卫岳 (4510). Possession is distinct from remaining shield and cover points."""


def activate(b, u, kind):
    if u.charges[kind]:
        return
    u.charges[kind] = 1
    if kind == '拥君之盾':
        u.shield += 300
    else:
        u.cover += 300
    b.note(u, '开启' + kind)


def open_both(b, u):
    activate(b, u, '拥君之盾')
    activate(b, u, '绝缘之罩')


def start(b, u):
    if u.stay == 2 and not u.charges['已迎敌']:
        open_both(b, u)


def incoming(b, u, attack):
    if u.stay <= 1 and not u.charges['已迎敌']:
        u.charges['已迎敌'] = 1
        activate(b, u, '拥君之盾' if attack else '绝缘之罩')


def defeated(b, u):
    party = b.party[u.side]
    for key, mark in [('拥君之盾', '继承拥君'), ('绝缘之罩', '继承绝缘')]:
        if u.spend(key):
            party[mark] = b.turn+2
            b.note(u, '解放' + key)


def power(b, c):
    if c.id == 36613:
        if c.user.charges['拥君之盾']:
            c.multiplier *= 2
        if b.purge(c.target):
            b.inflict(c.user, c.target, '臣服')
        else:
            c.multiplier *= 2


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 15755:
        b.inflict(u, v, '疲惫', 3, .3)
    elif sid == 20919:
        if c.first:
            v.charges['技能无效'] = 1
    elif sid in (36611, 36612, 36613):
        return
    elif sid == 36614:
        if u.charges['绝缘之罩']:
            b.damage(u, v, u.maxhp//3, '百分比')
        if b.clear_stages(v):
            b.inflict(u, v, '麻痹')
        else:
            b.damage(u, v, u.maxhp//3, '百分比')
    elif sid == 28316:
        u.charges['反弹异常'] = 1
        open_both(b, u)
        if b.purge(v):
            b.heal(u, u.maxhp)
        if b.clear_stages(v):
            b.pp(u, 99)
    elif sid == 28317:
        b.change(u, 1 if u.up else 2)
        u.give('流水', 4)
        u.give('闪避攻击', 4, 1, later=v.acted)
        u.give('命中反制', 4, later=v.acted)
        u.give('先制', 2, 2, later=True)
    elif sid == 28318:
        if b.purge(v):
            b.party[u.side]['后继满血'] = True
        if b.clear_stages(v):
            b.party[u.side]['后继满气'] = True
        u.sacrifice()
        b.note(u, '耗尽自身体力')
    else:
        return False


def used(b, c):
    u, v = c.user, c.target
    if u.value('流水'):
        low = u.low
        n = b.damage(u, v, v.maxhp//3, '百分比')
        b.heal(u, n * (2 if low else 1))


def verdict(b, c, ko):
    if c.id in (36611, 36612):
        if ko:
            key = '下一攻击无效' if c.id == 36611 else '下一属性无效'
            b.party[c.target.side][key] = True
        elif c.id == 36611:
            b.purge(c.target)
        else:
            b.clear_stages(c.target)
