"""蓓丽安特 (4643). The record and its released energy belong to the team."""
from .state import CONTROL, ATTACHED

WEAKNESS = ('烧伤', '冻伤', '中毒', '流血', '混乱', '易燃', '失明', '失神', '沉默')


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
    return (status not in ATTACHED and (status == party.get('星执')
            or (party.get('星执者', 0) and dst is b.front(dst.side))))


def defeated_at(b, u):
    party = b.party[u.side]
    party.pop('星执', None)
    party['星执者'] = u.memory['星执体力']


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
    if c.id == 37349:
        if b.purge(c.target):
            b.inflict(c.user, c.target, '束缚')
        else:
            c.multiplier *= 2


def cut_pp(b, v):
    choices = [m for m, pp in v.pp.items() if pp]
    b.pp(v, -99, b.rng.sample(choices, min(2, len(choices))))


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    record = b.party[u.side].get('星执')
    if sid == 22409:
        b.change(v, -1, ('spe',))
        b.change(v, -2, ('acc',))
    elif sid == 22410:
        b.inflict(u, v, '害怕')
    elif sid == 37349:
        if c.damage > 300:
            b.drain(u, v, v.maxhp//3)
        elif c.damage < 300:
            u.give('先制', 1, 1, later=True)
    elif sid == 28721:
        b.change(u, 1, ('def', 'spa', 'spd'))
        u.give('闪避攻击', 2, 1, later=v.acted)
        u.give('无垠天野', 2, later=v.acted)
    elif sid == 37350:
        b.damage(u, u, u.maxhp, '百分比')
    elif sid == 28722:
        u.give('弹控', 5, later=v.acted)
        u.give('免弱化', 5, later=v.acted)
        u.charges['攻击转化'] = 1
        u.give('星垂', 3)
    elif sid == 37351:
        u.give('星霞', 2, later=v.acted)
    elif sid == 28723:
        b.change(u, 2 if record in CONTROL else 1)
        if record and record not in CONTROL:
            u.give('锁强化', 3, later=v.acted)
        u.give('星河', 4)
        u.give('先制', 2, 2, later=True)
        u.give('增伤', 2, 1, later=True)
    elif sid == 37352:
        if b.reverse_down(u):
            cut_pp(b, v)
        if b.steal(u, v):
            cut_pp(b, v)
        u.marks['星祈'] = True
    elif sid == 37353:
        if record:
            if b.cleanse(v):
                b.inflict(u, v, record)
            if record in CONTROL:
                b.drain(u, v, v.maxhp//3)
            else:
                v.give('封属', 2, later=v.acted)
        u.give('星幕', 2)
    else:
        return False


def used(b, c):
    u, v = c.user, c.target
    if c.id == 22410 and c.missed:
        b.heal(u, u.maxhp//4)
    if u.value('星河'):
        b.heal(u, u.maxhp//2)
        b.damage(u, v, u.maxhp//2, '百分比')
    if u.value('星幕'):
        b.inflict(u, v, b.rng.choice(WEAKNESS))


def end(b, u, v):
    record = b.party[u.side].get('星执')
    if u.value('星垂'):
        b.damage(u, v, 240, '真实' if record and record not in CONTROL else '固定')
        if record in CONTROL:
            b.heal(u, 240)
    if u.value('无垠天野') and u.effects['无垠天野'].stop == b.turn+1:
        b.pp(u, 2)
        b.heal(u, u.maxhp//3)


def verdict(b, c, ko):
    if c.id == 37353 and ko:
        b.party[c.target.side]['后继首招无效'] = True
