"""蓓丽安特 (4643). The record and its released energy belong to the team."""
from . import primitives as fx
from .peak_terms import params
from .state import CONTROL, attached_names
from .terms import status_name

WEAKNESS = ('烧伤', '冻伤', '中毒', '流血', '混乱', '易燃', '失明', '失神', '沉默')
_DAWN_THRESHOLD, _DAWN_COUNT, DAWN_PRIORITY = params(37349, 1203)
_SKY_TURNS, _SKY_CHANCE, _SKY_COUNT = params(37353, 2102)
HITS = {
    22409: (fx.change(-1, ('spe',)), fx.change(-2, ('acc',))),
    22410: (fx.inflict('害怕'),),
    28721: (fx.change(1, ('def', 'spa', 'spd')), fx.give('闪避攻击', 2, start=fx.ON_ACTION),
            fx.give('无垠天野', 2, start=fx.ON_ACTION)),
    28722: (fx.give('弹控', *params(28722, 191), start=fx.ON_ACTION),
            fx.give('免弱化', *params(28722, 47), start=fx.ON_ACTION),
            fx.charges('攻击转化', *params(28722, 1314)), fx.give('星垂', *params(28722, 2168))),
    37351: (fx.give('星霞', 2, start=fx.ON_ACTION),),
}


def initialize(b, u):
    items = {k: n for k, n in u.resist.items() if n > 0 and k not in ('固定', '百分比', '暴击')}
    if items:
        top = [k for k, n in items.items() if n == max(items.values())]
        if len(top) == 1:
            b.party[u.side]['星执'] = top[0]


def enter(b, u):
    u.memory['星执体力'] = u.maxhp


def replace(b, dst, status):
    party = b.party[dst.side]
    return (status not in attached_names(b) and (status == party.get('星执')
            or (party.get('星执者', 0) and dst is b.front(dst.side))))


def defeated_at(b, u):
    party = b.party[u.side]
    party.pop('星执', None)
    party['星执者'] = u.memory['星执体力']
    if not b.legacy_replay:
        # Glossary 239 removes the entire maximum, independent of the energy snapshot.
        u.memory['消逝'] = 1
        u.maxhp = 0
        b.note(u, '消逝并化为星执者')


def spend(b, u, *, recovery=False):
    party = b.party[u.side]
    energy = party.get('星执者', 0)
    if not energy or (recovery and not u.hp):
        return
    n = min(energy, max(150, energy*15//100))
    if n == energy:
        del party['星执者']
    else:
        party['星执者'] -= n
    b.note(u, f'星执者消耗 {n}，剩余 {energy-n}')
    if recovery:
        b.heal(u, n, skill=False)
    else:
        b.damage(u, b.enemy(u), n, '真实')


def power(b, c):
    if c.id == 37349 and c.allows(1959):
        chance, status = params(37349, 1959)
        if not (b.purge(c.target) and b.inflict(c.user, c.target, status_name(status), chance=chance/100)):
            c.multiplier *= 2


def spent(b, u, m):
    u.spend('曙天')


def cut_pp(b, v, count=2):
    choices = [m for m, pp in v.pp.items() if pp]
    b.pp(v, -99, b.rng.sample(choices, min(count, len(choices))))


def hit(b, c):
    if fx.hit(b, c, HITS):
        return
    u, v, sid = c.user, c.target, c.id
    record = b.party[u.side].get('星执')
    if sid == 37349:
        threshold, divisor = params(37349, 1088)
        if c.damage > threshold:
            b.drain(u, v, v.maxhp//divisor)
        if c.damage < _DAWN_THRESHOLD:
            u.charges['曙天'] = _DAWN_COUNT
    elif sid == 37350:
        b.damage(u, u, u.maxhp, '百分比')
    elif sid == 28723:
        boost, lock = params(28723, 2169)
        b.change(u, boost*(2 if record in CONTROL else 1))
        if record and record not in CONTROL:
            u.give('锁强化', lock, missed_window=v.acted)
        u.give('星河', *params(28723, 532))
        u.give('先制', *params(28723, 843), later=True)
        turns, percent = params(28723, 693)
        u.give('额外增伤', turns, percent/100, later=True)
    elif sid == 37352:
        if b.reverse_down(u):
            cut_pp(b, v, *params(37352, 907))
        if b.steal(u, v):
            cut_pp(b, v, *params(37352, 931))
        u.marks['星祈'], = params(37352, 1702)
    elif sid == 37353:
        if record:
            divisor, block = params(37353, 2167)
            b.convert_status(v, record)
            if record in CONTROL:
                b.drain(u, v, v.maxhp//divisor)
            else:
                v.give('封属', block, missed_window=v.acted)
        u.give('星幕', _SKY_TURNS)
    else:
        return False


def used(b, c):
    u, v = c.user, c.target
    if c.id == 22410 and c.missed:
        b.heal(u, u.maxhp//4)
    if u.value('星河'):
        amount = u.maxhp//u.value('星河')
        b.heal(u, amount)
        b.damage(u, v, amount, '百分比')
    if u.value('星幕') and b.chance(_SKY_CHANCE/100):
        for status in b.rng.sample(WEAKNESS, _SKY_COUNT):
            b.inflict(u, v, status)


def end(b, u, v):
    record = b.party[u.side].get('星执')
    if amount := u.value('星垂'):
        b.damage(u, v, amount, '真实' if record and record not in CONTROL else '固定')
        if record in CONTROL:
            b.heal(u, amount)
    if u.value('无垠天野') and u.effects['无垠天野'].stop == b.turn+1:
        b.pp(u, 2)
        b.heal(u, u.maxhp//3)


def verdict(b, c, ko):
    if c.id == 37353 and ko and c.allows(1654):
        b.party[c.target.side]['后继首招无效'], = params(37353, 1654)
