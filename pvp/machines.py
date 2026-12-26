"""圣甲·盖亚 (3056) and 极渊DS-001 (4797), including the three traits used by resonance."""
from .dragon import random_status

TRAITS = {'顽强': (3, 3.5, 4, 5, 6, 7), '回神': (3, 3.5, 4, 5, 6, 7),
          '瞬杀': (.3, 1.3, 1.5, 2, 2.5, 3)}


def trait(b, u, key):
    if key not in u.traits or u.charges['算力限制']:
        return False
    return u.temp['算力乱流'] or b.chance(TRAITS[key][u.traits[key]]/100)


def enter(b, u):
    if u.uid == 4797:
        u.memory['算力'] += 100
        u.charges['算力限制'] = 1


def leave(b, u):
    if u.charges['共振体力']:
        u.limit_hp(u.maxhp-u.charges['共振体力'])


def start(b, u):
    v = b.enemy(u)
    if u.uid == 3056:
        if u.memory.pop('凛怒', 0):
            random_status(b, u, v, 1)
        return
    if u.memory['算力'] >= 50:
        u.memory['算力'] -= 50
        u.temp['算力乱流'] = 1
        b.note(u, f"算力乱流，剩余算力 {u.memory['算力']}")
        if u.charges['算力限制'] and u.traits.keys() & v.traits.keys():
            u.charges['算力限制'] = 0
            u.charges['共振体力'] = u.maxhp//10
            u.maxhp += u.charges['共振体力']
            u.hp += u.charges['共振体力']
            b.note(u, '算力共振，暂时提高体力上限')


def after_turn(b, u, v):
    if u.uid == 3056 and u.charges['已出手']:
        b.heal(u, u.maxhp//3, skill=False)


def end(b, u, v):
    if u.uid == 4797:
        flags = [b.chance(.2) for _ in range(5)]
        if flags[0]:
            b.cleanse(u)
        if flags[1]:
            b.pp(u, 1)
        if flags[2]:
            b.pp(v, -1)
        if flags[3]:
            b.change(u, 1)
        if flags[4]:
            b.heal(u, 200, skill=False)
            b.damage(u, v, 200, '固定')
        if not any(flags):
            u.memory['算力'] += 20


def lethal(b, u):
    if u.uid == 3056 and not u.hp and not u.temp['已反击']:
        v = b.enemy(u)
        u.temp['已反击'] = 1
        b.damage(u, v, u.temp['技能承伤'], '真实')
        if not v.hp and u.temp['技能承伤']:
            u.hp = 1
            b.note(u, '反击击败对手，保留 1 点体力')


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 23285:
        b.cleanse(u, ('烧伤', '冻伤', '中毒'))
        b.clear_stages(u, False)
        b.heal(u, u.maxhp)
        u.give('必暴', 2, later=True)
        u.give('攻击先制', 1, 2, later=True)
    elif sid == 15967:
        if not c.first:
            b.damage(u, v, 100, '固定')
    elif sid == 23286:
        b.change(u, 2, ('atk',))
        b.change(u, 1, ('def', 'spd', 'spe', 'acc'))
    elif sid == 15968:
        for key in ('acc', 'def', 'spe'):
            if b.chance(.3):
                b.change(v, -1, (key,))
    elif sid == 23287:
        u.give('抵减', 3, 120, later=v.acted)
        u.give('免异常', 5, later=v.acted)
    elif sid == 15969:
        b.damage(u, v, v.stat('def')*4//10, '百分比')
    elif sid == 19366:
        if b.steal(u, v):
            b.damage(u, v, v.maxhp//3, '百分比')
        u.give('增伤', 2, 1, later=True)
    elif sid == 24779:
        u.give('圣甲气魄', 4)
        v.give('封属', 2, later=v.acted)
        b.drain(u, v, 400 if u.hp < v.hp else 200, '固定')
    elif sid == 19367:
        b.reverse_down(u)
    elif sid == 24780:
        b.change(u, 1)
        u.give('霸威', 3, later=v.acted)
        u.give('弹控', 5, later=v.acted)
    elif sid == 19368:
        if v.hp < 300:
            b.ko(u, v)
    elif sid == 19369:
        if b.purge(v):
            b.change(u, 2, ('atk', 'spe'))
        b.damage(u, v, c.damage*4//10, '固定')
    elif sid == 38018:
        if b.purge(v):
            v.give('降先制', 1, 3, later=True)
        if b.clear_stages(v):
            u.give('必暴', 2, later=True)
        if b.cleanse(v, ['流血']):
            b.inflict(u, v, '诅咒')
        if c.damage < 300:
            v.give('封属', 2, later=v.acted)
    elif sid == 29107:
        u.give('弹控', 4, later=v.acted)
        if u.hp == u.maxhp:
            u.hp -= u.maxhp//2
            b.inflict(u, v, '流血')
        else:
            b.drain(u, v, v.maxhp//3)
            b.pp(v, -2)
        n = 125*sum(p.out and not p.memory['消逝'] for p in b.teams[u.side])
        u.shield += n
        u.cover += n
        u.give('先制', 2, 2, later=True)
    elif sid == 29108:
        b.change(u, 1 if u.up else 2)
        u.give('额外增伤', 2, 1, later=True)
        u.give('吸取', 4, 3)
        u.charges['破防'] = 1
    elif sid == 38019:
        b.purge(v)
        if b.steal(u, v):
            u.shield += 300
        if not (c.damage > 400 and b.inflict(u, v, '流血')):
            b.drain(u, v, v.maxhp//3)
    elif sid == 38020:
        b.cleanse(u)
        for p in (u, v):
            b.pp(p, -99)
            b.clear_stages(p)
            b.clear_stages(p, False)
            b.purge(p)
        b.heal(u, u.maxhp)
        u.give('渎神', 2)
    else:
        return False
    return True


def used(b, c):
    u, v = c.user, c.target
    if u.uid == 3056:
        u.charges['已出手'] = 1
    if u.value('渎神'):
        if not b.inflict(u, v, '臣服'):
            b.drain(u, v, v.maxhp//3)
        if not b.change(v, -1, ('atk', 'spa', 'spe')):
            v.give('封攻', 2, later=True)


def verdict(b, c, ko):
    if ko and c.id == 19368:
        c.user.memory['凛怒'] = 1
