"""帝录天锋. Entry features accumulate up to the sixth visit."""
from . import primitives as fx
from .peak_terms import params, stage_change
from .terms import status_name

RANDOM = ('烧伤', '冻伤', '中毒', '麻痹', '害怕', '睡眠')
_PP_TURNS, _PP_LOSS, _PP_GAIN = params(38391, 1655)
_BONUS_TURNS, _PERCENT = params(38391, 1469)
_PP_STEP, *_CODES, _COUNT, _DURATION = params(29351, 2476)
_STATUSES = tuple(map(status_name, _CODES))
_BOOST, = params(29352, 962)
_HEAL_TURNS, _HEAL_DIVISOR, _HEAL_THRESHOLD = params(29352, 1065)
_COST_TURNS, _COST_DIVISOR = params(38392, 2231)
_DROP_TURNS, *_DEBUFF, _BLOCK_TURNS = params(38392, 2320)
_DROP = stage_change(_DEBUFF)
HITS = {
    17585: (fx.give('承伤上限', 2, 250, start=fx.ON_ACTION), fx.give('额外增伤', 2, start=fx.NEXT)),
    24168: (fx.give('反暴', 2, start=fx.ON_ACTION), fx.give('吸血', 2, .5, start=fx.NEXT)),
    26555: (fx.give('弹控', 4, start=fx.ON_ACTION), fx.give('古语', 3, start=fx.ON_ACTION),
            fx.give('额外增伤', 2, start=fx.NEXT)),
    32931: (fx.give('封属', 2, start=fx.ON_ACTION, foe=True), fx.change(-1), fx.give('破势', 2)),
    38391: (fx.give('千铭', _PP_TURNS), fx.give('千铭粉伤', _BONUS_TURNS, _PERCENT/100)),
    29352: (fx.unboosted().then(fx.change(2*_BOOST)).otherwise(fx.change(_BOOST)),
            fx.give('喰锋', _HEAL_TURNS),
            fx.give('无视强化', *params(29352, 486), start=fx.NEXT),
            fx.give('先制', *params(29352, 843), start=fx.NEXT)),
    38392: (fx.give('浸血', _COST_TURNS, start=fx.NEXT), fx.give('血雨', _DROP_TURNS),
            fx.give('封属', *params(38392, 478), start=fx.ON_ACTION, foe=True)),
}


def enter(b, u):
    if u.entries > 6:
        return
    features = (('帝录限伤', max(1, u.maxhp//4)), ('帝录增伤', 1), ('免暴', 1),
                ('抑疗', 1), ('帝录回气', 1), ('帝录粉伤', .3))
    for key, value in features[:u.entries]:
        u.give(key, 2, value, removable=False)
    b.note(u, f'触发 {u.entries} 项帝录效果')


def start(b, u):
    if u.hp*2 > u.maxhp:
        if not b.change(b.enemy(u), -1, ('atk','spa','spe')):
            enter(b, u)
            b.cleanse(u)
    elif u.low:
        u.temp['先制'] += 1
        u.temp['低血帝录'] = 1


def pp_gap(u, v):
    theirs = next((v.pp[m.id] for m in v.skills.values() if m.fifth), None)
    if theirs is None:
        return 0
    return max(0, u.pp[next(reversed(u.pp))]-theirs)//_PP_STEP


def power(b, c):
    u, v = c.user, c.target
    if u.temp['低血帝录']:
        c.power *= 2
    if c.id == 10637:
        c.power = min(130, c.power+20*(u.streak-1))
    if c.id == 38391 and c.allows(1959):
        chance, status = params(38391, 1959)
        if not (b.purge(v) and b.inflict(u, v, status_name(status), chance=chance/100)):
            c.multiplier *= 2


def hit(b, c):
    if fx.hit(b, c, HITS):
        return True
    u, v, sid = c.user, c.target, c.id
    if sid == 24169:
        b.change(v, -2, ('spe','acc'))
        b.inflict(u, v, b.rng.choice(RANDOM), chance=.5)
        u.give('六芒', 3, later=v.acted)
    elif sid == 17587:
        b.reverse_up(v)
        b.reverse_down(u)
    elif sid == 24170:
        b.change(u, 1)
        u.give('用招回复', 4, u.maxhp//3)
        v.give('概率封属', 3, .5, missed_window=v.acted)
    elif sid == 17588:
        b.damage(u, v, b.rng.randint(100,200), '固定')
        b.heal(u, b.rng.randint(100,200))
    elif sid == 32929:
        if not (b.purge(v) and b.inflict(u, v, '疲惫', chance=.5)):
            b.inflict(u, v, '流血')
        u.give('免暴伤', 2, missed_window=v.acted)
        u.give('减疗', 2, missed_window=v.acted)
    elif sid == 32930:
        if b.chance(.5):
            b.pp(u, 1)
    elif sid == 26556:
        b.change(u, 1 if v.up else 2)
        u.give('帝灵', 4)
        u.give('先制', 2, 2, later=True)
    elif sid == 29351:
        u.give('弹控', *params(29351, 191), missed_window=v.acted)
        for _ in range(pp_gap(u, v)):
            for status in b.rng.sample(_STATUSES, _COUNT):
                if not b.inflict(u, v, status, _DURATION):
                    b.purge(v)
        step, amount, threshold = params(29351, 2477)
        n = sum(stop-v.turn for stop in v.status.values())
        b.drain(u, v, n//step*amount*(2 if b.priority(u.side, sid) > threshold else 1), '固定')
    elif sid == 38393:
        n = sum(-x for x in u.stages.values() if x < 0)
        amount, = params(38393, 2171)
        b.drain(u, v, n*amount*(2 if v.up else 1), '固定')
        if b.clear_stages(u, False):
            u.give('免弱化', *params(38393, 710), missed_window=v.acted)
        taken = b.reverse_up(v)
        if taken:
            for k, value in taken.items():
                b.change(u, value, (k,))
        else:
            b.clear_stages(v)
    elif sid not in (17589,10637):
        return False
    return True


def used(b, c):
    u, v = c.user, c.target
    if c.damage > 300:
        u.temp['超过300'] = 1
        b.drain(u, v, v.maxhp//3, skill=False)
    elif c.move.attack and not c.damage and u.temp['低血帝录']:
        b.drain(u, v, v.hp, skill=False)
    if c.id == 38392 and c.invalid:
        b.purge(v)
        u.charges['免攻'] = 1
    if c.move.attack and not c.missed and not c.invalid and u.value('浸血'):
        n = u.hp//_COST_DIVISOR
        b.set_hp(u, u.hp-n, '消耗', reason='浸血')
        b.damage(u, v, n, '百分比')
    if u.value('血雨') and not b.change(v, *_DROP):
        v.give('封攻', _BLOCK_TURNS, later=True)
    for key, d in (('喰锋', _HEAL_DIVISOR), ('帝灵', 3)):
        if u.value(key):
            double = key == '喰锋' and u.hp*_HEAL_THRESHOLD < u.maxhp
            n = u.maxhp*(2 if double else 1)//d
            b.heal(u, n)
            b.damage(u, v, n, '百分比')


def battle_end(b, u, v):
    if not u.temp['超过300']:
        b.change(u, 1, ('spa','spe'))


def end(b, u, v):
    for k, loss, gain in (('千铭', _PP_LOSS, _PP_GAIN), ('帝录回气', 1, 1)):
        if u.value(k):
            b.pp(v, -loss)
            b.pp(u, gain)
    if u.value('破势'):
        b.change(v, -1, ('def','spd'))


def verdict(b, c, ko):
    if c.id == 38392 and not ko and c.allows(2351):
        drop, turns = params(38392, 2351)
        if not b.change(c.target, -drop):
            c.target.give('禁换', turns, later=True)
