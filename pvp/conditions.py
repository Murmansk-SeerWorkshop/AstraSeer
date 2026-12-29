"""Ailment clocks. An ailment can tick at the other side's action, at turn end or on expiry."""
from . import ember
from .state import RESTRICT, is_control

PERIODIC = ('烧伤', '冻伤', '中毒', '流血', '寄生', '混乱')
AFTER_TURN = ('烈焰诅咒', '沉默')
EVOLVE = {
    '冰封': ('冻伤', ('spe',)), '焚烬': ('烧伤', ('acc',)), '感染': ('中毒', ('atk', 'spa')),
    '神游': ('失神', ()), '空定': ('沉默', ()), '渐冻': ('冰封', ()),
}


def deadline(b, u, name, turns, later):
    """Do not count a missed action or a periodic tick that already happened."""
    extend = (later or u.turn_closed or (u.acted and (is_control(b, name) or name == '臣服'))
              or (name in PERIODIC and b.enemy(u).temp['行动开始']))
    if b.rules_version >= 6 and name == '魇昧':
        turns = min(5, turns)  # 575 also covers refresh and conversion.
    return u.turn + turns + int(extend)


def begin(b, u, action):
    u.temp['行动开始'] = 1
    v = b.enemy(u)
    if '超频' in u.status and action in u.pp:
        b.pp(u, 99, [action])
    replaced = False
    if b.rules_version >= 11 and b.experimental and v.hp:
        from .soul_covenants import tea
        replaced = tea(b, v)
        if replaced:
            b.damage(u, v, v.maxhp//6, '真实', reason='琼花仙荼')
    for key in PERIODIC:
        if (replaced and key == '中毒') or key not in v.status or not v.hp:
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
    if not u.hp:
        del u.status[name]
        return
    if name == '冰封' and b.party[u.side].get('融冬', 0) >= b.turn:
        del u.status[name]
        b.note(u, '冰封结束触发融冬')
        b.ko(b.enemy(u), u)
        return
    keys = ()
    if name in EVOLVE:
        new, keys = EVOLVE[name]
        turns = {'沉默': 2, '冰封': 3}.get(new, 1)
    elif name == '诅咒':
        new, turns = b.rng.choice(('烈焰诅咒', '致命诅咒', '虚弱诅咒')), 1
    elif name == '超频':
        new, turns = '瘫痪', b.rng.randint(1, 2)
    else:
        del u.status[name]
        b.status_removed(u, name, '到期')
        if name == '束缚':
            b.damage(b.enemy(u), u, u.maxhp//8, '百分比')
        return
    if b.rules_version == 1:
        del u.status[name]
        b.inflict(u, u, new, turns, later=later)
    else:
        b.convert_status(u, new, (name,), turns=turns, later=later)
    if keys:
        b.change(u, -1, keys)


def turn_end(b, u):
    """Glossaries 265, 276 and 418 apply before after-turn damage."""
    if '烧伤' in u.status and ember.active(b):
        u.status['烧伤'] += 1
    if '星赐' in u.status:
        b.pp(u, 2)
    # Only 4677 has a documented late renewal. Keep the glossary-276
    # timing for ordinary recipients and replays of earlier rule versions.
    if '星哲' in u.status and not (b.rules_version >= 11 and u.soul == 1879):
        b.heal(u, u.maxhp//4, skill=False)
    if '星赎' in u.status:
        for name in u.status:
            if name != '星赎' and name not in RESTRICT:
                u.status[name] += 1


def finish(b, u):
    """Expire once. A new conversion must not tick in its creation window."""
    if not u.hp:
        return ()
    if u.value('七式') and u.effects['七式'].stop == u.turn+1 and b.enemy(u).hp:
        b.ko(b.enemy(u), u)
        if not u.hp:
            return ()
    if b.rules_version == 1:
        for key in AFTER_TURN:
            if key in u.status:
                b.damage(b.enemy(u), u, u.maxhp//8, '百分比')
        turn_end(b, u)
        due = ()
    else:
        due = tuple(key for key in AFTER_TURN if key in u.status)
    for name, stop in tuple(u.status.items()):
        if name not in due and stop <= b.turn+1 and u.status.get(name) == stop:
            expire(b, u, name)
    return due


def after_turn(b, u, due):
    # Glossaries 22 and 25. Keep the final tick, but honor a cleanse on revival.
    for key in due:
        if key in u.status:
            if u.hp:
                b.damage(b.enemy(u), u, u.maxhp//8, '百分比')
            if key in u.status and u.status[key] <= b.turn+1:
                del u.status[key]
                b.status_removed(u, key, '到期')


def damage_factor(u, v, *, legacy=False):
    mul = 1
    if '狂暴' in u.status:
        mul *= 2
    if legacy and '星赐' in u.status:
        mul *= 1.3
    if '虚弱诅咒' in u.status:
        mul *= .5
    if '致命诅咒' in v.status:
        mul *= 1.5
    if '衰弱' in v.status:
        remaining = v.status['衰弱'] - v.turn
        mul *= (1, 1.25, 1.5, 2, 3.5, 6)[min(5, remaining)]
    return mul
