"""Rule 11. Basic effects on exact rows from the public skill table."""

from . import oracle
from .catalog import STAGES, effectiveness
from .state import control_names
from .terms import status_name
from .trial_extra_c_common import male
from .trial_oaths import _sealed

RULES = {
    4: (
        'iconHit',
        'hit',
        {
            29196: (4, 100, -2),
            20269: (4, 100, 1, 5, 100, 1),
            20008: (4, 100, -1),
            20189: (4, 100, -1),
            25763: (1, 100, 1, 3, 100, 1),
            28310: (4, 100, -2),
        },
    ),
    7: ('iconHit', 'hit', {10036: ()}),
    28: ('iconHit', 'hit', {11000: (8,)}),
    34: ('iconHit', 'hit', {10020: (2,), 22193: (2,), 11274: (2,)}),
    45: ('iconHit', 'hit', {20029: (5,), 28313: (5,)}),
    49: ('iconHit', 'hit', {20059: (50,), 20834: (100,)}),
    51: ('iconHit', 'hit', {20096: (5,), 28313: (5,)}),
    55: ('iconHit', 'hit', {33206: (5,), 21699: (5,), 28709: (5,), 38509: (5,)}),
    56: ('iconHit', 'hit', {36596: (5,)}),
    59: ('iconHit', 'hit', {20264: (1, 2)}),
    74: ('iconHit', 'hit', {12905: ()}),
    105: ('iconHit', 'hit', {12116: (2,), 11957: (4,)}),
    111: ('iconHit', 'hit', {11977: ()}),
    112: ('iconHit', 'hit', {12009: ()}),
    120: ('iconHit', 'hit', {28438: (4,)}),
    121: ('iconHit', 'hit', {38509: (100,)}),
    134: ('iconHit', 'hit', {35746: (200, 1), 12545: (100, 1), 37666: (300, 2)}),
    154: ('iconHit', 'hit', {38593: (16, 1)}),
    159: ('iconHit', 'hit', {29435: (2, 100, 0)}),
    170: ('iconHit', 'hit', {21509: (8,)}),
    176: ('iconHit', 'hit', {23782: (50,)}),
    192: ('iconHit', 'hit', {33752: (10,)}),
    402: ('iconHit', 'hit', {13338: (50,), 14334: (50,), 31314: (300,)}),
    415: ('iconHit', 'hit', {37727: (200, 400)}),
    423: ('iconHit', 'hit', {36292: (), 36711: (), 37550: ()}),
    428: ('iconHit', 'hit', {34697: (300,), 32652: (50,)}),
    434: ('iconHit', 'hit', {30110: (50, 6), 19692: (60, 19)}),
    435: ('iconHit', 'hit', {21924: ()}),
    446: ('iconHit', 'hit', {31316: (), 27836: ()}),
    455: ('iconHit', 'hit', {13552: (1, 1), 37878: (1, 1)}),
    459: ('iconHit', 'hit', {34481: (20,), 35046: (20,)}),
    464: ('iconHit', 'hit', {28585: (40, 19)}),
    471: ('iconHit', 'hit', {32488: (2,), 34891: (2,)}),
    517: ('iconHit', 'hit', {34483: (50, 5, 5)}),
    528: ('iconHit', 'hit', {38326: (3,)}),
    538: ('iconHit', 'hit', {16862: (1, 0, 0, 0, 0, 0)}),
    546: ('iconHit', 'hit', {37112: (5, -1, -1, -1, -1, -2, 0)}),
    549: ('iconHit', 'hit', {34810: (2,), 37125: (1,), 29453: (3,)}),
    555: ('iconHit', 'hit', {33048: (2,), 38665: (3,)}),
    585: ('iconHit', 'hit', {24084: (0, 1, 0, 1, 2, 0)}),
    595: ('iconHit', 'hit', {24216: (50, 6, -2, 0, -2, 0, -2, -2)}),
    598: ('iconHit', 'hit', {33651: (100, 1), 32908: (50, 1), 34249: (40, 1)}),
    621: ('iconHit', 'hit', {16321: (5, -2)}),
    625: ('iconHit', 'hit', {23484: (-1, -1, -1, -1, -1, -1)}),
    629: ('iconHit', 'hit', {37428: (0, 2)}),
    631: ('iconHit', 'hit', {37727: (0, 100)}),
    680: ('iconHit', 'hit', {37262: (100, 15, 2)}),
    684: ('iconHit', 'hit', {31476: (400,), 36405: (450,)}),
    691: ('iconHit', 'hit', {31927: (8,), 36311: (15,)}),
    708: ('iconHit', 'hit', {34809: (150, 2)}),
    713: ('iconHit', 'hit', {36536: (30,), 38621: (30,)}),
    721: ('iconHit', 'hit', {32549: (1,), 37862: (2,)}),
    743: ('iconHit', 'hit', {18029: (1, 1)}),
    744: ('iconHit', 'hit', {36787: (300,)}),
    745: ('iconHit', 'hit', {32801: (-1, 0, -1, 0, 0, 0)}),
    776: ('iconHit', 'hit', {24319: (2, 2)}),
    789: ('iconHit', 'hit', {38658: (1,)}),
    815: ('iconHit', 'hit', {38623: (30,)}),
    819: ('iconHit', 'hit', {36952: (0, 50)}),
    825: ('iconHit', 'hit', {36623: (3,), 36624: (3,)}),
    827: ('iconHit', 'hit', {32320: (1, 1), 36535: (1, 1)}),
    841: ('iconHit', 'hit', {35063: (4,)}),
    846: ('iconHit', 'hit', {36310: (30, 2), 38534: (50, 1)}),
    848: ('iconHit', 'hit', {30895: (80,), 37363: (80,), 31791: (60,)}),
    912: ('iconHit', 'hit', {32546: (1,)}),
    929: ('iconHit', 'hit', {37385: (2,)}),
    932: ('iconHit', 'hit', {30620: (50,)}),
    939: ('iconHit', 'hit', {31886: (3,), 35989: (2,)}),
    940: ('iconHit', 'hit', {26900: (1, 1)}),
    941: ('iconHit', 'hit', {19613: (6,)}),
    947: ('iconHit', 'hit', {38130: (300, 3)}),
    990: ('iconHit', 'hit', {36059: (300,)}),
    996: ('iconHit', 'hit', {35988: (2, 30), 30840: (2, 30)}),
    997: ('iconHit', 'hit', {37729: (2, 2)}),
    8: ('iconHit', 'prepare', {10057: ()}),
    35: ('iconHit', 'prepare', {10032: (), 10997: (), 10930: (), 36384: (), 13100: (), 10179: ()}),
    61: ('iconHit', 'prepare', {33899: ()}),
    70: ('iconHit', 'prepare', {12646: (), 32287: ()}),
    102: ('iconHit', 'prepare', {11736: ()}),
    129: ('iconHit', 'prepare', {32098: (1,)}),
    188: ('iconHit', 'prepare', {34698: (), 34892: (), 35048: (), 37038: ()}),
    431: ('iconHit', 'prepare', {36821: (), 37527: ()}),
    500: ('iconHit', 'prepare', {14486: (50,)}),
    612: ('iconHit', 'prepare', {32541: (30, 3), 33649: (5, 5), 34893: (10, 3), 37664: (25, 4)}),
    750: ('iconInherent', 'prepare', {30749: (), 30666: ()}),
    758: ('iconHit', 'prepare', {38425: (2,)}),
    890: ('iconHit', 'prepare', {19285: (), 36300: ()}),
    1538: ('iconInherent', 'prepare', {37118: (0,), 33903: (), 37964: (), 37524: ()}),
    158: ('iconHit', 'verdict', {19793: (2, 100, 1)}),
    421: ('iconHit', 'verdict', {35021: ()}),
    644: ('iconHit', 'verdict', {30106: (3,)}),
    719: ('iconHit', 'verdict', {35680: (100, 2), 37524: (80, 23)}),
    739: ('iconHit', 'verdict', {35744: (100,)}),
    2166: ('iconHit', 'verdict', {37311: (1, 1), 37334: (1, 1)}),
    136: ('iconHit', 'missed', {22410: (4,)}),
    539: ('iconComp', ('priority', 'prepare'), {34694: (), 37963: (), 36704: ()}),
    714: ('iconHit', ('priority', 'hit'), {16961: (3,)}),
    185: ('iconHit', ('prepare', 'verdict', 'enemy_entry'), {38658: (8,)}),
    601: ('iconHit', ('verdict', 'enemy_entry'), {37168: (1, 1, 1, 1, 1, 1)}),
    910: ('iconHit', ('verdict', 'enemy_entry'), {33994: (2,), 32300: (2,)}),
    956: ('iconHit', ('verdict', 'used'), {32323: (300,), 36537: (300,)}),
    991: ('iconHit', 'verdict', {35711: (1, 100), 36667: (1, 100), 36820: (2, 70)}),
    618: ('iconHit', 'hit', {37325: (3, 300), 28148: (4, 300)}),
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


def vector(b, target, steps):
    """Batch equal changes, so a single weak immunity covers a full drop."""
    groups = {}
    for key, step in zip(STAGES, steps):
        if step:
            groups.setdefault(step, []).append(key)
    changed = False
    for step, group in groups.items():
        changed |= b.change(target, step, tuple(group))
    return changed


def priority(b, u, mid, eid, a):
    if b.enemy(u).up:
        return 1 if eid == 539 else a[0]
    return 0


def prepare(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 8:
        c.mercy = True
    elif eid == 35:
        # The coefficient per stage is provisional. Speed and accuracy never count.
        pair = ('spa', 'spd') if c.move.special else ('atk', 'def')
        n = sum(max(0, v.stage(k)) for k in pair)
        c.power += 20 * n
        return bool(n)
    elif eid in (61, 70):
        c.power = b.rng.randint(50, 150) if eid == 61 else b.rng.randint(150, 220)
    elif (
        (eid == 102 and '麻痹' in v.status)
        or (eid == 129 and male(b, v))
        or (eid == 431 and v.down)
        or (eid == 539 and v.up)
    ):
        c.power *= 2
    elif eid == 185:
        c.sleeping = '睡眠' in v.status
        return c.sleeping
    elif eid == 188 and v.status:
        c.power *= 2
        key = 'spd' if c.move.special else 'def'
        if v.stages[key] > 0:
            v.stages[key] = 0
    elif (eid == 500 and '害怕' in v.status) or (eid == 890 and u.up):
        c.multiplier *= 2
    elif eid == 612 and b.chance(a[0] / 100):
        c.hits = a[1]
    elif eid == 750 and c.first:
        c.uncapped = True
    elif eid == 758:
        from .soul_fire import burning

        if not (burning(b, u) or burning(b, v)):
            return False
        c.power *= a[0]
    elif eid == 1538:
        c.foe_offense = True
    else:
        return False
    return True


def _enemy(u, v):
    return effectiveness(v.element, u.element) > 1


def _retire(b, u, eid, a):
    if u.reserve or not u.hp:
        return False
    party = b.party[u.side]
    if eid == 59:
        party['后继双升'] = a
    elif eid == 435:
        party['后继首攻'] = True
    else:
        party['后继恢复'] = a
    b.sacrifice(u)
    return True


def hit(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 4:
        # 20269 and 25763 have a trailing triplet with no matching effect
        # description. Use only the declared stat, never infer a sixth boost.
        index, chance, step = a[:3]
        return b.chance(chance / 100) and b.change(u, step, (STAGES[index],))
    if eid == 7 and v.hp > u.hp:
        b.set_hp(v, u.hp, '体力调整', src=u, reason='同生共死')
        return True
    if eid == 28:
        return bool(b.damage(u, v, v.hp // a[0], '百分比'))
    if eid == 34 and c.id == 22193 and u.charges['符文替换']:
        from .trial_inscriptions import rune

        return rune(u)
    if eid in (34, 929):
        amount = u.temp['实受攻击伤害'] * a[0]
        if not amount:
            return False
        loss = b.damage(u, v, amount, '百分比', reflected=True, reason=c.move.name)
        if eid == 929:
            b.heal(u, loss)
        return bool(loss)
    if eid in (45, 51):
        stat = 'def' if eid == 45 else 'atk'
        u.give('同步能力' + stat, a[0], v.base[stat])
        return True
    if eid == 49:
        u.shield += a[0]
        return True
    if eid in (55, 56):
        old, other = u.element, v.element
        u.give('限时系别', a[0], other)
        if eid == 55:
            v.give('限时系别', a[0], old)
        return old != other
    if eid in (59, 435, 618):
        return _retire(b, u, eid, a)
    if eid in (74, 176, 549, 846):
        if eid == 74 and not b.chance(0.3) or eid in (176, 846) and not b.chance(a[0] / 100):
            return False
        default = ('中毒', '烧伤', '冻伤')
        pools = {
            74: default,
            176: default + ('麻痹', '害怕', '睡眠'),
            549: default + ('麻痹', '害怕', '疲惫'),
            846: control_names(b),
        }
        n = a[-1] if eid in (549, 846) else 1
        changed = False
        for name in oracle.draw(b, u, pools[eid], n):
            changed |= b.inflict(u, v, name)
        return changed
    if eid == 105 or (eid == 154 and status_name(a[0]) in v.status):
        return bool(b.heal(u, c.damage // a[-1]))
    if eid == 111:
        return bool(b.damage(u, v, 100, '固定'))
    if eid == 112 and not u.reserve:
        b.sacrifice(u)
        return bool(b.damage(u, v, min(max(0, v.hp - 1), b.rng.randint(250, 300)), '固定'))
    if eid == 120:
        target = v if b.chance(0.5) else u
        return bool(b.damage(u, target, target.hp // a[0], '百分比'))
    if eid == 121 and u.element == v.element:
        return b.inflict(u, v, '麻痹', chance=a[0] / 100)
    if eid == 134 and c.damage < a[0]:
        return bool(b.pp(u, a[1]))
    if eid == 159 and u.hp * a[0] < u.maxhp:
        return b.inflict(u, v, status_name(a[2]), chance=a[1] / 100)
    if eid == 170 and c.first:
        for label in ('免攻击', '免固定', '免百分比'):
            u.give(label, 1)
        b.heal(u, u.maxhp // a[0])
        return True
    if eid == 192:
        return bool(b.damage(u, v, v.hp * a[0] // 100, '百分比'))
    if (eid == 402 and not c.first) or (eid == 428 and _enemy(u, v)) or (eid == 744 and u.hp > v.hp):
        return bool(b.damage(u, v, a[0], '固定'))
    if eid == 415 and c.damage > a[0]:
        return bool(b.heal(u, a[1]))
    if eid == 423:
        return bool(b.damage(u, v, v.stat('def'), '固定'))
    if eid == 434 and u.up:
        return b.inflict(u, v, status_name(a[1]), chance=a[0] / 100)
    if eid == 446:
        return b.change(u, 1, b.rng.sample(STAGES, 3))
    if eid == 455:
        return bool(b.damage(u, v, (u.maxhp - u.hp) // a[0] * a[1], '固定'))
    if eid == 459:
        return bool(b.damage(u, v, v.stat('def') * a[0] // 100, '百分比'))
    if eid == 464 and _enemy(u, v):
        return b.inflict(u, v, '烧伤', chance=a[0] / 100)
    if (eid in (471, 528) and c.first) or (eid == 555 and c.crit):
        u.give('免弱化' if eid == 528 else '免异常', a[0])
        return True
    if eid == 517:
        p = a[0] + (u.maxhp - u.hp) * 100 // (u.maxhp * a[1]) * a[2]
        return b.inflict(u, v, '害怕', chance=min(100, p) / 100)
    if eid == 538 and b.clear_stages(v):
        return vector(b, u, a)
    if eid == 546 and status_name(a[0]) in v.status:
        return vector(b, v, a[1:])
    if eid == 585:
        return vector(b, u, a)
    if eid == 595:
        return b.inflict(u, v, status_name(a[1]), chance=a[0] / 100) or vector(b, v, a[2:])
    if eid == 598 and b.chance(a[0] / 100):
        return bool(b.pp(u, a[1]))
    if eid == 621 and b.clear_stages(v):
        return b.change(v, a[1], (STAGES[a[0]],))
    if eid in (625, 745):
        factor = 2 if (v.down if eid == 625 else v.status) else 1
        return vector(b, v, [x * factor for x in a])
    if eid in (629, 631, 827) and b.clear_stages(v):
        if eid == 827:
            u.give('必先', a[0], later=True)
            u.give('攻击伤害翻倍', a[1], later=True)
        elif eid == 629:
            u.give('先制', 1, a[1], later=True)
        else:
            u.give('增伤', 1, a[1] / 100, later=True)
        return True
    if eid == 680 and c.first:
        return b.inflict(u, v, status_name(a[1]), a[2], a[0] / 100)
    if eid == 684 and (u.down or v.down):
        b.damage(u, v, a[0], '固定')
        b.clear_stages(u, False)
        return True
    if eid == 691 and b.chance(a[0] / 100):
        return b.ko(u, v, instant=True)
    if eid == 708:
        return bool(b.heal(u, a[0] * (a[1] if u.low else 1)))
    if eid == 713:
        return bool(b.damage(u, v, sum(max(0, n) for n in u.stages.values()) * a[0], '固定'))
    if eid == 714:
        return b.clear_stages(v)
    if eid == 721 and not c.first:
        u.give('强制落空', a[0], later=True)
        return True
    if eid == 743 and b.reverse_up(v):
        u.give('先制', a[0], a[1], later=True)
        return True
    if eid == 776:
        u.give('攻击伤害翻倍', a[0], later=True)
        return True
    if eid == 789 and b.purge(v):
        v.give('受伤翻倍', a[0], later=True)
        return True
    if eid == 815 and not c.first:
        return bool(b.damage(u, v, u.hp * a[0] // 100, '百分比'))
    if eid == 819 and not u.temp['实受攻击伤害']:
        return bool(b.drain(u, v, u.stat(STAGES[a[0]]) * a[1] // 100))
    if eid == 825 and v.up:
        return bool(b.damage(u, v, v.maxhp // a[0], '百分比'))
    if eid == 841:
        b.damage(u, v, v.maxhp // a[0], '百分比')
        b.damage(u, u, u.maxhp // a[0], '百分比')
        return True
    if eid == 848:
        return bool(b.damage(u, v, v.down * a[0], '固定'))
    if eid == 912 and v.down:
        return bool(b.pp(v, -99, b.rng.sample(list(v.pp), a[0])))
    if eid == 932 and c.first:
        return bool(b.damage(u, v, u.stat('atk') * a[0] // 100, '百分比'))
    if eid == 939 and not c.first:
        return bool(b.drain(u, v, u.maxhp // a[0]))
    if eid == 940:
        result = b.change(u, a[0])
        if _sealed(b, v):
            result |= b.change(u, a[1], ('atk',))
        return result
    if eid == 941:
        return b.inflict(u, v, status_name(a[0]), chance=c.user_hp_at_use / c.user_maxhp_at_use)
    if eid == 947 and c.damage < a[0]:
        return bool(b.drain(u, v, v.maxhp // a[1]))
    if eid == 990 and b.purge(v):
        return bool(b.damage(u, v, a[0], '固定'))
    if eid == 996 and u.hp * a[0] > u.maxhp:
        return bool(b.damage(u, v, u.hp * a[1] // 100, '百分比'))
    if eid == 997 and u.hp * a[0] < u.maxhp:
        gain = b.heal(u, u.maxhp // a[1])
        return bool(gain and b.damage(u, v, gain, '百分比'))
    return False


def missed(b, u, v, sid, eid, a, c):
    return eid == 136 and sid == c.id and bool(b.heal(u, u.maxhp // a[0]))


def verdict(b, c, eid, a, ko):
    u, v = c.user, c.target
    if ko:
        if eid == 158 and b.chance(a[1] / 100):
            return b.change(u, a[2], (STAGES[a[0]],))
        if eid == 421:
            return b.steal(u, v)
        if eid == 2166:
            b.heal(u, u.maxhp // a[0])
            b.change(u, a[1])
            return True
        if eid in (601, 910) or (eid == 185 and getattr(c, 'sleeping', False)):
            u.charges[f'击败后继{eid}'] = c.id
            return True
    else:
        if eid == 644:
            return bool(b.damage(u, v, v.hp // a[0], '百分比'))
        if eid == 719:
            return b.inflict(u, v, status_name(a[1]), chance=a[0] / 100)
        if eid == 739 and b.chance(a[0] / 100):
            return bool(b.pp(v, -99))
        if eid == 956:
            u.give('天马附伤', 1, c.id, later=True)
            return True
        if eid == 991:
            v.charges['被闪避次数'], v.charges['被闪避概率'] = a
            return True
    return False


def used(b, u, v, sid, eid, a, c):
    if eid == 956 and u.value('天马附伤') == sid:
        return bool(b.damage(u, v, a[0] * (2 if _enemy(u, v) else 1), '固定'))
    return False


def enemy_entry(b, u, v, sid, eid, a):
    key = f'击败后继{eid}'
    if u.charges[key] != sid:
        return False
    del u.charges[key]
    if eid == 185:
        return b.inflict(u, v, status_name(a[0]))
    if eid == 601:
        return vector(b, v, [-n for n in a])
    if eid == 910:
        v.give('封属', a[0], missed_window=v.acted)
        return True
    return False
