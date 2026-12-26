"""柯尔霍德. Keep mirror bonuses virtual so clearing and stealing never grant real stages."""
from .state import ATTACHED


def start(b, u):
    if u.low:
        u.temp['增伤'] += 1
        u.temp['先制'] += 1
        u.temp['残血'] = 1
    elif u.hp*2 > u.maxhp:
        u.temp['高血'] = 1


def credit(b, u, n):
    if n <= 0 or u.memory['弥沦之镜'] >= 4:
        return
    gained, u.memory['镜计量'] = divmod(u.memory['镜计量'] + n, 500)
    if gained:
        u.memory['弥沦之镜'] = min(4, u.memory['弥沦之镜'] + gained)
        b.note(u, f"弥沦之镜 {u.memory['弥沦之镜']} 面")


def ratio(u, damage):
    return min(50, damage*100//u.maxhp)


def reduce(b, u, amount, ignore, ceiling):
    if u.soul == 748:
        rate = 50 if 2*amount > u.hp else 0
    else:
        rate = ratio(u, amount)
    new = int(amount*(100-min(ceiling*100, rate)*(1-ignore))//100)
    if u.soul == 2150:
        credit(b, u, amount-new)
    return new


def lifesteal(b, u, damage):
    if u.soul == 2150:
        credit(b, u, b.heal(u, damage * ratio(u, damage)//100, skill=False))
    elif u.temp['残血']:
        b.heal(u, damage//2, skill=False)


def battle_end(b, u, v):
    if u.soul != 2150:
        return
    keys = [k for k in v.status if k in ATTACHED]
    b.rng.shuffle(keys)
    for i, k in enumerate(keys):
        stop = v.status.pop(k)
        if i < u.memory['弥沦之镜']:
            u.status[k] = max(u.status.get(k, 0), stop)
            b.note(u, '转移' + k)
            b.heal(u, u.maxhp*3//10, skill=False)
            b.pp(u, 1)
        else:
            b.note(v, '解除' + k)


def end(b, u, v):
    if u.soul == 748:
        if u.hp*2 > u.maxhp:
            u.give('弹控', 2, later=True, removable=False)
        return
    if not u.temp['高血'] or not v.hp:
        return
    for status, turns in tuple(v.attempts):
        b.inflict(u, v, status, turns, later=True)
    if len(u.status) != len(v.status):
        n = b.cleanse(u)
        if n:
            party = b.party[v.side]
            party['没夜之月'] = max(party.get('没夜之月', 0), b.turn) + n*2
            b.note(v, f'没夜之月延长 {n*2} 回合')


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in (31086, 38551):
        if b.purge(v):
            b.party[u.side]['免异常次数'] = 1
        if sid == 31086:
            u.give('煞白之影', 3, later=v.acted)
        else:
            u.give('闪避攻击', 3, 1, later=v.acted)
            a, d = b.shorten(u), b.shorten(v)
            if a:
                b.inflict(u, v, '冰封')
            if d:
                b.inflict(u, v, '害怕')
            if not (a or d):
                party = b.party[v.side]
                party['没夜之月'] = max(party.get('没夜之月', 0), b.turn) + 1 + u.memory['弥沦之镜']
                b.note(v, '被附加没夜之月')
    elif sid == 25652:
        u.give('弹控', 4, later=v.acted)
        if not b.inflict(u, v, '害怕'):
            b.damage(u, v, v.maxhp//3, '百分比')
        u.give('额外增伤', 2, 1, later=True)
    elif sid == 31089:
        if c.first:
            b.change(u, 1)
    elif sid in (25653, 29465):
        b.change(u, 2 if v.status else 1)
        u.give('吸取', 4, 3)
        u.give('先制', 2, 2, later=True)
        if sid == 29465:
            u.give('最低伤害', 2, 400, later=True)
            for key in ('没夜之月', '寒月', '血月'):
                if key in b.party[v.side]:
                    until = b.party[v.side].pop(key)
                    b.party[u.side][key] = max(b.party[u.side].get(key, 0), until)
                    if key == '没夜之月':
                        b.cleanse(v, ['魇昧'])
    elif sid in (31090, 38552):
        if sid == 38552:
            u.charges['已破先制'] = 1
            if v.up:
                b.purge(v)
                b.inflict(u, v, '冰封', 3)
            if '魇昧' in v.status:
                for party in b.party:
                    party['融冬'] = b.turn+4
        for k, n in b.reverse_down(u).items():
            b.change(v, -n, (k,))
    elif sid in (31091, 38553):
        taken = b.reverse_up(v)
        if not taken:
            b.clear_stages(v)
        for k, n in taken.items():
            b.change(u, n, (k,))
        rate = 25 + 5*u.memory['弥沦之镜'] if sid == 38553 else min(40, 10+10*u.uses[sid])
        b.drain(u, v, v.maxhp*rate//100)
    else:
        return False
    return True
