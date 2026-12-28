"""Rules 5. Landed attacks, shield and cover reactions in trial group I."""
from .terms import status_name
from .trial_extra_i_common import acted, active, applied, arm, attack_charge, key


_RECEIVE = ('hit', 'on_attack')
_BREAK = ('hit', 'shield_broken')
RULES = {
    817: ('iconHit', _RECEIVE, {28737: (3,), 29127: (1,)}),
    1351: ('iconHit', _BREAK, {26195: (350, 1)}),
    1388: ('iconHit', _BREAK, {28586: (300, 1)}),
    1617: ('iconHit', _RECEIVE, {27437: (4, 100, 9, 1)}),
    1626: ('iconHit', 'hit', {38010: (40,)}),
    1751: ('iconHit', _BREAK, {25915: (400, 400, 50, 7), 26301: (400, 400, 100, 20),
                             26427: (400, 400, 100, 28), 34779: (400, 200, 50, 9)}),
    1752: ('iconHit', _BREAK, {25873: (400, 300, 2)}),
    1754: ('iconHit', _BREAK, {28586: (300, 300, 1)}),
    1793: ('iconHit', _RECEIVE, {35796: (1, 777)}),
    2628: ('iconHit', ('hit', 'incoming_damage'), {38664: (5, 50)}),
}


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1626:
        # 372, 409. Reflect absorbed damage before 2318 spends any remaining
        # shield. Breaking or replenishing one is independent of this total.
        absorbed = u.temp['本回合护盾承伤']
        if c.first or not v.hp or type(absorbed) is not int or absorbed <= 0:
            return False
        amount = absorbed * args[0] // 100
        return bool(amount and b.damage(u, v, amount, '百分比', reflected=True, reason='护盾承伤反弹'))
    if eid in (817, 1617):
        return arm(b, u, c.id, eid, args[0], later=acted(v))
    marker = key(c.id, eid)
    if eid == 1793:
        u.charges[marker] = args[0]
    elif eid == 2628:
        # Like the preceding 2627 on 38664, count positive levels at hit.
        levels = sum(n for n in v.stages.values() if n > 0)
        percent = min(args[1], args[0]*levels)
        if percent <= u.charges[marker]:
            return False
        u.charges[marker] = percent
    else:
        # Glossaries 111, 112, 371–373. As with 26057 the barrier can grow
        # across casts, but its disappearance fires the reaction only once.
        if eid in (1351, 1388):
            u.cover += args[0]
        elif eid in (1751, 1752, 1754):
            u.shield += args[0]
        else:
            return False
        u.charges[marker] = 1
    return True


def on_attack(b, u, v, sid, eid, args, c):
    # Glossaries 466 and 598. Only 1793 requires actual attack HP loss.
    if eid == 1793:
        if c.damage <= 0 or not u.spend(key(sid, eid)):
            return False
        return c.damage > args[1] and bool(b.heal(u, u.maxhp))
    if not active(b, u, sid, eid):
        return False
    if eid == 817:
        v.give('易伤', 1, later=True)
        return True
    if eid == 1617:
        return applied(b, u, v, status_name(args[2]), args[1], later=True) or b.change(u, args[3])
    return False


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if eid != 2628 or kind != '攻击' or amount <= 0 or not b._current_attack(c, v, u):
        return amount
    percent = attack_charge(u, v, key(sid, eid), c)
    if not percent:
        return amount
    if v.temp['减伤上限']:
        percent = min(30, percent)
    return int(amount*(100-percent*(1-c.ignore_reduction))//100)


def shield_broken(b, u, v, sid, eid, args, kind):
    if eid in (1351, 1388):
        if kind != '罩' or u.cover:
            return False
    elif eid not in (1751, 1752, 1754) or kind != '盾' or u.shield:
        return False
    # Spend before nested damage, status and PP callbacks can re-enter.
    if not u.spend(key(sid, eid)):
        return False
    # 373. A disabled shield can disappear, but cannot deliver an effect.
    if kind == '盾' and b.shield_disabled(u):
        return False
    later = acted(v) or bool(v.temp['行动开始'])
    if eid == 1351:
        v.charges['封攻'] = max(v.charges['封攻'], args[1])
    elif eid == 1388:
        v.give('封攻', args[1], later=later)
    elif eid == 1751:
        loss = b.damage(u, v, args[1], '固定')
        status = applied(b, u, v, status_name(args[3]), args[2], later=later)
        return bool(loss or status)
    elif eid == 1752:
        loss = b.drain(u, v, args[1], '固定')
        cleared = b.pp(v, -99, b.rng.sample(list(v.pp), args[2]))
        return bool(loss or cleared)
    else:  # 1754
        b.damage(u, v, args[1], '固定')
        u.charges['翻倍'] = max(u.charges['翻倍'], args[2])
    return True
