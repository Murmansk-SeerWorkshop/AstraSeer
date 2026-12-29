"""Rule 11. Expiry, barrier loss, reactions and one-use grants."""

from .oracle import draw
from .state import WEAK, RESTRICT
from .terms import status_name
from .trial_extra_c_common import male
from .trial_extra_i_common import active, acted, arm, key

RULES = {
    1353: ('iconHit', ('hit', 'use'), {36954: (3, 100, 6)}),
    1376: ('iconHit', ('hit', 'use'), {26346: (3, 100, 6, 3)}),
    1427: ('iconHit', 'hit', {26687: (3, 50, 50), 27900: (3, 80, 50), 32995: (3, 50, 50)}),
    1463: ('iconHit', 'hit', {36296: (), 28957: ()}),
    1531: ('iconHit', ('hit', 'use'), {29188: (5, 20, 1)}),
    1558: ('iconHit', 'hit', {29148: (2, 50), 29189: (2, 100)}),
    1559: ('iconHit', 'hit', {37210: (3, 100)}),
    1566: ('iconHit', ('hit', 'after_turn'), {28303: (3,), 37261: (3,)}),
    1585: ('iconHit', ('hit', 'opponent_use'), {28282: (3, 2), 38326: (3, 2)}),
    1602: ('iconHit', ('hit', 'use'), {27631: (4, 2, 100)}),
    1622: ('iconHit', ('hit', 'opponent_use'), {27344: (3, 50, 1, 50)}),
    1637: ('iconHit', ('hit', 'opponent_used'), {38326: (3, 2)}),
    1753: ('iconHit', ('hit', 'shield_broken'), {28957: (350, 3)}),
    1768: ('iconHit', ('hit', 'incoming_damage'), {27903: (1, 300), 36543: (1, 300)}),
    1770: ('iconHit', 'hit', {27856: ()}),
    1778: ('iconHit', ('hit', 'after_turn'), {29302: (2, 2)}),
    1806: ('iconHit', 'hit', {35890: ()}),
    1833: ('iconHit', ('hit', 'opponent_used'), {28314: (3, 2)}),
    1836: ('iconHit', ('hit', 'use'), {37730: (3, 3, 2)}),
    1879: ('iconHit', ('hit', 'shield_broken'), {29189: (200, 200, 50, 19)}),
    1935: ('iconHit', 'hit', {36545: (1,)}),
    1961: ('iconHit', ('hit', 'incoming_damage'), {36546: (1, 300)}),
    2038: ('iconHit', ('hit', 'status_removed'), {37211: (2, 2, 2)}),
    2071: ('iconHit', ('hit', 'defeated'), {36820: (3, 100)}),
    2102: ('iconHit', ('hit', 'used'), {38599: (2, 100, 1)}),
    2160: ('iconHit', ('hit', 'use'), {28707: (2, 2)}),
    2221: ('iconHit', ('hit', 'on_attack'), {37551: (3, 30, 1)}),
    2231: ('iconHit', ('hit', 'used'), {29424: (3, 3)}),
    2233: ('iconHit', ('hit', 'opponent_used'), {37661: (3, 1, 200)}),
    2282: ('iconHit', ('hit', 'use'), {29012: (4, 3, 25)}),
    2306: ('iconHit', ('hit', 'used'), {38252: (2, 7, 320)}),
    2364: ('iconHit', 'hit', {38150: (3, 1)}),
    2365: ('iconInherent', 'invalid', {29187: ()}),
    2368: ('iconHit', ('hit', 'use'), {29193: (2, 9)}),
}
TAGS = {eid: row[0] for eid, row in RULES.items()}


def compile_clause(sid, eid, args):
    if (
        type(eid) is int
        and type(sid) is int
        and type(args) is tuple
        and all(type(n) is int for n in args)
        and eid in RULES
    ):
        _, phases, signed = RULES[eid]
        if signed.get(sid) == args:
            return phases


def hit(b, c, eid, a):
    u, v, sid = c.user, c.target, c.id
    if eid in (1353, 1376, 1531, 1602, 1836, 2160, 2282):
        # In rule 12 the 2282 after-use hook still runs on the granting cast.
        return arm(b, u, sid, eid, a[0], later=not (eid == 2282 and b.rules_version >= 12))
    if eid in (1585, 1622, 1637, 1833, 2221, 2233):
        u.give(key(sid, eid), a[0], sid, missed_window=acted(v))
        if eid == 2221:
            u.give('闪避攻击', a[0], a[1] / 100, missed_window=acted(v))
        return True
    if eid == 1427:
        u.give('契约闪避', a[0], a[1], missed_window=acted(v))
        u.give('契约减伤', a[0], a[2], missed_window=acted(v))
    elif eid == 1463 and c.first:
        u.temp['无圣显'] = 1
    elif eid == 1558:
        u.give('暴击增伤', a[0], a[1] / 100, later=True)
    elif eid == 1559:
        u.give('技能免耗', a[0], a[1])
    elif eid == 1566:
        return arm(b, u, sid, eid, a[0])
    elif eid == 1753:
        u.shield += a[0]
        u.charges[key(sid, eid)] = 1
    elif eid in (1768, 1961):
        u.charges[key(sid, eid)] = a[0]
    elif eid == 1770:
        u.charges['战魂附体'] = 1
    elif eid == 1778:
        u.temp[key(sid, eid)] = 1
    elif eid == 1806:
        if not male(b, v):
            b.heal(u, u.maxhp)
        else:
            v.charges['失心迷阵'] = 1
    elif eid == 1879:
        u.cover += a[0] + a[1] * int(u.stat('def') + u.stat('spd') > v.stat('def') + v.stat('spd'))
        u.charges[key(sid, eid)] = 1
    elif eid == 1935:
        u.charges['反弹异常'] += a[0]
    elif eid == 2038:
        if not any(e.removable for e in v.effects.values()):
            if b.inflict(u, u, status_name(a[2])):
                u.charges[key(sid, eid)] = 1
        elif b.purge(v):
            b.inflict(u, v, status_name(a[1]))
    elif eid == 2071:
        u.charges[key(sid, eid)] = 1
    elif eid in (2102, 2231):
        return arm(b, u, sid, eid, a[0], later=eid == 2231)
    elif eid == 2306:
        u.charges[key(sid, eid)] = a[0]
    elif eid == 2364:
        v.give('究极封属', a[0], a[1], missed_window=acted(v))
    elif eid == 2368:
        u.charges['蜃阙双防'] = a[0]
    return True


def incoming_damage(b, u, v, sid, eid, a, kind, amount, c):
    if (eid == 1768 and kind == '攻击') or (eid == 1961 and kind in ('固定', '百分比')):
        if not b.attack_immunity_disabled(u) and u.spend(key(sid, eid)):
            if eid == 1768:
                u.shield += min(a[1], amount)
            else:
                u.cover += min(a[1], amount)
            return 0
    return amount


def on_attack(b, u, v, sid, eid, a, c):
    if active(b, u, sid, eid):
        from .soul_closing import _random_zero

        _random_zero(b, v, a[2])
        return True


def opponent_use(b, u, v, sid, eid, a, c):
    if active(b, u, sid, eid):
        if eid == 1585 and c.move.attack:
            u.give('必暴', a[1], later=True)
            return True
        if eid == 1622 and not c.move.attack:
            if b.chance(a[1] / 100):
                v.give('封属', 1)
            else:
                u.charges['初始抵挡'] = a[2]
                u.charges['初始减伤'] = a[3]
            return True


def opponent_used(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return
    if eid == 1637 and not c.move.attack:
        v.give('属性命中失效', a[1], later=True)
    elif eid == 1833 and c.move.attack:
        v.give('攻击失效', a[1], later=True)
    elif eid == 2233:
        return b.damage(u, v, len(v.status) // a[1] * a[2], '固定')
    else:
        return False
    return True


def _inflict(b, u, v, pool, n):
    for status in draw(b, u, tuple(sorted(pool)), n):
        b.inflict(u, v, status)


def use(b, u, v, sid, eid, a, c):
    if eid == 2368:
        if c.move.attack and u.spend('蜃阙双防'):
            c.mirage = True
            return True
        return False
    if not active(b, u, sid, eid):
        return False
    if eid == 1353 and c.first:
        return b.inflict(u, v, status_name(a[2]), chance=a[1] / 100) or b.purge(v)
    if eid == 1376 and c.move.attack:
        return b.inflict(u, v, status_name(a[2]), chance=a[1] / 100) or b.drain(u, v, v.maxhp // a[3])
    if eid == 1531:
        return b.damage(u, v, u.maxhp * a[1] // 100, '真实')
    if eid == 1602:
        if u.hp == u.maxhp:
            for p in b.members(u.side):
                if p is not u and p.hp:
                    b.heal(p, a[2])
        else:
            b.heal(u, u.maxhp // a[1])
        return True
    if eid == 1836:
        n = v.maxhp // a[1]
        return b.damage(u, v, n * 2, '百分比') if u.hp * a[2] < u.maxhp else b.drain(u, v, n)
    if eid == 2160:
        _inflict(b, u, v, set(WEAK) - RESTRICT, a[1])
        return True
    if eid == 2282:
        n = u.maxhp // a[1]
        gained = b.heal(u, n)
        if b.rules_version >= 12:
            if not gained or not v.hp:
                return bool(gained)
            n = gained
        immune = b.immune(v, '百分比')
        b.damage(u, v, n, '百分比')
        if immune:
            b.damage(u, v, u.maxhp * a[2] // 100, '真实')
        return True


def used(b, u, v, sid, eid, a, c):
    if eid == 2282:
        return use(b, u, v, sid, eid, a, c)
    if eid == 2306 and c.invalid and u.spend(key(sid, eid)):
        b.inflict(u, v, status_name(a[1]))
        if c.move.attack and c.damage < a[2]:
            # Explicit exception. Other invalid attacks still have zero damage.
            b.damage(u, v, a[2] - c.damage, '攻击')
        return True
    if not active(b, u, sid, eid):
        return
    if eid == 2102 and b.chance(a[1] / 100):
        _inflict(b, u, v, WEAK, a[2])
        return True
    if eid == 2231 and b._current_attack(c, u, v):
        n = u.hp // a[1]
        b.set_hp(u, u.hp - n, '消耗', src=u, reason='事务排期')
        return b.damage(u, v, n, '百分比')


def status_removed(b, u, v, sid, eid, a, status, reason):
    if status == '烧伤' and u.spend(key(sid, eid)):
        return b.heal(u, u.maxhp)


def shield_broken(b, u, v, sid, eid, a, kind):
    if eid == 1753 and kind == '盾' and u.spend(key(sid, eid)):
        return b.heal(u, u.maxhp // a[1])
    if eid == 1879 and kind == '罩' and u.spend(key(sid, eid)):
        return b.inflict(u, v, status_name(a[3]), chance=a[2] / 100)


def after_turn(b, u, v, sid, eid, a):
    if eid == 1566 and u.due_value(key(sid, eid)):
        return bool(b.reverse_up(v))
    if eid == 1778 and u.temp.pop(key(sid, eid), 0) and not u.temp['被攻击']:
        v.give('弘善降先', a[0], a[1], later=True)
        return True


def defeated(b, u, v, sid, eid, a):
    if u.spend(key(sid, eid)):
        v.charges['漫雾减疗'] = a[0]
        return True


def invalid(b, c, eid, a):
    c.user.charges['龙予转系'] = 2
    return True


def waive(b, u, v, mid):
    if u.value('技能免耗') and b.chance(u.value('技能免耗') / 100):
        return True
    if mid == 35890 and male(b, v) and v.charges['失心迷阵']:
        from .trial_effects import covered
        from .terms import references

        return any(
            row[0] == 1806 and flag
            for row, flag in zip(references()['skills'][str(mid)], covered(mid, rules_version=b.rules_version))
        )
    return False
