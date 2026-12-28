"""混沌魔君索伦森."""
from . import primitives as fx, soul_terms
from .catalog import STAGES
from .peak_terms import params, stage_change
from .terms import status_name

SOUL = soul_terms.sorensen()

HITS = {
    11775: (fx.give('必中', 1, start=fx.NEXT),),
    22746: (fx.give('消亡', 5),),
    22747: (fx.purge(),),
    30470: (fx.purge().then(fx.guard_team(2)),),
    30992: (fx.purge().then(fx.guard_team(*params(30992, 928))),),
}

ENTRY = (fx.clear().then(fx.give('禁止强化', SOUL.lock_turns, start=fx.ON_ACTION, foe=True),
                         fx.charges('封属', 1, foe=True)),)


def enter(b, u):
    fx.run(b, u, b.enemy(u), '魂印·登场', ENTRY)


def equalize(b, u):
    v = b.enemy(u)
    for key in STAGES:
        if v.stages[key] > u.stages[key]:
            v.stages[key] = u.stages[key]


def start(b, u):
    equalize(b, u)
    if not u.up:
        guarded = b.chance(SOUL.guard_chance)
        if guarded:
            u.temp['魔君抵挡'] = 1
        else:
            u.temp['魔君减伤'] = SOUL.reduction
        if b.ledger is not None:
            b.ledger.rule(b, u, '魂印·魔君抵挡判定', guarded, soul=728, eid=1011,
                          chance=SOUL.guard_chance, fallback=SOUL.reduction)


def guard(b, u, cast):
    # Client helper 179: damage blocking does not cancel a landed skill.
    # Legacy records consumed the same flag in the pre-hit invalidation gate.
    if b.legacy_replay or not u.temp.pop('魔君抵挡', 0):
        return False
    cast.damage_guard = True
    b.note(u, '魔君抵挡本次攻击伤害')
    return True


def power(b, c):
    if c.id == 30992 and c.allows(1129):
        chance, factor = params(30992, 1129)
        if b.chance(chance*(2 if c.user.up else 1)/100):
            c.multiplier *= factor
    elif c.id == 30470 and b.chance(.2*(2 if c.user.up else 1)):
        c.multiplier *= 3
    elif c.id == 30472 and not c.target.up:
        c.multiplier *= 2
    elif c.id == 30994 and not c.target.up and c.allows(1021):
        c.multiplier *= 1 + params(30994, 1021)[0]/100


def hit(b, c):
    if fx.hit(b, c, HITS):
        return True
    u, v, sid = c.user, c.target, c.id
    if sid == 22745:
        if c.first:
            u.give('堕世', 1)
    elif sid == 14859:
        b.heal(u, c.damage*3//10)
    elif sid == 15039:
        b.damage(u, v, (v.maxhp-v.hp)//5, '百分比')
    elif sid == 15043:
        b.damage(u, v, v.hp//8, '百分比')
    elif sid == 25340:
        u.give('弹控', 5, missed_window=v.acted)
        if not b.inflict(u, v, '害怕'):
            b.drain(u, v, v.maxhp//3)
        b.change(v, -2 if u.hp < v.hp else -1)
    elif sid == 25604:
        u.give('弹控', *params(25604, 191), missed_window=v.acted)
        chance, code, divisor = params(25604, 1047)
        if not b.inflict(u, v, status_name(code), chance=chance/100):
            b.drain(u, v, v.maxhp//divisor)
        if b.clear_shield(v):
            b.change(v, -params(25604, 1215)[0] * (2 if u.hp < v.hp else 1))
    elif sid in (30471,30993):
        n = b.rng.randint(200, 500 if sid == 30993 else 400)
        b.damage(u, v, n+(100 if u.up else 0), '固定')
    elif sid == 25341:
        b.change(u, 1)
        b.heal(u, u.maxhp)
        u.give('额外增伤', 2, 1.5, later=True)
        u.give('先制', 2, 2, later=True)
    elif sid == 25605:
        b.change(u, *stage_change(params(25605, 585)))
        amount = u.maxhp//params(25605, 1005)[0]
        b.heal(u, amount)
        b.damage(u, v, amount, '百分比')
        turns, extra = params(25605, 693)
        u.give('额外增伤', turns, extra/100, later=True)
        u.give('先制', *params(25605, 843), later=True)
    elif sid == 30472:
        if b.reverse_down(u):
            u.give('先制', 2, 2, later=True)
    elif sid == 30994:
        if b.reverse_up(v):
            fx.run(b, u, v, '命中·反转强化成功', fx.RESTORE)
    elif sid == 30995:
        if b.clear_stages(v):
            v.charges['封攻'] = params(30995, 1217)[0]
        group, damage = params(30995, 1133)
        matches = sum(u.stages[k] == v.stages[k] for k in STAGES)
        b.damage(u, v, matches//group*damage, '固定')
    else:
        return False
    return True


def battle_end(b, u, v):
    equalize(b, u)
    if u.up:
        amount = min(u.maxhp//SOUL.healing_divisor, u.maxhp-u.hp)
        b.heal(u, amount, skill=False)
        b.damage(u, v, amount, '百分比')


def end(b, u, v):
    if u.value('消亡'):
        b.damage(u, v, 100, '固定')


def verdict(b, c, ko):
    if not ko and c.id == 30995 and c.allows(1218):
        c.user.give('先制', *params(30995, 1218), later=True)
