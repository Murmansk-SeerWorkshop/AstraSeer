"""圣光莫妮卡. Natural blessings, laws and teammate protection have distinct lifetimes."""
from .catalog import effectiveness, parts, same_type


def layers(u):
    return u.memory['自然祝福'] if u.soul == 987 else u.memory['宁界之律']


def give(u, n, law=False):
    key, cap = ('宁界之律', 5) if law else ('自然祝福', 4)
    if not law or u.memory[key] != cap:
        u.memory[key] = max(0, min(cap, u.memory[key]+n))


def enter(b, u):
    if u.soul == 987:
        u.memory['自然祝福'] = 4 if u.entries == 1 else 2
        return
    give(u, 4, True)
    if b.previous[u.side] is None:
        return
    old = b.teams[u.side][b.previous[u.side]]
    restored = False
    for sid, mid in zip(u.pp, old.pp):
        if not old.pp[mid] and old.skills[mid].pp:
            u.pp[sid] = 0
            if b.pp(old, old.skills[mid].pp, [mid]):
                restored = True
    if restored:
        old.memory['琼华之庇'] = min(4, old.memory['琼华之庇']+1)
        b.note(old, '获得琼华之庇')


def protects(b, u):
    return any(p.memory['宁界之律'] == 5 for p in b.teams[u.side])


def shelter(u):
    if u.memory['琼华之庇']:
        return sum(n == 0 for n in u.pp.values())
    return 0


def blocked(b, c):
    u, v = c.user, c.target
    return (v.soul == 2072 and not same_type(u.element, c.move.element)
            and b.chance(.25*layers(v)))


def factor(b, c, original):
    u, v, name = c.user, c.target, c.move.element
    a, d = protects(b, u), protects(b, v)
    if a and d:
        return original
    if a:
        original = max(effectiveness(k, v.element) for k in (name, *parts(name)))
    elif d:
        original = min(effectiveness(name, k) for k in (v.element, *parts(v.element)))
    if u.value('择敌系') and not d:
        elements = [v.element]
        if b.previous[v.side] is not None:
            elements.append(b.teams[v.side][b.previous[v.side]].element)
        original = max(effectiveness(name, k) for e in elements for k in (e, *parts(e)))
    return original


def battle_end(b, u, v):
    if u.soul == 987:
        give(u, -1 if u.temp['使用技能'] else 1)


def end(b, u, v):
    if u.temp['鸾歌'] and u.hp:
        u.hp = u.maxhp
        b.note(u, '鸾歌余音再次回满体力')
    if u.soul != 987 and layers(u):
        n = 2 + (layers(u) == 5)
        if not v.temp['选择技能']:
            give(u, -1, True)
            if b.inflict(u, v, '沉默', n, later=True):
                return
        u.give('择敌系', n, later=True, removable=False)


def halve(u):
    give(u, -(u.memory['宁界之律']//2), True)
    return u.memory['宁界之律']


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in (32516, 38317):
        up = v.up
        timed = any(e.removable for e in v.effects.values())
        removed = b.clear_stages(v)
        if b.purge(v):
            b.heal(u, u.maxhp)
        if removed:
            v.give('封属', 2, later=v.acted)
        if sid == 32516:
            give(u, 1 + (c.damage > 250))
        else:
            if not (up and b.inflict(u, v, '睡眠')):
                b.inflict(u, v, '空定')
            if timed:
                b.pp(v, -99)
    elif sid == 25442:
        u.give('免异常', 4, later=v.acted)
        u.give('免弱化', 4, later=v.acted)
        u.give('神灵涤荡', 3, later=v.acted)
    elif sid == 26358:
        if not b.inflict(u, v, '睡眠', chance=.8):
            b.drain(u, v, v.maxhp//3)
        u.give('弹控', 4, later=v.acted)
        u.give('必暴', 2, later=True)
        u.give('先制', 2, 2, later=True)
    elif sid == 32517:
        if c.first:
            u.give('闪避攻击', 1)
        else:
            b.damage(u, v, u.maxhp//3, '百分比')
            b.heal(u, u.maxhp//3)
    elif sid == 26359:
        b.change(u, 2 if u.memory['自然祝福'] else 1)
        u.give('吸取', 4, 3)
        give(u, 2)
    elif sid == 32518:
        if b.clear_stages(u, False):
            u.give('免弱化', 3, later=v.acted)
        b.pp(v, -99, b.rng.sample(list(v.pp), u.memory['自然祝福']))
        u.memory['自然祝福'] = 0
    elif sid == 29299:
        b.change(u, 2 if c.first else 1)
        u.give('吸取', 4, 3)
        shelter_count = sum(p.memory['琼华之庇'] for p in b.teams[u.side])
        if layers(u) < shelter_count:
            give(u, shelter_count, True)
        u.give('暴击增伤', 3, 1, later=True)
        u.charges['暴击强制命中'] = 2
    elif sid == 38318:
        if not b.reverse_up(v):
            b.clear_stages(v)
            b.purge(v)
        if b.reverse_down(u):
            b.inflict(u, v, '空定')
        n = halve(u)
        if n:
            v.give('封属', n, later=v.acted)
        if u.hp:
            u.temp['鸾歌'] = u.hp*2 > u.maxhp
            u.hp = u.maxhp
            b.note(u, '鸾歌余音回满体力')
    elif sid == 38319:
        if c.damage:
            side = b.party[u.side]
            side['后继回气'] = side.get('后继回气', 0)+1
        else:
            b.purge(v)
            b.inflict(u, v, '空定')
    elif sid != 32519:
        return False
    return True


def verdict(b, c, ko):
    if ko and c.id == 32519:
        give(c.user, -1)
    if ko and c.id == 38319:
        n = halve(c.user)
        if n:
            b.party[c.target.side]['圣语空心'] = b.turn+n
