"""Ailment clocks. An ailment can tick at the other side's action, at turn end or on expiry."""
from .state import RESTRICT

PERIODIC = ('烧伤', '冻伤', '中毒', '流血', '寄生', '混乱')
EVOLVE = {
    '冰封': ('冻伤', ('spe',)), '焚烬': ('烧伤', ('acc',)), '感染': ('中毒', ('atk', 'spa')),
    '神游': ('失神', ()), '空定': ('沉默', ()), '渐冻': ('冰封', ()),
}


def begin(b, u, action):
    u.temp['行动开始'] = 1
    v = b.enemy(u)
    if '超频' in u.status and action in u.pp:
        b.pp(u, 99, [action])
    for key in PERIODIC:
        if key not in v.status or not v.hp:
            continue
        b.note(v, key + '结算')
        if key == '寄生':
            b.drain(u, v, v.maxhp//8, skill=False)
        elif key == '流血':
            b.damage(u, v, 80, '固定')
        elif key == '混乱':
            if b.chance(.05):
                b.damage(u, v, 50, '固定')
        else:
            b.damage(u, v, v.maxhp//8, '百分比')


def expire(b, u, name, *, later=True):
    del u.status[name]
    if not u.hp:
        return
    if name == '冰封' and b.party[u.side].get('融冬', 0) >= b.turn:
        b.note(u, '冰封结束触发融冬')
        b.ko(b.enemy(u), u)
    elif name in EVOLVE:
        new, keys = EVOLVE[name]
        b.inflict(u, u, new, {'沉默': 2, '冰封': 3}.get(new, 1), later=later)
        if keys:
            b.change(u, -1, keys)
    elif name == '诅咒':
        b.inflict(u, u, b.rng.choice(('烈焰诅咒', '致命诅咒', '虚弱诅咒')), later=later)
    elif name == '超频':
        b.inflict(u, u, '瘫痪', b.rng.randint(1, 2), later=later)
    elif name == '束缚':
        b.damage(b.enemy(u), u, u.maxhp//8, '百分比')


def finish(b, u):
    if not u.hp:
        return
    if u.value('七式') and u.effects['七式'].stop == u.turn+1 and b.enemy(u).hp:
        b.ko(b.enemy(u),u)
        if not u.hp:
            return
    for key in ('烈焰诅咒', '沉默'):
        if key in u.status:
            b.damage(b.enemy(u), u, u.maxhp//8, '百分比')
    if '星赐' in u.status:
        b.pp(u, 2)
    if '星哲' in u.status:
        b.heal(u, u.maxhp//4, skill=False)
    if '星赎' in u.status:
        for name in u.status:
            if name != '星赎' and name not in RESTRICT:
                u.status[name] += 1
    for name in tuple(u.status):
        if u.status[name] <= b.turn+1:
            expire(b, u, name)


def damage_factor(u, v):
    mul = 1
    if '狂暴' in u.status:
        mul *= 2
    if '星赐' in u.status:
        mul *= 1.3
    if '虚弱诅咒' in u.status:
        mul *= .5
    if '致命诅咒' in v.status:
        mul *= 1.5
    if '衰弱' in v.status:
        remaining = v.status['衰弱'] - v.turn
        mul *= (1, 1.25, 1.5, 2, 3.5, 6)[min(5, remaining)]
    return mul
