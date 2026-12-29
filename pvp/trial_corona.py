"""Rule 11. Attack windows linked to equipped signatures, charges and team effects."""

from .oracle import draw
from .soul_arrivals import carries
from .soul_fire import matches_status
from .state import control_names
from .terms import status_name
from .trial_extra_i_common import active, applied, acted, key
from .trial_spans import _window


RULES = {
    1392: ('iconHit', 'hit', {32997: (), 37474: ()}),
    1393: (
        'iconHit',
        ('hit', 'use'),
        {32673: (3, 1, 1, 3), 32587: (3, 1, 1, 3), 27394: (3, 1, 1, 3), 28421: (3, 1, 1, 3)},
    ),
    1462: ('iconHit', ('hit', 'used'), {28363: (3, 200)}),
    1542: ('iconHit', 'hit', {33977: (30, 1)}),
    1543: ('iconHit', 'verdict', {33981: ()}),
    1544: ('iconInherent', 'priority', {27061: ()}),
    1545: ('iconHit', 'hit', {27061: (), 37861: ()}),
    1547: ('iconInherent', 'priority', {27062: ()}),
    1548: ('iconHit', ('verdict', 'incoming_damage'), {33983: (50,)}),
    1550: ('iconHit', 'hit', {33984: ()}),
    1612: ('iconHit', ('hit', 'after_damage'), {27296: (3, 300, 100, 23, 300)}),
    1804: ('iconHit', 'hit', {29020: (2,), 27971: (2,)}),
    1839: ('iconHit', ('hit', 'used', 'after_turn', 'after_ko'), {28381: (4, 2, 3), 28653: (4, 2, 3)}),
    1882: ('iconHit', 'hit', {29269: (1, 100, 37), 28699: (1, 100, 4), 28768: (1, 100, 23)}),
    1884: ('iconHit', ('hit', 'opponent_use'), {28166: (4, 2)}),
    1887: ('iconInherent', 'priority', {36295: ()}),
    1888: ('iconHit', 'hit', {28166: (1,), 28167: (1,)}),
    1889: ('iconHit', ('hit', 'invalid'), {28166: (100, 7, 200)}),
    1890: ('iconHit', ('hit', 'opponent_use', 'incoming_damage'), {28166: (4, 1, 100)}),
    1891: ('iconHit', 'hit', {28167: (1,)}),
    1893: ('iconInherent', 'prepare', {36301: ()}),
    1929: ('iconHit', 'hit', {36405: (100, 15, 1)}),
    1957: ('iconHit', 'hit', {36535: ()}),
    1958: ('iconHit', 'prepare', {36535: ()}),
    1975: ('iconHit', ('hit', 'on_attack'), {37463: (2, 100, 10, 20)}),
    2037: ('iconHit', 'hit', {36696: (24, 15, 24)}),
    2067: ('iconHit', ('hit', 'after_turn'), {37418: (3, 100, 3, 2)}),
    2072: ('iconInherent', ('priority', 'sure_hit'), {36842: (), 36846: (), 37247: ()}),
    2081: ('iconHit', 'hit', {37247: (1,)}),
    2146: ('iconHit', 'hit', {28674: (1, 50)}),
    2147: ('iconHit', 'hit', {37251: ()}),
    2177: ('iconHit', 'hit', {37334: ()}),
    2190: ('iconInherent', 'enter', {38064: (9,), 38186: (10,), 29245: (12,), 28764: (2,), 37429: (1,)}),
    2201: ('iconHit', 'hit', {37461: (60,)}),
    2202: ('iconComp', ('prepare', 'hit'), {37464: (3,)}),
    2243: ('iconHit', ('hit', 'lethal_damage'), {28906: ()}),
    2265: ('iconInherent', 'prepare', {37811: ()}),
    2266: ('iconHit', 'hit', {37810: (15,)}),
    2268: ('iconHit', 'prepare', {37809: (90, 50, 10)}),
    2273: ('iconComp', ('priority', 'hit'), {38273: (99, 30), 37860: (100, 10)}),
    2286: ('iconHit', 'hit', {29017: (2, 80)}),
    2287: ('iconHit', ('hit', 'used'), {29020: (4, 2)}),
    2304: ('iconInherent', 'invalid', {37929: ()}),
    2305: ('iconHit', 'hit', {37930: ()}),
    2313: ('iconHit', 'hit', {37989: (3,)}),
    2323: ('iconHit', 'hit', {38042: ()}),
    2393: ('iconHit', ('hit', 'use'), {29246: (3, 50)}),
    2408: ('iconHit', ('hit', 'lethal_damage'), {29270: ()}),
    2411: ('iconHit', 'verdict', {38274: ()}),
    2556: ('iconInherent', ('enter', 'turn_end'), {38525: ()}),
    2559: ('iconInherent', 'enter', {29446: ()}),
    2560: ('iconHit', ('hit', 'used'), {29446: (3, 100, 6, 3), 38597: (4, 100, 16, 3)}),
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


def _light(u):
    return sum(int('光' in m.element) - int('暗影' in m.element) for m in u.skills.values())


def stars(u):
    return u.memory['未来奇点'] + u.memory['未来链接']


def priority(b, u, mid, eid, a):
    if eid == 1544:
        return int(bool(b.effective_shield(b.enemy(u))))
    if eid == 1547:
        return u.memory['蓄力层'] // 3
    if eid == 1887:
        return int(stars(u) > 0)
    if eid == 2072:
        return int(bool(u.status))
    return 0


def sure_hit(b, u, mid, eid, a):
    return eid == 2072 and bool(u.status)


def prepare(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 1893:
        c.star_floor = (1, 1.25, 1.5, 2)[min(3, stars(u))]
    elif eid == 1958 and u.value('圣雷华冠'):
        c.multiplier *= 2
    elif eid == 2202 and _light(u) >= 0:
        c.crit = True
    elif eid == 2265:
        n = u.memory['寂杀之魄']
        if n:
            c.project_attack = True
        if n >= 2:
            c.ignore_shield = True
        if n >= 3:
            c.ice_pierce = True
    elif eid == 2268:
        extra = b.party[v.side].get('肃霜之禁', 0) // a[1] * a[2]
        c.hits = (a[0] + extra) * (1 + int(bool(u.up)))
    else:
        return False
    return True


def _burn_turns(u):
    return max(0, u.status.get('烧伤', 0) - u.turn)


def _world(b, u, v):
    # 2411 carries no arguments. Durations 2 and 3 are literal in the wording.
    a = (2, 3)
    mild = u.charges.pop('怀生菩怜态', 0)
    angry = u.charges.pop('拒赦怒威态', 0)
    if not (mild or angry):
        return False
    u.charges['百天浮世络'] = a[1]
    u.charges.pop('浮世络承伤', None)
    u.temp['浮世络入场前承伤'] = u.temp['受到伤害']
    for token in ('弹控', '免弱化'):
        u.give(token, a[1], removable=False)
    if mild:
        v.give('封属', a[0], missed_window=acted(v))
    if angry:
        v.give('封攻', a[0], missed_window=acted(v))
    b.party[v.side]['浮世入场'] = ['疲惫'] * int(bool(mild)) + ['害怕'] * int(bool(angry))
    return True


def hit(b, c, eid, a):
    u, v, sid = c.user, c.target, c.id
    party = b.party[u.side]
    if eid == 1392 and b.clear_stages(u, False):
        b.purge(v)
        return True
    if eid in (1393, 1462, 1839, 2287, 2393, 2560):
        return _window(b, u, sid, eid, a[0])
    if eid in (1612, 1884, 1890, 1975):
        if eid == 1975:
            u.give('闪避攻击', a[0], a[1] / 100, missed_window=acted(v))
        return _window(b, u, sid, eid, a[0], missed=acted(v))
    if eid == 1542:
        if not v.up:
            return b.change(v, -a[1])
        return b.steal(u, v) and applied(b, u, v, status_name(a[0]))
    if eid == 1545:
        n = b.consume_shield(v)
        if n:
            u.shield += n
        return bool(n)
    if eid == 1550:
        n = min(max(0, u.hp - 1), u.maxhp // 2)
        if u.memory['蓄力层'] < 8:
            b.set_hp(u, u.hp - n, '消耗')
        return bool(b.damage(u, v, n * 2 // 3, '真实'))
    if eid == 1804:
        u.charges['视强化为弱化'] = a[0]
        return True
    if eid == 1882:
        party['承接抵挡'] = a
        return True
    if eid == 1888:
        u.memory['未来奇点'] = min(3, u.memory['未来奇点'] + a[0])
        return True
    if eid == 1889:
        return applied(b, u, v, status_name(a[1]), a[0]) or bool(b.damage(u, v, a[2], '真实'))
    if eid == 1891:
        return b.change(u, a[0] * (1 + int(bool(v.memory['解析技能']))))
    if eid == 1929:
        if not applied(b, u, v, status_name(a[1]), a[0]):
            pool = tuple(dict.fromkeys((*control_names(b), '中毒', '烧伤', '冻伤', '诅咒', '失明', '混乱')))
            for name in draw(b, u, pool, a[2]):
                applied(b, u, v, name)
        return True
    if eid == 1957 and u.value('圣辉之羽'):
        return bool(b.heal(u, u.maxhp))
    if eid == 2037:
        total = sum(abs(n) for p in (u, v) for n in p.stages.values())
        if total <= a[0]:
            return bool(b.damage(u, v, (a[0] - total) * a[1], '真实'))
        if u.value('谧夜之幕'):
            v.give('禁粉伤', 3, missed_window=acted(v))
        else:
            u.give('谧夜之幕', 3)
        return True
    if eid == 2067:
        u.give('闪避攻击', a[0], a[1] / 100, missed_window=acted(v))
        return _window(b, u, sid, eid, a[0], missed=acted(v))
    if eid == 2081 and not v.status:
        return bool(b.pp(v, -99, b.rng.sample(list(v.pp), a[0])))
    if eid == 2146:
        ours, theirs = _burn_turns(u), _burn_turns(v)
        if ours and b.cleanse(u, ('烧伤',)):
            party['佑灵灼火'] = min(7, party.get('佑灵灼火', 0) + ours * a[0])
        if theirs and b.cleanse(v, ('烧伤',)):
            u.give('增伤', 1, theirs * a[1] / 100, later=True)
        return bool(ours or theirs)
    if eid == 2147:
        n = party.pop('佑灵灼火', 0)
        for _ in range(n):
            if not u.hp or not v.hp:
                break
            if matches_status(b, v, '烧伤'):
                b.damage(u, v, v.maxhp // 8, '百分比', reason='烧伤')
            else:
                b.drain(u, v, v.maxhp // 8)
        return bool(n)
    if eid == 2177:
        u.charges['无尽八荒'] = 2 if u.charges['无尽八荒'] else 1
        return True
    if eid == 2201:
        light = _light(u)
        return light != 0 and applied(b, u, v, '疲惫' if light > 0 else '害怕', a[0])
    if eid == 2202 and _light(u) <= 0:
        return bool(b.drain(u, v, v.maxhp // 3))
    if eid == 2243 and c.first:
        u.charges['下次重生'] = 1
        return True
    if eid == 2266:
        side = b.party[v.side]
        side['肃霜之禁'] = min(200, side.get('肃霜之禁', 0) + u.stat('atk') * a[0] // 100)
        return True
    if eid == 2273 and v.temp['选择编号'] in v.skills and v.skills[v.temp['选择编号']].attack:
        return applied(b, u, v, status_name(a[1]), a[0])
    if eid == 2286:
        v.charges['消强扣限'], v.charges['消强幅度'] = a
        return True
    if eid == 2305 and not any(team.get('花亡') for team in b.party):
        if party.get('希望之花已摧毁'):
            u.memory['魔王咒怨'] = 10
        elif '希望之花' in party:
            party['危机感'] = party.get('危机感', 1) + 1
            b.sacrifice(u)
        else:
            return False
        party['花亡'] = 1
        return True
    if eid == 2313 and not c.broke_guard:
        return bool(b.drain(u, v, v.maxhp // a[0]))
    if eid == 2323:
        u.charges['灼阳之焰'] = 1
        return True
    if eid == 2408:
        if u.charges['怀生菩怜态']:
            u.charges['妙时保命'] = 1
        if u.charges['拒赦怒威态']:
            u.give('先制', 1, later=True)
        return bool(u.charges['怀生菩怜态'] or u.charges['拒赦怒威态'])
    return False


def invalid(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 1889:
        applied(b, u, v, status_name(a[1]), a[0])
        b.damage(u, v, a[2] * 2, '真实')
        return True
    if eid == 2304:
        b.purge(v)
        pool = tuple(control_names(b))
        for name in draw(b, u, pool, min(len(pool), b.party[u.side].get('危机感', 1))):
            if not applied(b, u, v, name):
                v.give('封属', 1, missed_window=acted(v))
                u.give('琉梦弹控', 1, removable=False)
                u.temp['琉梦登场'] = u.entries
        return True
    return False


def verdict(b, c, eid, a, ko):
    u, v = c.user, c.target
    if eid == 1543 and ko:
        u.temp['免扣蓄力'] = 1
        return True
    if eid == 1548 and not ko:
        return _window(b, u, c.id, eid, 1, later=True)
    if eid == 2411 and not ko:
        return _world(b, u, v)
    return False


def incoming_damage(b, u, v, sid, eid, a, kind, amount, c):
    if eid == 1548 and active(b, u, sid, eid):
        return amount * (100 - a[0]) // 100
    if eid == 1890 and kind in ('固定', '百分比') and u.spend(key(sid, eid)):
        return 0
    return amount


def lethal_damage(b, u, v, sid, eid, a, kind, amount, c):
    if eid == 2408 and u.spend('妙时保命'):
        return u.hp - 1
    if eid == 2243 and u.spend('下次重生'):
        b.set_hp(u, u.maxhp, '体力调整', reason='重生')
        b.cleanse(u)
        b.pp(u, 99)
        return 0
    return amount


def after_damage(b, u, v, sid, eid, a, kind, loss, c, reflected):
    if loss < a[1] and active(b, u, sid, eid):
        return applied(b, u, v, status_name(a[3]), a[2]) or bool(b.damage(u, v, a[4], '固定'))


def use(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 1393:
        return b.change(v, -a[1], ('def', 'spe')) or bool(b.damage(u, v, v.maxhp // a[3], '百分比'))
    if eid == 2393 and c.move.attack:
        count = sum(
            bool(p.value(token) or p.charges[token])
            for p in (u, v)
            for token in ('封属', '技能无效', '崩溃封属')
        )
        c.multiplier *= 1 + count * a[1] / 100
        return bool(count)


def used(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 1462:
        return bool(b.damage(u, v, a[1] * (1 + int(not u.up)), '固定'))
    if eid == 1839:
        return bool(b.heal(u, u.maxhp // a[1]))
    if eid == 2287:
        amount = u.maxhp // a[1]
        overflow = max(0, amount - (u.maxhp - u.hp))
        gain = b.heal(u, amount)
        u.shield += overflow
        if gain:
            b.damage(u, v, gain, '百分比')
        return bool(gain or overflow)
    if eid == 2560:
        return applied(b, u, v, status_name(a[2]), a[1]) or bool(b.heal(u, u.maxhp // a[3]))


def opponent_use(b, u, v, sid, eid, a, c):
    if active(b, u, sid, eid):
        if eid == 1884 and c.move.attack:
            return bool(b.pp(v, -a[1]))
        if eid == 1890 and not c.move.attack:
            u.charges[key(sid, eid)] = a[1]
            return True
    return False


def on_attack(b, u, v, sid, eid, a, c):
    if eid == 1975 and active(b, u, sid, eid):
        return applied(b, u, v, draw(b, u, ('混乱', '失明'), 1)[0])


def after_turn(b, u, v, sid, eid, a):
    token = key(sid, eid)
    if eid == 1839 and u.due_value(token) and v.hp and not u.temp['击败对手']:
        return bool(b.drain(u, v, v.maxhp // a[2]))
    if eid == 2067 and token in u._expired:
        b.pp(u, a[2])
        b.heal(u, u.maxhp // a[3])
        return True
    return False


def after_ko(b, u, v, sid, eid, a, c):
    u.temp['击败对手'] = 1


def enter(b, u, v, sid, eid, a):
    if eid == 2190:
        if sid == 29245:
            u.charges['万魔专属'] = 1
        elif sid == 38186:
            u.charges['飞镰专属'] = 1
        return True
    if eid == 2559:
        u.element = '战斗'
        return True
    if eid == 2556:
        b.party[u.side]['奥斯卡失效'] = 0
        return True
    return False


def side_start(b, u):
    if carries(u, 38525, 2556, ()):
        b.party[u.side]['奥斯卡失效'] = 0
    if carries(u, 29446, 2559, ()):
        b.party[u.side]['混沌魔眼'] = 1
        u.memory['魔眼免咒'] = 1


def oscar(b, u):
    party = b.party[u.side]
    if '奥斯卡失效' not in party or not u.hp or u.temp['加护结算']:
        return False
    u.temp['加护结算'] = 1
    own = u.uid == 3425
    count = 0
    for i, names in enumerate((('烧伤', '焚烬'), ('冻伤', '冰封'), ('混乱', '麻痹'))):
        if party['奥斯卡失效'] & (1 << i):
            continue
        if b.cleanse(u, names):
            count += 1
            if not own:
                party['奥斯卡失效'] |= 1 << i
    if own and count:
        u.give('加护先制', 1, count, later=True, removable=False)
    return bool(count)


def turn_end(b, u, v, sid, eid, a):
    return oscar(b, u)


def remove_cap(b, u):
    if u.spend('消强扣限'):
        b.limit_hp(u, max(1, u.maxhp - u.charges['消强幅度']), src=b.enemy(u), reason='辛')


def recipient(b, u, team):
    for status in team.pop('浮世入场', ()):
        b.inflict(b.enemy(u), u, status)
    if grant := team.pop('承接抵挡', None):
        u.charges['免攻'] += grant[0]
        b.inflict(u, b.enemy(u), status_name(grant[2]), chance=grant[1] / 100)
