"""圣光莫妮卡. Natural blessings, laws and teammate protection have distinct lifetimes."""
from . import primitives as fx
from .catalog import effectiveness, parts, same_type
from .soul_terms import _verified
from .peak_terms import params
from .terms import skill_args, status_name

_FIRST, _REENTRY, _SPENT, _GAINED = _verified(987, 1287, (4, 2, 1, 1))
_SLEEP_CHANCE, _SLEEP_CODE, _DRAIN = params(26358, 1047)
_WATCH, _SUPPRESS = skill_args(25442, 738, 2)

HITS = {
    25442: (fx.give('免异常', *skill_args(25442, 48, 1), start=fx.ON_ACTION),
            fx.give('免弱化', *skill_args(25442, 47, 1), start=fx.ON_ACTION),
            fx.give('神灵涤荡', _WATCH, start=fx.ON_ACTION)),
    26358: (fx.inflict(status_name(_SLEEP_CODE), _SLEEP_CHANCE/100).otherwise(fx.drain(_DRAIN)),
            fx.give('弹控', params(26358, 191)[0], start=fx.ON_ACTION),
            fx.give('必暴', params(26358, 58)[0], start=fx.NEXT),
            fx.give('先制', *params(26358, 843), start=fx.NEXT)),
}


def layers(u):
    return u.memory['自然祝福'] if u.soul == 987 else u.memory['宁界之律']


def give(u, n, law=False):
    key, cap = ('宁界之律', 5) if law else ('自然祝福', 4)
    if not law or u.memory[key] != cap:
        u.memory[key] = max(0, min(cap, u.memory[key]+n))


def enter(b, u):
    if u.soul == 987:
        u.memory['自然祝福'] = _FIRST if u.entries == 1 else _REENTRY
        return
    give(u, 4, True)
    old = b.previous_member(u.side)
    if old is None:
        return
    restored = False
    for sid, mid in zip(u.pp, old.pp):
        if not old.pp[mid] and old.skills[mid].pp:
            if b.ledger is not None:
                b.ledger.pp(b, u, sid, u.pp[sid], 0, '登场')
            u.pp[sid] = 0
            if b.pp(old, old.skills[mid].pp, [mid]):
                restored = True
    if restored:
        old.memory['琼华之庇'] = min(4, old.memory['琼华之庇']+1)
        b.note(old, '获得琼华之庇')


def protects(b, u):
    return any(p.memory['宁界之律'] == 5 for p in b.members(u.side))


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
        old = b.previous_member(v.side)
        if old is not None:
            elements.append(old.element)
        original = max(effectiveness(name, k) for e in elements for k in (e, *parts(e)))
    return original


def battle_end(b, u, v):
    if u.soul == 987:
        give(u, -_SPENT if u.temp['使用技能'] else _GAINED)


def on_attribute(b, foe):
    if b.rules_version < 5:
        foe.give('封攻', _SUPPRESS, later=True)
    elif foe.hp:
        fx.suppress_next_attacks(foe, _SUPPRESS)


def reprise(b, u):
    if b.rules_version >= 5:
        due = u.temp.pop('鸾歌', 0) == u.entries
    else:
        due = u.temp['鸾歌']
    if due and u.hp:
        b.set_hp(u, u.maxhp*params(38318, 1909)[0]//100, '恢复', reason='鸾歌余音')
        b.note(u, '鸾歌余音再次回满体力')


def end(b, u, v):
    if b.rules_version < 5:
        reprise(b, u)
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
    if fx.hit(b, c, HITS):
        return True
    u, v, sid = c.user, c.target, c.id
    if sid in (32516, 38317):
        up = v.up
        timed = any(e.removable for e in v.effects.values())
        removed = b.clear_stages(v)
        if b.purge(v):
            b.heal(u, u.maxhp)
        if removed:
            turns = params(38317, 736)[0] if sid == 38317 else params(32516, 736)[0]
            v.give('封属', turns, missed_window=v.acted)
        if sid == 32516:
            count, threshold, extra = params(32516, 1382)
            give(u, count + (extra if c.damage > threshold else 0))
        else:
            chance, code, fallback, other = params(38317, 1485)
            if not (up and b.inflict(u, v, status_name(code), chance=chance/100)):
                b.inflict(u, v, status_name(other), chance=fallback/100)
            if timed:
                b.pp(v, -99, list(v.pp)[:params(38317, 2429)[0]])
    elif sid == 32517:
        if c.first:
            u.give('闪避攻击', 1)
        else:
            b.damage(u, v, u.maxhp//3, '百分比')
            b.heal(u, u.maxhp//3)
    elif sid == 26359:
        b.change(u, params(26359, 1383)[0]*(2 if u.memory['自然祝福'] else 1))
        u.give('吸取', *params(26359, 971)[:2])
        give(u, params(26359, 1384)[0])
    elif sid == 32518:
        if b.clear_stages(u, False):
            u.give('免弱化', params(32518, 710)[0], missed_window=v.acted)
        b.pp(v, -99, b.rng.sample(list(v.pp), u.memory['自然祝福']))
        u.memory['自然祝福'] = 0
    elif sid == 29299:
        b.change(u, params(29299, 1283)[0]*(2 if c.first else 1))
        u.give('吸取', *params(29299, 971)[:2])
        shelter_count = sum(p.memory['琼华之庇'] for p in b.members(u.side))
        if layers(u) < shelter_count:
            give(u, shelter_count, True)
        turns, bonus = params(29299, 1558)
        u.give('暴击增伤', turns, bonus/100, later=True)
        u.charges['暴击强制命中'] = params(29299, 2380)[0]
    elif sid == 38318:
        if not b.reverse_up(v):
            b.clear_stages(v)
            b.purge(v)
        if b.reverse_down(u):
            b.inflict(u, v, status_name(params(38318, 1054)[0]))
        n = halve(u)
        if n:
            v.give('封属' if b.legacy_replay else '属性命中失效', n, missed_window=v.acted)
        if u.hp:
            percent, threshold = params(38318, 1909)
            u.temp['鸾歌'] = u.hp*100 > u.maxhp*threshold
            if b.rules_version >= 5 and u.temp['鸾歌']:
                u.temp['鸾歌'] = u.entries
            b.set_hp(u, u.maxhp*percent//100, '恢复', reason='鸾歌余音')
            b.note(u, '鸾歌余音回满体力')
    elif sid == 38319:
        if c.damage:
            side = b.party[u.side]
            side['后继回气'] = side.get('后继回气', 0)+params(38319, 2432)[1]
        else:
            b.purge(v)
            b.inflict(u, v, status_name(params(38319, 2430)[0]))
    elif sid != 32519:
        return False
    return True


def verdict(b, c, ko):
    if ko and c.id == 32519 and c.allows(1386):
        give(c.user, -params(32519, 1386)[0])
    if ko and c.id == 38319 and c.allows(2426):
        n = halve(c.user)
        if n:
            b.party[c.target.side]['圣语空心'] = b.turn+n
