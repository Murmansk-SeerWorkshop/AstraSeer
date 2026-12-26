"""芳馨·茉蕊儿. The opponent's locked command, including an interrupted one, sets the branch."""
from .catalog import STAGES


def selected(b, u, sid, other):
    v = b.enemy(u)
    if not isinstance(other, int):
        if u.soul == 1825:
            u.memory['灵茉之芯'] = min(3, u.memory['灵茉之芯']+1)
    elif v.skills[other].attack:
        b.pp(v, -99, [b.rng.choice(list(v.pp))])
        u.temp['芳馨上限'] = u.maxhp//(3 if u.soul == 1825 else 2)
    else:
        u.temp['芳馨免疫'] = 1


def defeated(b, u):
    party = b.party[u.side]
    party['后继护盾'] = party.get('后继护盾', 0)+500
    party['后继护罩'] = party.get('后继护罩', 0)+500
    if u.soul == 909:
        party['免异常次数'] = 1
    else:
        party['芳馨之祝'] = u.memory['灵茉之芯']+1


def renew(b, u):
    n = b.party[u.side].pop('芳馨之祝', 0)
    if n:
        u.memory['芳馨截止'] = u.turn+n
        u.maxhp += 500
        u.hp += 500
        b.note(u, f'芳馨之祝，体力上限增加 500，持续 {n} 回合')


def before(b, u, v, n=1, count=3):
    for key in b.rng.sample(STAGES, count):
        if b.change(v, -n, (key,)):
            b.change(u, n, (key,))


def power(b, c):
    if ((c.id == 32043 and c.user.up)
            or (c.id == 37194 and (c.user.up or c.target.down or b.chance(.5)))):
        c.multiplier *= 2


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 30510:
        b.clear_stages(v)
        b.drain(u, v, 100, '固定')
    elif sid == 13131:
        if not c.first and b.chance(.5):
            b.change(v, -1, ('spe',))
    elif sid == 25361:
        u.give('免弱化', 3, later=v.acted)
        u.give('免异常', 3, later=v.acted)
        b.pp(v, -99, [b.rng.choice(list(v.pp))])
    elif sid == 30512:
        b.pp(u, 2)
    elif sid == 25362:
        b.change(u, 2, ('spa','spe'))
        u.give('抵减', 3, 200, later=v.acted)
    elif sid == 30514:
        b.change(u, 1, ('def','spd'))
        u.give('用招回复', 3, 200)
    elif sid == 30515:
        u.temp['茶靡'] = 1
    elif sid in (25363, 26130, 28646):
        u.give('弹控', 5 if sid == 25363 else 4, later=v.acted)
        u.give('青萝', 3)
        if sid == 25363:
            v.give('耗竭', 3, 3, later=v.acted)
        elif sid == 26130:
            u.give('免弱化', 4, later=v.acted)
            u.give('生命长河', 3, later=v.acted)
        else:
            u.give('反馈', 4)
            u.give('繁荫回气', 3)
            u.give('繁荫', 3, later=v.acted)
    elif sid in (30516, 37194):
        if c.first:
            if sid == 37194:
                b.drain(u, v, v.maxhp//4)
            u.give('免攻击', 1)
        else:
            b.damage(u, v, u.maxhp//3, '百分比')
            b.heal(u, u.maxhp//3)
    elif sid in (25364,26131):
        b.change(u, 2 if u.hp*2 > u.maxhp else 1)
        u.give('用招回复', 4, u.maxhp//3)
        u.give('繁花', 4)
        if sid == 25364:
            u.give('免小伤', 3, 300, later=v.acted)
        else:
            u.give('芳馨', 4)
            u.give('失强吸取', 3, later=v.acted)
    elif sid == 30517:
        if b.clear_stages(v):
            u.give('必暴', 2, later=True)
        b.drain(u, v, min(300,100*u.uses[sid]), '固定')
    elif sid == 32042:
        before(b, u, v, 2, 2)
        u.cover += 400
    elif sid == 32044:
        if b.steal(u, v, 2):
            v.give('降先制', 2, 3, later=True)
        n = u.maxhp//(2 if u.low else 4)
        b.heal(u, n)
        b.damage(u, v, n, '百分比')
    elif sid == 37193:
        u.cover += 300
        u.charges['琼林'] = 1
        if not v.up:
            b.change(v, -1)
        elif b.steal(u, v):
            v.give('降先制', 2, 3, later=True)
        b.drain(u, v, v.maxhp//(2 if u.low else 4))
    elif sid in (32045,37195):
        success = b.purge(v) and b.inflict(u, v, '感染')
        if sid == 37195:
            if success:
                for k in ('中毒','睡眠','寄生')[:u.memory['灵茉之芯']]:
                    b.inflict(u, v, k)
            else:
                b.drain(u, v, v.maxhp//3)
            if not v.status:
                b.damage(u, v, 200, '真实')
    elif sid != 32043:
        return False
    return True


def used(b, c):
    u, v = c.user, c.target
    if u.value('芳馨'):
        b.damage(u, v, u.maxhp//3, '百分比')
    if u.value('繁花'):
        b.drain(u, v, v.maxhp//3)


def end(b, u, v):
    if u.temp['茶靡']:
        cost = u.hp-1
        u.hp = 1
        b.damage(u, v, cost//2, '百分比')
    if u.value('繁荫回气'):
        b.pp(u, 1)


def verdict(b, c, ko):
    if ko and c.id == 30515:
        b.party[c.target.side]['下一攻击无效'] = True
