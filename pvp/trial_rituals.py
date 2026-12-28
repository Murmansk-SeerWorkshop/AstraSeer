"""Rule 11. Initiative lottery, sacrifices, skill locking and maturing seeds."""

from .state import CONTROL

RULES = {
    482: ('iconInherent', 'priority', {34595: (40, 1), 32786: (40, 1), 33076: (25, 1), 34808: (30, 1)}),
    712: ('iconHit', 'hit', {28582: (3, 1, 0, 1, 0, 0, 0)}),
    1345: ('iconHit', 'hit', {37317: (100, 1, 2)}),
    1412: ('iconInherent', 'priority', {32672: ()}),
    1413: ('iconInherent', 'prepare', {36687: (50, 1, 3)}),
    1416: ('iconHit', 'hit', {38490: (2, 2, 100)}),
    1429: ('iconInherent', 'prepare', {35741: (50, 22)}),
    1444: ('iconHit', 'prepare', {36855: (), 37355: ()}),
    1493: ('iconHit', 'hit', {33652: ()}),
    1501: ('iconHit', 'hit', {33695: ()}),
    1502: ('iconInherent', 'priority', {26921: ()}),
    1503: ('iconHit', 'hit', {33696: ()}),
    1505: ('iconHit', 'hit', {33698: ()}),
    1509: ('iconHit', ('hit', 'invalid'), {37345: (1, 1)}),
    1516: ('iconHit', 'hit', {33806: ()}),
    1518: ('iconHit', 'hit', {26976: (80,)}),
    1546: ('iconHit', 'prepare', {33982: (1, 30, 10)}),
    1551: ('iconHit', 'hit', {33993: (30, 30)}),
    1577: ('iconHit', 'prepare', {36709: (1, 10, 20, 10, 30)}),
    1634: ('iconInherent', 'priority', {35610: (), 36544: ()}),
    1698: ('iconHit', 'hit', {35181: (100, 15, 2, 3)}),
    1896: ('iconHit', 'hit', {36302: ()}),
    2128: ('iconHit', 'hit', {37432: (2, 50)}),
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


def draw_priority(b, u, mid):
    # Pure menu previews must not advance the deterministic replay stream.
    if not u.trial_only or mid not in RULES[482][2] or mid not in u.skills:
        return
    from .trial_effects import has

    key = f'先制抽签{mid}'
    if key not in u.temp and has(mid, 482, rules_version=b.rules_version):
        probability, delta = RULES[482][2][mid]
        u.temp[key] = int(b.chance(probability / 100)) * delta


def priority(b, u, mid, eid, a):
    if eid == 482:
        return u.temp[f'先制抽签{mid}']
    if eid == 1502:
        return int('黑暗之种' in b.enemy(u).memory)
    # Forced first actions change order only, never their numerical rank.
    return 0


def prepare(b, c, eid, a):
    u, v = c.user, c.target
    if eid in (1413, 1429):
        # Reuse the roll from the veto window, including forced criticals.
        if not c.checked_crit:
            from .attack_rules import crit_rate

            c.checked_crit = True
            c.crit = (
                c.crit
                or bool(u.value('必暴') or u.value('觉醒') or u.value('冰呪'))
                or b.party[u.side].get('辛之印记', 0) >= b.turn
                or b.chance(crit_rate(c), cast=c, check='crit')
            )
        if not c.crit:
            if eid == 1413:
                u.give('先制', a[1], a[2], later=True)
            else:
                b.inflict(u, v, '焚烬', chance=0.5)
    elif eid == 1444:
        c.power = c.power * (2 * u.maxhp - u.hp) // u.maxhp
    elif eid == 1546:
        c.hits = b.rng.randint(a[0], a[1] + a[2] * u.memory['蓄力层'])
    elif eid == 1577:
        cap = a[4] if u.pp.get(c.id, 0) < a[3] else a[2]
        c.hits = b.rng.randint(a[1], cap)
    return True


def receive(b, u):
    side = b.party[u.side]
    dodge = side.pop('守则闪避', None)
    if dodge:
        duration, percent = dodge
        u.give('闪避攻击', duration, percent / 100)
    if side.pop('子时庇护', 0):
        u.give('免异常', 5 if u.uid == 3866 else 3)


def grow(b, u):
    # Glossary 116 explicitly starts at 0 and matures at 5. The concise skill
    # text says four turns. Do not refresh growth on a second application.
    if '黑暗之种' not in u.memory or not u.hp:
        return
    if u.memory['黑暗之种'] >= 5:
        b.pp(u, -1)
        return
    slots = [mid for mid, n in u.pp.items() if n]
    if slots:
        b.pp(u, -1, [b.rng.choice(slots)])
    u.memory['黑暗之种'] += 1


def analyze(b, u, v, mid):
    if mid not in v.skills:
        return False
    previous = u.charges['解析槽']
    if previous:
        b.teams[v.side][previous - 1].memory.pop('解析技能', None)
    v.memory['解析技能'] = mid
    u.charges['解析槽'] = v.slot + 1
    u.charges['解析类型'] = 1 if v.skills[mid].attack else 2
    return True


def hit(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 712:
        v.give('双攻归零', a[0], missed_window=v.acted)
    elif eid in (1345, 1416, 1493, 1518, 1698):
        if eid == 1345:
            if not b.inflict(u, v, b.rng.choice(CONTROL), chance=a[0] / 100):
                b.damage(u, v, v.maxhp * a[1] // a[2], '百分比')
        elif eid == 1416:
            b.party[u.side]['守则闪避'] = a[1:]
            b.damage(u, v, u.maxhp // a[0], '百分比')
        elif eid == 1493:
            b.party[u.side]['子时庇护'] = 1
        elif eid == 1518:
            b.limit_hp(v, max(1, v.maxhp - a[0]), src=u, reason='汲存八荒')
        elif not b.inflict(u, v, '冰封', chance=a[0] / 100):
            b.damage(u, v, u.maxhp // a[2], '百分比')
            v.give('禁疗', a[3], missed_window=v.acted)
        if u.hp:
            b.sacrifice(u)
    elif eid == 1501:
        v.memory.setdefault('黑暗之种', 0)
    elif eid == 1503:
        if v.memory.pop('黑暗之种', None) is None:
            return False
        b.damage(u, v, b.rng.randint(1, 500), '固定')
    elif eid == 1505:
        if '黑暗之种' not in v.memory:
            return False
        b.damage(u, v, 400 if v.memory['黑暗之种'] >= 5 else 200, '固定')
    elif eid == 1509:
        b.change(v, -a[0])
        ids = [mid for mid, n in v.pp.items() if n]
        b.pp(v, -99, b.rng.sample(ids, min(len(ids), a[1])))
    elif eid == 1516:
        u.give('八荒之力', 3, later=True)
    elif eid == 1551:
        own, foe = (b.chance(p / 100) for p in a)
        if not own and not foe:
            b.heal(u, u.maxhp, skill=True)
        if own:
            b.pp(v, -99)
            b.sacrifice(u)
        if foe:
            b.pp(u, -99)
            b.set_hp(v, 0, '消耗', src=u, reason='王·万雷禁法')
            b.blessing(v)
    elif eid == 1896:
        mid = v.memory['解析技能']
        if mid in v.skills:
            return bool(b.pp(v, -99, [mid]))
        return analyze(b, u, v, v.temp['选择编号'])
    elif eid == 2128:
        if v.status:
            return False
        v.give('受疗降低', a[0], a[1], missed_window=v.acted)
    else:
        return False
    return True


def invalid(b, c, eid, a):
    b.change(c.target, -a[0])
    c.target.charges['三倍耗气'] = 3
    b.sacrifice(c.user)
    return True
