"""Team-wide five-element marks and their entry, switch and defeat triggers."""

GOLD, WOOD, WATER, ROCK = MARKS = ('金之肃革', '木之伸曲', '水之掩藏', '火土之烈岩')


def active(b, side, key):
    return b.party[side].get(key, 0) >= b.turn


def mark(b, side, key):
    owner = side if key in (GOLD, ROCK) else 1-side
    if any(u.uid == 4930 for u in b.teams[owner]):
        if b.party[side].get(key, 0) != b.turn+4:
            b.party[side][key] = b.turn+4
            b.note(b.front(side), '阵营获得'+key)


def count(b):
    return sum(any(active(b, side, k) for side in (0, 1)) for k in MARKS)


def resistance(b, u, status):
    if active(b, u.side, ROCK):
        stats = {key: n for key, n in u.resist.items() if key not in ('固定', '百分比', '暴击')}
        if stats and stats.get(status, 0) > 0:
            top = max(stats.values())
            if u.resist[status] == top and list(stats.values()).count(top) == 1:
                return 100
    return u.resist[status]


def enter(b, u):
    v = b.enemy(u)
    for key in MARKS:
        mark(b, u.side if key in (GOLD, ROCK) else v.side, key)
    for op in (lambda: b.purge(v), lambda: b.clear_stages(v), lambda: b.cleanse(u))[:count(b)]:
        if not op():
            b.heal(u, 100, skill=False)
        elif not b.inflict(u, v, b.rng.choice(('麻痹', '感染', '冰封', '焚烬', '石化'))):
            v.give('技能无效', 1, later=v.acted, removable=False)


def start(b, u):
    if u.memory.pop('降魔回体', 0):
        u.charges['降魔附伤'] = b.heal(u, u.maxhp)


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 38483:
        if not b.inflict(u, v, '衰弱'):
            b.cleanse(u)
        if b.purge(v):
            b.heal(u, u.maxhp)
        if b.clear_stages(v):
            b.inflict(u, v, '臣服')
        if b.clear_stages(u, False):
            u.charges['免异常'] = 1
    elif sid == 29419:
        for key in ('弹控', '弹粉', '五门'):
            u.give(key, 4, later=v.acted)
        if not b.inflict(u, v, '臣服'):
            b.pp(u, 2)
        u.charges['继任臣服'] = 1
    elif sid == 29420:
        b.change(u, 2 if u.hp == u.maxhp else 1)
        u.give('吸取', 4, 3)
        u.give('五影', 4)
        u.charges['穿免攻'] = 2
        u.give('先制', 2, 2, later=True)
    elif sid == 38484:
        u.give('五圣', 3, later=v.acted)
        levels = sum(-x for x in u.stages.values() if x < 0)
        b.drain(u, v, levels*(120 if v.up else 60), '固定')
    elif sid == 38485:
        side = b.party[u.side]
        n = min(v.maxhp//2, side.get('场下受伤', 0)//100*100, v.hp)
        if n:
            v.hp -= n
            if not v.hp:
                b.blessing(v)
            for p in b.teams[u.side]:
                if p is not u:
                    b.heal(p, n)
        rounds = sum(max(0, party.get(k, 0)+1-b.turn) for party in b.party for k in MARKS)//5
        if rounds:
            side['五行免粉'] = b.turn+rounds-1
        b.party[v.side]['切换臣服'] = b.turn+3
    else:
        return False
    return True


def used(b, c):
    u, v = c.user, c.target
    if c.id == 29419 and c.invalid:
        turns = 2 + (u.hp*2 > u.maxhp)
        b.heal(u, u.maxhp*(2 if u.low else 1)//3)
        v.give('封属', turns, later=v.acted)
    if u.value('五影'):
        if u.hp == u.maxhp:
            for p in b.teams[u.side]:
                if p is not u:
                    b.heal(p, 100)
        if not u.up:
            b.damage(u, v, 300, '固定')
    if c.move.attack:
        b.damage(u, v, u.charges.pop('降魔附伤', 0), '百分比')


def verdict(b, c, ko):
    if ko:
        if c.user.spend('继任臣服'):
            b.party[c.target.side]['继任臣服'] = True
        if c.id == 38485:
            c.user.memory['降魔回体'] = 1
