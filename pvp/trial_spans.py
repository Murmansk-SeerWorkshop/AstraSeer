"""Rule 11. Reviewed round windows for older and seasonal skill families."""

from .catalog import STAGES
from .oracle import draw
from .terms import status_name
from .trial_extra_i_common import active, acted, applied, key


RULES = {
    21: ('unmarked', ('hit', 'on_attack'), {20571: (2, 3, 3)}),
    41: ('unmarked', ('hit', 'incoming_damage'), {20003: (5, 5), 20360: (5, 5)}),
    50: ('iconHit', ('hit', 'incoming_damage'), {20510: (5,), 13199: (1,), 32489: (3,)}),
    76: (
        'iconHit',
        ('hit', 'turn_end'),
        {
            23268: (100, 2, 100),
            11143: (100, 5, 100),
            11146: (10, 3, 25),
            23483: (100, 3, 100),
            14335: (50, 2, 100),
        },
    ),
    78: ('iconHit', 'hit', {16137: (1,), 20979: (3,), 28949: (3,)}),
    106: ('iconHit', 'hit', {16137: (1,)}),
    138: ('iconHit', ('hit', 'incoming_damage'), {23188: (1, 2)}),
    140: ('iconHit', 'hit', {24230: (8, 5), 35178: (8, 5)}),
    153: ('iconHit', ('hit', 'after_attack'), {28505: (4, 1)}),
    156: ('iconHit', 'hit', {28883: (3,)}),
    177: ('iconHit', ('hit', 'opponent_used'), {26485: (3, 3)}),
    407: ('iconHit', ('hit', 'start'), {23185: (0, 1, 3)}),
    439: ('iconHit', ('hit', 'turn_end'), {27871: (4, 300)}),
    502: ('iconHit', ('hit', 'used'), {24300: (3, 4), 28349: (3, 3)}),
    506: ('iconHit', ('hit', 'lethal_damage'), {24636: (1,), 24624: (1,)}),
    519: ('iconHit', ('hit', 'turn_end'), {22588: (5, 40), 27838: (5, 100)}),
    522: ('iconHit', ('hit', 'incoming_damage'), {29143: (3, 400)}),
    535: ('iconHit', ('hit', 'on_attack'), {24828: (3,)}),
    559: ('iconHit', ('hit', 'opponent_used'), {28597: (3,), 28696: (4,)}),
    599: ('iconHit', ('hit', 'incoming_damage'), {28606: (3, 0, 75)}),
    611: ('iconHit', ('hit', 'used'), {29530: (2, 300)}),
    615: ('iconHit', ('hit', 'used'), {29190: (3, 400, 2)}),
    642: ('iconHit', ('hit', 'on_attack'), {23797: (3, 50, 2), 36609: (2, 100, 5)}),
    651: ('iconHit', ('hit', 'turn_end'), {29454: (4, 0, 500)}),
    654: ('iconHit', 'hit', {28606: (3, 100, 1)}),
    658: ('iconHit', ('hit', 'on_attack'), {24740: (100,)}),
    662: ('iconHit', 'hit', {34482: (2,)}),
    670: ('iconHit', ('hit', 'turn_end'), {31833: (3, 0, 0, 45), 28678: (3, 0, 0, 60, 300)}),
    675: ('iconHit', 'hit', {36264: (3,), 24231: (2,), 38085: (3,)}),
    676: ('iconHit', ('hit', 'used'), {26050: (3, 30), 37847: (3, 30)}),
    715: ('iconHit', ('hit', 'on_attack'), {29454: (4, 1)}),
    718: ('iconHit', ('hit', 'opponent_used'), {24232: (3, 2), 36819: (3, 2)}),
    729: ('iconHit', ('hit', 'after_attack'), {17479: (2, 300, 70, 6), 38232: (2, 300, 100, 23)}),
    730: (
        'iconHit',
        ('hit', 'start'),
        {24559: (3, 1, 0, 0, 0, 1, 0), 24949: (3, 1, 0, 0, 0, 1, 0), 27874: (2, 0, 0, 1, 0, 1, 0)},
    ),
    740: ('iconHit', ('hit', 'turn_end'), {24111: (3,)}),
    742: ('iconHit', ('hit', 'on_attack'), {37371: (3, 300, 8)}),
    759: ('iconHit', ('hit', 'start'), {38509: (3, 1, -2)}),
    775: ('iconHit', ('hit', 'on_attack'), {24111: (2, 300), 28362: (3, 400)}),
    791: ('iconHit', ('hit', 'used'), {28147: (4, 4)}),
    804: ('iconHit', ('hit', 'boosts_cleared'), {28497: (3, 1)}),
    829: ('iconHit', ('hit', 'turn_end'), {37551: (3, 3)}),
    878: ('iconHit', ('hit', 'use'), {27550: (2, 8), 36555: (3, 31), 28698: (2, 1)}),
    915: ('iconHit', ('hit', 'used'), {19796: (2, 50, 6), 37168: (2, 100, 6), 38134: (1, 100, 0)}),
    918: ('iconHit', 'hit', {19815: (300, 1, 100)}),
    960: ('iconHit', ('hit', 'used'), {37666: (3, 80, 27)}),
    965: ('iconHit', ('hit', 'used'), {28016: (3, 1)}),
    992: ('iconHit', ('hit', 'used'), {29522: (3, 30)}),
    998: ('iconHit', ('hit', 'boosts_cleared'), {28731: (3, 2)}),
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


def _window(b, u, sid, eid, n, *, later=False, missed=False):
    if not u.hp or b.front(u.side) is not u:
        return False
    u.give(key(sid, eid), n, sid, later=later, missed_window=missed)
    return True


def hit(b, c, eid, a):
    u, v, sid = c.user, c.target, c.id
    if eid == 76:
        if not b.chance(a[0] / 100):
            return False
        return _window(b, u, sid, eid, a[1])
    if eid in (78, 106, 654, 662):
        if eid == 654 and not b.chance(a[1] / 100):
            return False
        token = {78: '物攻落空', 106: '特攻落空', 654: '特攻落空', 662: '免暴伤'}[eid]
        u.give(token, a[0], missed_window=acted(v))
        return True
    if eid == 138:
        return c.first and _window(b, u, sid, eid, a[0])
    if eid == 140:
        return bool(b.damage(u, v, b.rng.randint(v.hp // a[0], v.hp // a[1]), '百分比'))
    if eid == 156:
        v.give('强化失效', a[0], missed_window=acted(v))
        return True
    if eid == 407:
        return _window(b, u, sid, eid, a[2], later=True)
    if eid == 506:
        return _window(b, u, sid, eid, a[0], later=True)
    if eid == 658:
        u.charges[key(sid, eid)] = 1
        return True
    if eid == 675:
        u.give('非必中暴击无效', a[0], later=True)
        return True
    if eid == 715:
        return _window(b, u, sid, eid, 1, later=True)
    if eid == 759:
        if not b.clear_stages(v):
            return False
        # Slot 1 in this template is physical defense, not special attack.
        delayed = not c.first
        if not delayed:
            b.change(v, a[2], ('def',))
        return _window(b, u, sid, eid, a[0] - int(not delayed), later=True)
    if eid == 829:
        amount = c.damage // a[1]
        if not amount:
            return False
        # Use unique, purgeable keys. Each tick stores the original amount.
        prefix = key(sid, eid) + '/'
        slot = 0
        while prefix + str(slot) in u.effects:
            slot += 1
        u.give(prefix + str(slot), a[0], amount, later=True)
        return True
    if eid == 915 and not b.purge(v):
        return False
    if eid == 918:
        return c.damage < a[0] and b._grant_attack_charge(u, '下次攻击增伤', a[2])
    if eid in (611, 676, 730, 878, 915):
        return _window(b, u, sid, eid, a[0], later=True)
    if eid == 21:
        return _window(b, u, sid, eid, b.rng.randint(a[0], a[1]), missed=acted(v))
    if eid in (41, 50, 177, 522, 535, 559, 599, 642, 718, 742, 775, 804, 998):
        return _window(b, u, sid, eid, a[0], missed=acted(v))
    return _window(b, u, sid, eid, a[0])


def start(b, u, v, sid, eid, a):
    if not active(b, u, sid, eid):
        return False
    if eid == 407:
        return b.change(u, a[1], (STAGES[a[0]],))
    if eid == 759:
        return b.change(v, a[2], ('def',))
    if eid == 730:
        return b.change(u, 1, tuple(s for s, enabled in zip(STAGES, a[1:]) if enabled))


def on_attack(b, u, v, sid, eid, a, c):
    if eid == 658:
        if c.damage and u.spend(key(sid, eid)):
            return bool(b.damage(u, v, c.damage * a[0] // 100, '百分比', reflected=True))
        return False
    if not active(b, u, sid, eid):
        return False
    if eid == 21:
        return bool(b.damage(u, v, c.damage // a[2], '百分比', reflected=True))
    if eid == 535:
        return b.change(u, 1, ('def', 'spd'))
    if eid == 642 and b.chance(a[1] / 100):
        return bool(b.damage(u, v, {2: 150, 5: 300}[a[2]], '固定', reflected=True))
    if eid == 715:
        return b.change(v, -a[1], b.rng.sample(STAGES, a[0]))
    if eid == 742 and c.damage < a[1]:
        return applied(b, u, v, status_name(a[2]))
    if eid == 775 and c.damage > a[1]:
        return bool(b.heal(u, u.maxhp))


def incoming_damage(b, u, v, sid, eid, a, kind, amount, c):
    if not active(b, u, sid, eid):
        return amount
    if eid == 522 and u.status:
        return max(0, amount - a[1])
    if kind == '攻击' and c and c.user is v:
        if eid == 138:
            b.damage(u, v, amount // a[1], '百分比', reflected=True)
            return 0
        if eid == 41 and c.move.element == '火':
            return amount // 2
        if not c.move.special:
            if eid == 50:
                return amount // 2
            if eid == 599:
                return amount * (100 - a[2]) // 100
    return amount


def lethal_damage(b, u, v, sid, eid, a, kind, amount, c):
    if active(b, u, sid, eid):
        u.effects.pop(key(sid, eid), None)
        return u.hp - 1
    return amount


def after_attack(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 153:
        return bool(b.heal(u, c.damage // a[1]))
    if eid == 729 and c.damage > a[1]:
        return applied(b, u, v, status_name(a[3]), a[2])


def used(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 615:
        return bool(b.heal(u, u.maxhp if u.hp * a[2] < u.maxhp else a[1]))
    if eid == 791:
        return bool(b.heal(u, u.maxhp * (1 + int(u.hp < v.hp)) // a[1]))
    if eid == 960 and u.up:
        return applied(b, u, v, status_name(a[2]), a[1])
    if not b._current_attack(c, u, v):
        return False
    if eid == 502:
        return bool(b.damage(u, v, v.hp // a[1], '百分比'))
    if eid == 611:
        return bool(b.damage(u, v, a[1], '固定'))
    if eid == 676:
        return bool(b.damage(u, v, (u.stat('def') + u.stat('spd')) * a[1] // 100, '百分比'))
    if eid == 915:
        return applied(b, u, v, status_name(a[2]), a[1])
    if eid == 965:
        return b.change(v, -a[1])
    if eid == 992:
        return bool(b.damage(u, v, u.hp * a[1] // 100, '百分比'))


def opponent_used(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 177 and c.missed:
        return bool(b.heal(u, u.maxhp // a[1]))
    if eid == 559 and c.move.attack:
        pool = ('烧伤', '冻伤', '中毒', '麻痹', '害怕', '睡眠')
        return applied(b, u, v, draw(b, u, pool, 1)[0])
    if eid == 718 and not c.move.attack:
        u.give('必暴', a[1], later=True)
        return True


def boosts_cleared(b, u, v, sid, eid, a, removed):
    if not active(b, u, sid, eid):
        return False
    if eid == 804:
        return b.change(v, -a[1])
    if eid == 998:
        v.give('属性命中失效', a[1], missed_window=acted(v))
        return True


def turn_end(b, u, v, sid, eid, a):
    if eid == 829:
        prefix = key(sid, eid) + '/'
        changed = False
        for token in tuple(u.effects):
            if token.startswith(prefix) and u.value(token) and u.hp and v.hp:
                changed |= bool(b.damage(u, v, u.value(token), '百分比'))
        return changed
    if not active(b, u, sid, eid):
        return False
    if eid == 76:
        return bool(b.damage(u, v, a[2], '固定'))
    if eid == 439 and (u.status or u.down):
        return bool(b.damage(u, v, a[1], '固定'))
    if eid == 519:
        return bool(b.heal(u, (u.up + u.down) * a[1]))
    if eid == 651:
        return bool(b.heal(u, b.rng.randint(a[1], a[2])))
    if eid == 670:
        return bool(b.damage(u, v, u.stat('atk') * a[3] // 100, '百分比'))
    if eid == 740:
        changed = False
        for stat, n in tuple(u.stages.items()):
            if n < 0:
                changed |= b.change(v, n, (stat,))
        return changed


def use(b, u, v, sid, eid, a, c):
    return c.first and active(b, u, sid, eid) and applied(b, u, v, status_name(a[1]))
