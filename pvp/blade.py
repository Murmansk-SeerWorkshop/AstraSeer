"""帝录天锋. Entry features accumulate up to the sixth visit."""
from .state import CONTROL

RANDOM = ('烧伤', '冻伤', '中毒', '麻痹', '害怕', '睡眠')


def enter(b, u):
    if u.entries > 6:
        return
    features = (('帝录限伤', max(1, u.maxhp//4)), ('帝录增伤', 1), ('免暴', 1),
                ('抑疗', 1), ('帝录回气', 1), ('帝录粉伤', .3))
    for key, value in features[:u.entries]:
        u.give(key, 2, value, removable=False)
    b.note(u, f'触发 {u.entries} 项帝录效果')


def start(b, u):
    if u.hp*2 > u.maxhp:
        if not b.change(b.enemy(u), -1, ('atk','spa','spe')):
            enter(b, u)
            b.cleanse(u)
    elif u.low:
        u.temp['先制'] += 1
        u.temp['低血帝录'] = 1


def pp_gap(u, v):
    return max(0, u.pp[next(reversed(u.pp))]-v.pp[next(reversed(v.pp))])


def power(b, c):
    u, v = c.user, c.target
    if u.temp['低血帝录']:
        c.power *= 2
    if c.id == 10637:
        c.power = min(130, c.power+20*(u.streak-1))
    if c.id == 38391:
        if not (b.purge(v) and b.inflict(u, v, '臣服')):
            c.multiplier *= 2


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 17585:
        u.give('承伤上限', 2, 250, later=v.acted)
        u.give('额外增伤', 2, 1, later=True)
    elif sid == 24168:
        u.give('反暴', 2, later=v.acted)
        u.give('吸血', 2, .5, later=True)
    elif sid == 24169:
        b.change(v, -2, ('spe','acc'))
        b.inflict(u, v, b.rng.choice(RANDOM), chance=.5)
        u.give('六芒', 3, later=v.acted)
    elif sid == 17587:
        b.reverse_up(v)
        b.reverse_down(u)
    elif sid == 24170:
        b.change(u, 1)
        u.give('用招回复', 4, u.maxhp//3)
        v.give('概率封属', 3, .5, later=v.acted)
    elif sid == 17588:
        b.damage(u, v, b.rng.randint(100,200), '固定')
        b.heal(u, b.rng.randint(100,200))
    elif sid == 32929:
        if not (b.purge(v) and b.inflict(u, v, '疲惫', chance=.5)):
            b.inflict(u, v, '流血')
        u.give('免暴伤', 2, later=v.acted)
        u.give('减疗', 2, later=v.acted)
    elif sid == 26555:
        u.give('弹控', 4, later=v.acted)
        u.give('古语', 3, later=v.acted)
        u.give('额外增伤', 2, 1, later=True)
    elif sid == 32930:
        if b.chance(.5):
            b.pp(u, 1)
    elif sid == 26556:
        b.change(u, 1 if v.up else 2)
        u.give('帝灵', 4)
        u.give('先制', 2, 2, later=True)
    elif sid == 32931:
        v.give('封属', 2, later=v.acted)
        b.change(v, -1)
        u.give('破势', 2)
    elif sid == 38391:
        u.give('千铭', 2)
        u.give('千铭粉伤', 2, .3)
    elif sid == 29351:
        u.give('弹控', 4, later=v.acted)
        for _ in range(pp_gap(u,v)):
            if not b.inflict(u, v, b.rng.choice(RANDOM)):
                b.purge(v)
        n = sum(stop-v.turn for stop in v.status.values())
        b.drain(u, v, n*(120 if b.priority(u.side, sid)>3 else 60), '固定')
    elif sid == 29352:
        b.change(u, 1 if u.up else 2)
        u.give('喰锋', 4)
        u.give('无视强化', 2, later=True)
        u.give('先制', 2, 2, later=True)
    elif sid == 38392:
        u.give('浸血', 1, later=True)
        u.give('血雨', 2)
        v.give('封属', 2, later=v.acted)
    elif sid == 38393:
        n = sum(-x for x in u.stages.values() if x < 0)
        b.drain(u, v, n*(120 if v.up else 60), '固定')
        if b.clear_stages(u, False):
            u.give('免弱化', 3, later=v.acted)
        taken = b.reverse_up(v)
        if taken:
            for k, value in taken.items():
                b.change(u, value, (k,))
        else:
            b.clear_stages(v)
    elif sid not in (17589,10637):
        return False
    return True


def used(b, c):
    u, v = c.user, c.target
    if c.damage > 300:
        u.temp['超过300'] = 1
        b.drain(u, v, v.maxhp//3, skill=False)
    elif c.move.attack and not c.damage and u.temp['低血帝录']:
        b.drain(u, v, v.hp, skill=False)
    if c.id == 38392 and c.invalid:
        b.purge(v)
        u.charges['免攻'] = 1
    if c.move.attack and not c.missed and not c.invalid and u.value('浸血'):
        n = u.hp//2
        u.hp -= n
        b.damage(u, v, n, '百分比')
    if u.value('血雨') and not b.change(v, -1, ('atk','spa','spe')):
        v.give('封攻', 2, later=True)
    for key, d in (('喰锋', 2), ('帝灵', 3)):
        if u.value(key):
            n = u.maxhp if d == 2 and u.low else u.maxhp//d
            b.heal(u, n)
            b.damage(u, v, n, '百分比')


def battle_end(b, u, v):
    if not u.temp['超过300']:
        b.change(u, 1, ('spa','spe'))


def end(b, u, v):
    for k in ('千铭','帝录回气'):
        if u.value(k):
            b.pp(v, -1)
            b.pp(u, 1)
    if u.value('破势'):
        b.change(v, -1, ('def','spd'))


def verdict(b, c, ko):
    if c.id == 38392 and not ko and not b.change(c.target, -1):
        c.target.give('禁换', 2, later=True)
