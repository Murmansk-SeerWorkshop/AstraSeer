"""瀚宇星皇. Resolve 星皇之怒 as an extra action, never a new command."""
from .state import Cast

CORE = {30376, 25294, 25295, 30380, 30381}


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 30376:
        if b.purge(v):
            b.pp(v, -99, b.rng.sample(list(v.pp), 2))
        if b.clear_stages(v):
            u.give('星怒加成', 2, .2, later=True)
    elif sid == 25294:
        u.give('瀚空之门', 3, later=v.acted)
        b.party[u.side]['免异常次数'] = 2
    elif sid == 30379:
        b.damage(u, v, b.rng.randint(1, 500), '固定')
    elif sid == 25295:
        b.change(u, 2 if u.low else 1)
        u.give('吸取', 4, 3)
        u.charges['怒概率'] = 2
    elif sid == 30380:
        if c.damage < 280:
            b.inflict(u, v, '疲惫')
    elif sid == 30381:
        if c.crit:
            u.charges['怒威力'] = 2
    else:
        return False
    return True


def verdict(b, c, ko):
    if c.id == 30380 and not ko:
        c.target.give('封攻', 1, later=True)


def rage(b, c):
    u, v, sid = c.user, c.target, c.id
    if not v.hp or not u.hp or (not c.invalid and (c.missed or sid not in CORE)):
        return
    if not b.chance(c.rage_chance):
        return
    u.memory['星皇之怒'] += 1
    b.note(u, '星皇之怒，额外行动')
    if c.move.attack:
        extra = Cast(u, v, c.move, c.first, power=c.move.power if c.rage_power else c.move.power//2,
                     bonus=True)
        b.strike(extra)
    if sid == 30376 and not v.up:
        b.damage(u, v, v.maxhp//3, '百分比', cast=Cast(u, v, c.move, c.first, bonus=True))
    elif sid == 25294:
        u.give('锁回合', 2, later=v.acted)
        u.give('先制', 2, 2, later=True)
    elif sid == 25295:
        u.give('增伤', 2, 1, later=True)
        u.charges['减半'] = 2
    elif sid == 30380 and v.hp:
        if not b.inflict(u, v, '失明', chance=.5):
            v.give('封属', 2, later=v.acted)
    elif sid == 30381:
        u.charges['攻击先制'] = 2
