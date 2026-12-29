"""芳馨·茉蕊儿. The opponent's locked command, including an interrupted one, sets the branch."""
from .catalog import STAGES
from .soul_terms import _verified
from .peak_terms import params
from .terms import status_name

# The two 500s belong to the old soul. 芳馨之祝 has its own description.
_CAP_909, _, _SHIELD_909, _COVER_909, _ = _verified(909, 1191, (2, 1, 500, 500, 1))
_, _CAP_1825, _, _ = _verified(1825, 2215, (1, 3, 1, 1))


def selected(b, u, sid, other):
    v = b.enemy(u)
    if not isinstance(other, int):
        if u.soul == 1825:
            u.memory['灵茉之芯'] = min(3, u.memory['灵茉之芯']+1)
    elif b.effective_move(v, other).attack:
        b.pp(v, -99, [b.rng.choice(list(v.pp))])
        u.temp['芳馨上限'] = u.maxhp//(_CAP_1825 if u.soul == 1825 else _CAP_909)
    else:
        u.temp['芳馨免疫'] = 1


def defeated(b, u):
    party = b.party[u.side]
    shield, cover = (_SHIELD_909, _COVER_909) if u.soul == 909 else (500, 500)
    party['后继护盾'] = party.get('后继护盾', 0)+shield
    party['后继护罩'] = party.get('后继护罩', 0)+cover
    if u.soul == 909:
        party['免异常次数'] = 1
    else:
        party['芳馨之祝'] = u.memory['灵茉之芯']+1


def renew(b, u):
    n = b.party[u.side].pop('芳馨之祝', 0)
    if n:
        u.memory['芳馨截止'] = u.turn+n
        u.maxhp += 500
        b.set_hp(u, u.hp+500, '增加体力', reason='芳馨之祝')
        b.note(u, f'芳馨之祝，体力上限增加 500，持续 {n} 回合')


def before(b, u, v, n=1, count=None):
    if count is None:
        count = u.value('青萝') or 3
    for key in b.rng.sample(STAGES, count):
        if b.change(v, -n, (key,)):
            b.change(u, n, (key,))


def power(b, c):
    if c.id == 32043 and c.user.up:
        c.multiplier *= 2
    elif c.id == 37194 and c.allows(2124):
        chance = params(37194, 2124)[0]*(2 if c.user.up or c.target.down else 1)
        if b.chance(chance/100):
            c.multiplier *= 2


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 30510:
        b.clear_stages(v)
        b.drain(u, v, 100, '固定')
    elif sid == 13131:
        if not c.first and b.chance(.5):
            b.change(v, -1, ('spe',))
    elif sid == 25361:
        u.give('免弱化', 3, missed_window=v.acted)
        u.give('免异常', 3, missed_window=v.acted)
        b.pp(v, -99, [b.rng.choice(list(v.pp))])
    elif sid == 30512:
        b.pp(u, 2)
    elif sid == 25362:
        b.change(u, 2, ('spa','spe'))
        u.give('抵减', 3, 200, missed_window=v.acted)
    elif sid == 30514:
        b.change(u, 1, ('def','spd'))
        u.give('用招回复', 3, 200)
    elif sid == 30515:
        u.temp['茶靡'] = 1
    elif sid in (25363, 26130, 28646):
        if sid == 26130:
            reflect, steal = params(26130, 191)[0], params(26130, 849)
        elif sid == 28646:
            reflect, steal = params(28646, 191)[0], params(28646, 849)
        else:
            reflect, steal = 5, (3, 3)
        u.give('弹控', reflect, missed_window=v.acted)
        u.give('青萝', *steal)
        if sid == 25363:
            v.give('耗竭', 3, 3, missed_window=v.acted)
        elif sid == 26130:
            u.give('免弱化', *params(26130, 47), missed_window=v.acted)
            u.give('生命长河', params(26130, 1077)[0], later=v.acted)
        else:
            u.give('反馈', params(28646, 922)[0])
            turns, _, amount = params(28646, 1655)
            u.give('繁荫回气', turns, amount)
            u.give('繁荫', params(28646, 663)[0], later=v.acted)
    elif sid in (30516, 37194):
        if c.first:
            if sid == 37194:
                b.drain(u, v, v.maxhp//params(37194, 1867)[0])
            u.give('免攻击', 1)
        else:
            amount = u.maxhp//(params(37194, 939)[0] if sid == 37194 else 3)
            b.damage(u, v, amount, '百分比')
            b.heal(u, amount)
    elif sid in (25364,26131):
        stage, threshold = params(26131, 1014) if sid == 26131 else (1, 2)
        turns, divisor = params(26131, 532) if sid == 26131 else (4, 3)
        drain = params(26131, 597) if sid == 26131 else (4, 3)
        b.change(u, stage*(2 if u.hp*threshold > u.maxhp else 1))
        if sid == 25364 or b.rules_version < 12:
            u.give('用招回复', turns, u.maxhp//divisor)
        u.give('繁花', *drain)
        if sid == 25364:
            u.give('免小伤', 3, 300, missed_window=v.acted)
        else:
            u.give('芳馨', turns, divisor)
            u.give('失强吸取', params(26131, 1109)[0], missed_window=v.acted)
    elif sid == 30517:
        if b.clear_stages(v):
            u.give('必暴', 2, later=True)
        b.drain(u, v, min(300,100*u.uses[sid]), '固定')
    elif sid == 32042:
        count, change = params(32042, 425)
        before(b, u, v, -change, count)
        u.cover += params(32042, 1342)[0]
    elif sid == 32044:
        if b.steal(u, v, 2):
            v.give('降先制', *params(32044, 1207), later=True)
        divisor, threshold = params(32044, 799)
        n = u.maxhp*(2 if u.hp*threshold < u.maxhp else 1)//divisor
        b.heal_with_damage(u, v, n)
    elif sid == 37193:
        u.cover += params(37193, 2122)[0]
        u.charges['琼林'] = 1
        turns, priority, loss = params(37193, 1726)
        if not v.up:
            b.change(v, -loss)
        elif b.steal(u, v):
            v.give('降先制', turns, priority, later=True)
        divisor, threshold = params(37193, 977)
        b.drain(u, v, v.maxhp*(2 if u.hp*threshold < u.maxhp else 1)//divisor)
    elif sid in (32045,37195):
        status = status_name(*params(32045, 889)) if sid == 32045 else '感染'
        success = b.purge(v) and b.inflict(u, v, status)
        if sid == 37195:
            if success:
                for k in ('中毒','睡眠','寄生')[:u.memory['灵茉之芯']]:
                    b.inflict(u, v, k)
            else:
                b.drain(u, v, v.maxhp//params(37195, 2123)[0])
            if not v.status:
                b.damage(u, v, params(37195, 1680)[0], '真实')
    elif sid != 32043:
        return False
    return True


def used(b, c):
    u, v = c.user, c.target
    if u.value('芳馨'):
        n = u.maxhp//u.value('芳馨')
        if b.rules_version >= 12:
            b.heal_with_damage(u, v, n)
        else:
            b.damage(u, v, n, '百分比')
    if u.value('繁花'):
        b.drain(u, v, v.maxhp//u.value('繁花'))


def end(b, u, v):
    if u.temp['茶靡']:
        cost = u.hp-1
        b.set_hp(u, 1, '消耗', reason='茶靡')
        b.damage(u, v, cost//2, '百分比')
    if u.value('繁荫回气'):
        b.pp(u, u.value('繁荫回气'))


def verdict(b, c, ko):
    if ko and c.id == 30515:
        b.party[c.target.side]['下一攻击无效'] = True
