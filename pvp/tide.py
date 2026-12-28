"""天奔流·东辉. Count non-full slots separately from total missing PP."""
from .oracle import draw as draw_statuses
from . import primitives as fx
from .catalog import STAGES
from .skill_terms import SPECIAL, special_args
from .state import CONTROL, WEAK
from .terms import soul_args, status_name


def _rain():
    bounce, = special_args(28090, 191)
    drop, fallback = special_args(28090, 1122)
    chance, freeze, loss = special_args(28090, 1862)
    turns, _, _ = special_args(28090, 1400)
    return (fx.give('弹控', bounce, start=fx.ON_ACTION), fx.give('大雨', turns, start=fx.ON_ACTION),
            fx.change(-drop).otherwise(fx.inflict(status_name(fallback))),
            fx.inflict(status_name(freeze), chance/100).otherwise(fx.pp(-loss)))


def _wave():
    immune, count = special_args(28091, 1419)
    turns, _, _ = special_args(28091, 1855)
    double, = special_args(28091, 776)
    duration, priority = special_args(28091, 843)
    return (fx.clear_both().then(fx.charges('免异常', immune), fx.drain_pp(count)),
            fx.give('狂浪', turns), fx.give('狂浪增伤', double, start=fx.NEXT),
            fx.give('先制', duration, priority, start=fx.NEXT))


def rain_purged(b, u):
    _, chance, code = special_args(28090, 1400)
    b.inflict(u, b.enemy(u), status_name(code), chance=chance/100)


HITS = {
    36138: (fx.give('禁止强化', *special_args(36138, 765), start=fx.ON_ACTION, foe=True),),
    36140: (fx.give('七式', *special_args(36140, 62), start=fx.NEXT, foe=True),),
    28090: _rain(), 28091: _wave(),
}

# EID 2025. The last parameter has no unambiguous mapping in the description.
SHIELD, TIRED, REDUCTION, REFILL, HEAL, _TAIL = soul_args(1639, 2025, 6)
if _TAIL != 1 or min(SHIELD, HEAL, REFILL) <= 0 or not (0 <= TIRED <= 100 and 0 <= REDUCTION <= 100):
    raise ValueError('东辉魂印 1639 参数改变，需重新核对')
FIRST_DEFENSE = (fx.purge().then(fx.inflict('疲惫', TIRED/100, later=True)),)
REDEMPTION = (fx.pp(REFILL), fx.clear(), fx.heal(HEAL, skill=False))


def unboosted(u, mid):
    return u.uid == 4422 and 1860 in SPECIAL.get(mid, ()) and not u.up


def enter(b, u):
    u.temp['天奔首回合'] = not b.enemy(u).up


def start(b, u):
    if u.stay == 1:
        u.temp['天奔首回合'] = not b.enemy(u).up


def opponent_used(b, u, c):
    if c.move.attack and u.temp['天奔首回合']:
        u.temp['天奔护盾'] = 1
        fx.run(b, u, c.user, '魂印·对手使用攻击技能后', FIRST_DEFENSE)


def missing(u):
    return sum(n < u.skills[k].pp for k,n in u.pp.items())


def prepare(b, u, c):
    if c.id == 36147 and c.allows(1863):
        base, increment = special_args(c.id, 1863)
        c.hits = base + increment*missing(u)


def power(b, c):
    u = c.user
    if c.id == 36137 and c.allows(645):
        divisor, multiplier = special_args(c.id, 645)
        if divisor*u.hp < u.maxhp:
            c.power *= multiplier
    if c.id in (36142,36143,36144,36145):
        c.ignore_shield = c.allows(1568)
        if not u.up and 1178 in SPECIAL[c.id] and c.allows(1178):
            c.multiplier *= 2
    if u.value('狂浪增伤'):
        c.multiplier *= 2


def hit(b, c):
    if fx.hit(b, c, HITS):
        return
    u,v,sid = c.user,c.target,c.id
    if sid == 36133:
        b.damage(u,v,v.stat('def'),'固定')
    elif sid == 36134:
        for status in draw_statuses(b, u, (*CONTROL, *sorted(WEAK))):
            b.inflict(u, v, status)
    elif sid == 36136 and not v.status:
        b.drain(u, v, v.maxhp//special_args(sid, 1257)[0])
    elif sid == 36139 and b.chance(special_args(sid, 36)[0]/100):
        b.ko(u, v, instant=True)
    elif sid == 36141:
        if b.purge(v):
            b.inflict(u, v, status_name(*special_args(sid, 889)))
        if not u.up:
            base, bonus = special_args(sid, 1613)
            b.drain(u, v, base + (bonus if c.first else 0), '固定')
    elif sid == 36146:
        if c.first:
            v.give('封属', *special_args(sid, 1284), missed_window=v.acted)
        if u.down or v.down:
            b.damage(u, v, special_args(sid, 684)[0], '固定')
            b.clear_stages(u,False)
        base, step, cap = special_args(sid, 1206)
        b.damage(u, v, u.maxhp*min(cap, base+step*max(0, u.uses[sid]-1))//100, '百分比')
    elif sid == 36147:
        if not u.up:
            boosts = special_args(sid, 763)
            for value in dict.fromkeys(boosts):
                b.change(u, value, tuple(k for k, n in zip(STAGES, boosts) if n == value))
        loss = sum(u.skills[k].pp-n for k,n in u.pp.items())
        amount = special_args(sid, 1737)[0]*loss
        immune = b.immune(v,'固定')
        b.damage(u, v, amount, '固定')
        if immune:
            b.damage(u, v, amount, '真实')


def used(b, c):
    u,v = c.user,c.target
    if c.id == 36141 and c.invalid:
        b.purge(v)
        b.inflict(u,v,'沉默',3)
    if u.value('狂浪'):
        _, heal, damage = special_args(28091, 1855)
        b.heal(u, u.maxhp//heal)
        if not u.up:
            b.damage(u, v, v.maxhp//damage, '百分比')


def battle_end(b, u, v):
    if u.temp['天奔护盾']:
        u.shield += u.maxhp//SHIELD
        b.note(u,f'东辉护盾 +{u.maxhp//SHIELD}')
    n = missing(u)
    if n:
        u.give('奔流减粉', 2, min(100, n*REDUCTION), removable=False)
    if n == len(u.skills):
        fx.run(b, u, v, '魂印·战斗阶段结束·天奔释罪', REDEMPTION)
        b.cleanse(u,WEAK)
        u.give('免弱化异常',2,removable=False)
        b.note(u,'天奔释罪')


def verdict(b, c, ko):
    if c.id == 36135 and not ko and c.allows(984):
        c.user.give('先制', 1, *special_args(36135, 984), later=True)
    if c.id == 36147 and ko and c.allows(1156):
        b.pp(c.user,99)
        b.heal(c.user,c.user.maxhp)
