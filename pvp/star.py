"""瀚宇星皇. Resolve 星皇之怒 as an extra action, never a new command."""
from . import primitives as fx
from .state import Cast
from .soul_terms import _verified
from .peak_terms import with_effect

RAGE_CHANCE, RAGE_POWER, GIFT_DIVISOR, PROTECTION_TURNS, _ = _verified(622, 903, (50, 50, 8, 3, 1))

# 1094–1098 are indivisible zero-argument clauses. The first four trigger
# on hit. The fifth's crit reward and rage roll are inherent to the move.
CORE = {sid: eid for eid in range(1094, 1099) for sid in with_effect(eid)}
HITS = {
    30376: (fx.purge().then(fx.drain_pp(2)),
            fx.clear().then(fx.give('星怒加成', 2, .2, start=fx.NEXT))),
    25294: (fx.give('瀚空之门', 3, start=fx.ON_ACTION), fx.guard_team(2)),
    25295: (fx.BOOST_WHEN_LOW, fx.LIFESTEAL, fx.charges('怒概率', 2)),
}
RAGE = {
    25294: (fx.give('锁回合', 2, start=fx.ON_ACTION), fx.HASTE),
    25295: (fx.give('增伤', 2, start=fx.NEXT), fx.charges('减半', 2)),
    30381: (fx.charges('攻击先制', 2),),
}


def hit(b, c):
    if fx.hit(b, c, HITS):
        return True
    u, v, sid = c.user, c.target, c.id
    if sid == 30379:
        b.damage(u, v, b.rng.randint(1, 500), '固定')
    elif sid == 30380:
        if c.damage < 280:
            b.inflict(u, v, '疲惫')
    elif sid != 30381:
        return False
    return True


def verdict(b, c, ko):
    if c.id == 30380 and not ko and c.allows(1097):
        c.target.give('封攻', 1, later=True)


def rage(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 30381 and c.crit and not c.invalid and not c.missed and c.allows(1098):
        u.charges['怒威力'] = 2
    # Soul 622 independently permits one attempt when the skill is invalid.
    if not v.hp or not u.hp:
        return
    # A missed attack may still roll the extra action, without replaying
    # its on-hit effects. Muting an on-hit clause remains a separate gate.
    if not c.invalid and ((c.missed and b.rules_version < 13) or sid not in CORE
                          or not c.allows(CORE[sid])):
        return
    if not b.chance(c.rage_chance):
        return
    if b.rules_version >= 6 and b.phase == '行动结束':
        b._phase('额外行动')
    u.memory['星皇之怒'] += 1
    b.note(u, '星皇之怒，额外行动')
    if c.move.attack:
        extra = Cast(u, v, c.move, c.first, power=c.move.power if c.rage_power else c.move.power*RAGE_POWER//100,
                     bonus=True)
        b.strike(extra)
    if sid == 30376 and not v.up:
        b.damage(u, v, v.maxhp//3, '百分比', cast=Cast(u, v, c.move, c.first, bonus=True))
    elif sid in RAGE:
        fx.run(b, u, v, '魂印·星皇之怒', RAGE[sid])
    elif sid == 30380 and v.hp:
        if not b.inflict(u, v, '失明', chance=.5):
            v.give('封属', 2, missed_window=v.acted)
