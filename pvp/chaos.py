"""混沌魔君索伦森."""
from .catalog import STAGES


def enter(b, u):
    v = b.enemy(u)
    if b.clear_stages(v):
        v.give('禁止强化', 2, later=v.acted)
        v.charges['封属'] = 1


def equalize(b, u):
    v = b.enemy(u)
    for key in STAGES:
        if v.stages[key] > u.stages[key]:
            v.stages[key] = u.stages[key]


def start(b, u):
    equalize(b, u)
    if not u.up:
        u.temp['魔君抵挡' if b.chance(.5) else '魔君减伤'] = 1


def power(b, c):
    if c.id in (30470, 30992) and b.chance((.2 if c.id == 30470 else .3)*(2 if c.user.up else 1)):
        c.multiplier *= 3
    if c.id in (30472,30994) and not c.target.up:
        c.multiplier *= 2


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 11775:
        u.give('必中', 1, later=True)
    elif sid == 22745:
        if c.first:
            u.give('堕世', 1)
    elif sid == 14859:
        b.heal(u, c.damage*3//10)
    elif sid == 22746:
        u.give('消亡', 5)
    elif sid == 15039:
        b.damage(u, v, (v.maxhp-v.hp)//5, '百分比')
    elif sid == 22747:
        b.purge(v)
    elif sid == 15043:
        b.damage(u, v, v.hp//8, '百分比')
    elif sid in (30470,30992):
        if b.purge(v):
            b.party[u.side]['免异常次数'] = 2
    elif sid in (25340,25604):
        u.give('弹控', 5, later=v.acted)
        if not b.inflict(u, v, '害怕'):
            b.drain(u, v, v.maxhp//3)
        if sid == 25340 or b.clear_shield(v):
            b.change(v, -2 if u.hp < v.hp else -1)
    elif sid in (30471,30993):
        n = b.rng.randint(200, 500 if sid == 30993 else 400)
        b.damage(u, v, n+(100 if u.up else 0), '固定')
    elif sid in (25341,25605):
        b.change(u, 1)
        b.heal(u, u.maxhp)
        if sid == 25605:
            b.damage(u, v, u.maxhp, '百分比')
        u.give('额外增伤', 2, 1.5, later=True)
        u.give('先制', 2, 2, later=True)
    elif sid == 30472:
        if b.reverse_down(u):
            u.give('先制', 2, 2, later=True)
    elif sid == 30994:
        if b.reverse_up(v):
            b.heal(u, u.maxhp)
            b.pp(u, 99)
    elif sid == 30995:
        if b.clear_stages(v):
            v.charges['封攻'] = 2
        b.damage(u, v, 120*sum(u.stages[k] == v.stages[k] for k in STAGES), '固定')
    else:
        return False
    return True


def battle_end(b, u, v):
    equalize(b, u)
    if u.up:
        amount = min(u.maxhp//3, u.maxhp-u.hp)
        b.heal(u, amount, skill=False)
        b.damage(u, v, amount, '百分比')


def end(b, u, v):
    if u.value('消亡'):
        b.damage(u, v, 100, '固定')


def verdict(b, c, ko):
    if not ko and c.id == 30995:
        c.user.give('先制', 2, 2, later=True)
