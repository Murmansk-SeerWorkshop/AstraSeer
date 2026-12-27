"""卫岳 (4510). Possession is distinct from remaining shield and cover points."""
from . import primitives as fx
from .peak_terms import params, with_effect
from .terms import status_name

_BOOST, = params(28317, 962)
_TURNS, _DIVISOR, _THRESHOLD = params(28317, 717)
_EVADE_TURNS, _EVADE, _FIRST, _SECOND = params(28317, 1975)
COUNTERS = (status_name(_FIRST), status_name(_SECOND))
SACRIFICE = with_effect(1979)
HITS = {
    28317: (fx.unboosted().then(fx.change(2*_BOOST)).otherwise(fx.change(_BOOST)),
            fx.give('流水', _TURNS, _DIVISOR),
            fx.give('闪避攻击', _EVADE_TURNS, _EVADE/100, start=fx.ON_ACTION),
            fx.give('命中反制', _EVADE_TURNS, start=fx.ON_ACTION),
            fx.give('先制', *params(28317, 843), start=fx.NEXT)),
}
SHIELD = (fx.purge().then(fx.heal()), fx.clear().then(fx.pp(99)))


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
        if c.allows(1959):
            chance, status = params(36613, 1959)
            if not (b.purge(c.target) and b.inflict(c.user, c.target, status_name(status), chance=chance/100)):
                c.multiplier *= 2


def hit(b, c):
    if fx.hit(b, c, HITS):
        return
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
            divisor, = params(36614, 1977)
            b.damage(u, v, u.maxhp//divisor, '百分比')
        chance, status, divisor = params(36614, 1978)
        if not (b.clear_stages(v) and b.inflict(u, v, status_name(status), chance=chance/100)):
            b.damage(u, v, u.maxhp//divisor, '百分比')
    elif sid == 28316:
        u.charges['反弹异常'], = params(28316, 1935)
        open_both(b, u)
        fx.run(b, u, v, '命中', SHIELD)
    elif sid in SACRIFICE:
        if b.purge(v):
            b.party[u.side]['后继满血'] = True
        if b.clear_stages(v):
            b.party[u.side]['后继满气'] = True
        b.sacrifice(u)
        b.note(u, '耗尽自身体力')
    else:
        return False


def used(b, c):
    u, v = c.user, c.target
    if u.value('流水'):
        low = u.hp*_THRESHOLD < u.maxhp
        n = b.damage(u, v, v.maxhp//u.value('流水'), '百分比')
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
