"""圣甲·盖亚 (3056) and 极渊DS-001 (4797), including the three traits used by resonance."""
from . import primitives as fx
from .dragon import random_status
from .peak_terms import params, stage_change
from .soul_terms import _verified
from .terms import status_name

_COUNTER_HP, _RECOVERY_DIVISOR = _verified(410, 736, (1, 3))
_BOOST, = params(29108, 962)
_EXTRA_TURNS, _EXTRA_DAMAGE = params(29108, 693)
_DRAIN_TURNS, _DRAIN_DIVISOR, DRAIN_THRESHOLD = params(29108, 971)
PIERCE, = params(29108, 886)
_SUBMIT_TURNS, _CHANCE, _STATUS, _DIVISOR = params(38020, 1814)
_DROP_TURNS, *_DEBUFF, _BLOCK_TURNS = params(38020, 2320)
_DROP = stage_change(_DEBUFF)

TRAITS = {'顽强': (3, 3.5, 4, 5, 6, 7), '回神': (3, 3.5, 4, 5, 6, 7),
          '瞬杀': (.3, 1.3, 1.5, 2, 2.5, 3)}
HITS = {
    23286: (fx.change(2, ('atk',)), fx.change(1, ('def', 'spd', 'spe', 'acc'))),
    15968: tuple(fx.change(-1, (key,), .3) for key in ('acc', 'def', 'spe')),
    23287: (fx.give('抵减', 3, 120, start=fx.ON_ACTION), fx.give('免异常', 5, start=fx.ON_ACTION)),
    24780: (fx.change(*stage_change(params(24780, 585))),
            fx.give('霸威', *params(24780, 806), start=fx.ON_ACTION),
            fx.give('弹控', *params(24780, 191), start=fx.ON_ACTION)),
    29108: (fx.unboosted().then(fx.change(2*_BOOST)).otherwise(fx.change(_BOOST)),
            fx.give('额外增伤', _EXTRA_TURNS, _EXTRA_DAMAGE/100, start=fx.NEXT),
            fx.give('吸取', _DRAIN_TURNS, _DRAIN_DIVISOR), fx.charges('破防', 1)),
}


def trait(b, u, key):
    if key not in u.traits or u.charges['算力限制']:
        return False
    if b.rules_version>=11 and u.memory['英雄之诫']:
        return TRAITS[key][u.traits[key]]>50
    return u.temp['算力乱流'] or b.chance(TRAITS[key][u.traits[key]]/100)


def enter(b, u):
    if u.uid == 4797:
        u.memory['算力'] += 100
        u.charges['算力限制'] = 1


def leave(b, u):
    if u.charges['共振体力']:
        b.limit_hp(u, u.maxhp-u.charges['共振体力'], reason='算力共振结束')


def start(b, u):
    v = b.enemy(u)
    if u.uid == 3056:
        if count := u.memory.pop('凛怒', 0):
            random_status(b, u, v, count)
        return
    if u.memory['算力'] >= 50:
        u.memory['算力'] -= 50
        u.temp['算力乱流'] = 1
        b.note(u, f"算力乱流，剩余算力 {u.memory['算力']}")
        # 293–295. Only the three listed traits can resonate, including on
        # an opposing reserve. A vanished member no longer belongs to the team.
        candidates = b.members(v.side) if b.rules_version >= 8 else (v,)
        if u.charges['算力限制'] and any(u.traits.keys() & p.traits.keys() for p in candidates):
            u.charges['算力限制'] = 0
            u.charges['共振体力'] = u.maxhp//10
            if b.rules_version >= 8:
                b.limit_hp(u, u.maxhp+u.charges['共振体力'], src=u, reason='算力共振')
            else:
                u.maxhp += u.charges['共振体力']
            b.set_hp(u, u.hp+u.charges['共振体力'], '增加体力', reason='算力共振')
            b.note(u, '算力共振，暂时提高体力上限')


def after_turn(b, u, v):
    if u.uid == 3056 and u.charges['已出手']:
        b.heal(u, u.maxhp//_RECOVERY_DIVISOR, skill=False)


def end(b, u, v):
    if u.uid == 4797:
        # 294 also covers the five 20% rolls of 1987. The paid effect
        # expires with this turn. Never promote unrelated skill chances.
        guaranteed = b.rules_version >= 8 and u.temp['算力乱流']
        flags = [True]*5 if guaranteed else [b.chance(.2) for _ in range(5)]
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
    if u.uid != 3056 or u.hp or u.temp['已反击']:
        return
    # Direct calls to damage()/execute() from the text simulator run in 选招.
    if not b.legacy_replay and (u is not b.front(u.side) or
            b.phase not in ('选招', '先手行动', '后手行动', '行动开始', '使用技能时',
                            '行动后', '行动结束', '战斗阶段结束')):
        return
    v = b.enemy(u)
    u.temp['已反击'] = 1
    # 410 specifies skill damage, including typed skill packets. 1226 and
    # other attack-only listeners must continue to read only 技能承伤.
    suffered = u.temp['技能承伤']
    if b.rules_version >= 5 and b.experimental:
        suffered += u.temp['属性承伤']
    b.damage(u, v, suffered, '真实')
    if not v.hp and suffered:
        b.set_hp(u, _COUNTER_HP, '保命', reason='反击击败对手')
        b.note(u, f'反击击败对手，保留 {_COUNTER_HP} 点体力')


def hit(b, c):
    if fx.hit(b, c, HITS):
        return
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
    elif sid == 15969:
        b.damage(u, v, v.stat('def')*4//10, '百分比')
    elif sid == 19366:
        if b.steal(u, v):
            divisor, = params(19366, 859)
            b.damage(u, v, v.maxhp//divisor, '百分比')
        u.give('增伤', *params(19366, 776), later=True)
    elif sid == 24779:
        u.give('圣甲气魄', *params(24779, 60))
        v.give('封属', *params(24779, 478), missed_window=v.acted)
        amount, = params(24779, 894)
        b.drain(u, v, amount*(2 if u.hp < v.hp else 1), '固定')
    elif sid == 19367:
        b.reverse_down(u)
    elif sid == 19368:
        threshold, = params(19368, 456)
        if v.hp < threshold:
            b.ko(u, v, instant=True)
    elif sid == 19369:
        if b.purge(v):
            b.change(u, *stage_change(params(19369, 901)))
        percent, = params(19369, 422)
        b.damage(u, v, c.damage*percent//100, '固定')
    elif sid == 38018:
        if b.purge(v):
            v.give('降先制', 1, *params(38018, 867), later=True)
        if b.clear_stages(v):
            u.give('必暴', *params(38018, 1220), later=True)
        source, target = params(38018, 2117)
        b.convert_status(v, status_name(target), (status_name(source),))
        threshold, turns = params(38018, 2321)
        if c.damage < threshold:
            v.give('封属', turns, missed_window=v.acted)
    elif sid == 29107:
        u.give('弹控', *params(29107, 191), missed_window=v.acted)
        cost, status, divisor, loss = params(29107, 2303)
        if u.hp == u.maxhp:
            b.set_hp(u, u.hp-u.maxhp//cost, '消耗')
            b.inflict(u, v, status_name(status))
        else:
            b.drain(u, v, v.maxhp//divisor)
            b.pp(v, -loss)
        shield, cover = params(29107, 2245)
        n = b.fallen(u.side)
        u.shield += n*shield
        u.cover += n*cover
        u.give('先制', *params(29107, 843), later=True)
    elif sid == 38019:
        b.purge(v)
        if b.steal(u, v):
            shield, = params(38019, 1012)
            u.shield += shield
        threshold, chance, status, divisor = params(38019, 1679)
        if not (c.damage > threshold and b.inflict(u, v, status_name(status), chance=chance/100)):
            b.drain(u, v, v.maxhp//divisor)
    elif sid == 38020:
        for p in (u, v):
            b.pp(p, -99)
            b.clear_stages(p)
            b.clear_stages(p, False)
            b.purge(p)
        divisor, = params(38020, 43)
        b.heal(u, u.maxhp//divisor)
        u.give('渎神', _SUBMIT_TURNS)
        u.give('渎神弱化', _DROP_TURNS)
    else:
        return False
    return True


def used(b, c):
    u, v = c.user, c.target
    if u.uid == 3056:
        u.charges['已出手'] = 1
    if u.value('渎神'):
        if not b.inflict(u, v, status_name(_STATUS), chance=_CHANCE/100):
            b.drain(u, v, v.maxhp//_DIVISOR)
    if u.value('渎神弱化') and not b.change(v, *_DROP):
        v.give('封攻', _BLOCK_TURNS, later=True)


def verdict(b, c, ko):
    if ko and c.id == 19368 and c.allows(826):
        c.user.memory['凛怒'], = params(19368, 826)
