"""天奔流·东辉. Count non-full slots separately from total missing PP."""
from .state import CONTROL, WEAK


def unboosted(u, mid):
    return u.uid == 4422 and mid != 36147 and not u.up


def enter(b, u):
    u.temp['天奔首回合'] = not b.enemy(u).up


def start(b, u):
    if u.stay == 1:
        u.temp['天奔首回合'] = not b.enemy(u).up


def opponent_used(b, u, c):
    if c.move.attack and u.temp['天奔首回合']:
        u.temp['天奔护盾'] = 1
        if b.purge(c.user):
            b.inflict(u,c.user,'疲惫',later=True)


def missing(u):
    return sum(n < u.skills[k].pp for k,n in u.pp.items())


def prepare(b, u, c):
    if c.id == 36147:
        c.hits = 7*(1+missing(u))


def power(b, c):
    u = c.user
    if c.id == 36137 and 4*u.hp < u.maxhp:
        c.power *= 4
    if c.id in (36142,36143,36144,36145):
        c.ignore_shield = True
        if not u.up:
            c.multiplier *= 2
    if u.value('狂浪增伤'):
        c.multiplier *= 2


def hit(b, c):
    u,v,sid = c.user,c.target,c.id
    if sid == 36133:
        b.damage(u,v,v.stat('def'),'固定')
    elif sid == 36134:
        b.inflict(u,v,b.rng.choice((*CONTROL,*sorted(WEAK))))
    elif sid == 36136 and not v.status:
        b.drain(u,v,v.maxhp//3)
    elif sid == 36138:
        v.give('禁止强化',5,later=v.acted)
    elif sid == 36139 and b.chance(.06):
        b.ko(u,v)
    elif sid == 36140:
        v.give('七式',7,later=True)
    elif sid == 36141:
        if b.purge(v):
            b.inflict(u,v,'沉默')
        if not u.up:
            b.drain(u,v,400 if c.first else 200,'固定')
    elif sid == 28090:
        u.give('弹控',4,later=v.acted)
        u.give('大雨',4,later=v.acted)
        if not b.change(v,-1):
            b.inflict(u,v,'沉默')
        if not b.inflict(u,v,'冰封'):
            b.pp(u,-2)
    elif sid == 28091:
        mine, other = b.clear_stages(u), b.clear_stages(v)
        if mine or other:
            u.charges['免异常'] = 1
            b.pp(v,-99,b.rng.sample(list(v.pp),2))
        u.give('狂浪',4)
        u.give('狂浪增伤',2,later=True)
        u.give('先制',2,2,later=True)
    elif sid == 36146:
        if c.first:
            v.give('封属',2,later=v.acted)
        if u.down or v.down:
            b.damage(u,v,400,'固定')
            b.clear_stages(u,False)
        b.damage(u,v,u.maxhp*min(4,1+u.uses[sid])//10,'百分比')
    elif sid == 36147:
        if not u.up:
            b.change(u,1)
        loss = sum(u.skills[k].pp-n for k,n in u.pp.items())
        immune = b.immune(v,'固定')
        b.damage(u,v,40*loss,'固定')
        if immune:
            b.damage(u,v,40*loss,'真实')


def used(b, c):
    u,v = c.user,c.target
    if c.id == 36141 and c.invalid:
        b.purge(v)
        b.inflict(u,v,'沉默',3)
    if u.value('狂浪'):
        b.heal(u,u.maxhp)
        if not u.up:
            b.damage(u,v,v.maxhp//3,'百分比')


def battle_end(b, u, v):
    if u.temp['天奔护盾']:
        u.shield += u.maxhp//3
        b.note(u,f'东辉护盾 +{u.maxhp//3}')
    n = missing(u)
    if n:
        u.give('奔流减粉',2,n,removable=False)
    if n == len(u.skills):
        b.pp(u,1)
        b.clear_stages(v)
        b.heal(u,u.maxhp//3,skill=False)
        b.cleanse(u,WEAK)
        u.give('免弱化异常',2,removable=False)
        b.note(u,'天奔释罪')


def verdict(b, c, ko):
    if c.id == 36135 and not ko:
        c.user.give('先制',1,2,later=True)
    if c.id == 36147 and ko:
        b.pp(c.user,99)
        b.heal(c.user,c.user.maxhp)
