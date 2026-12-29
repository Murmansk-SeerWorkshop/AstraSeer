"""Rule 11. Team counters, seals, and fifth-slot variants from the expanded roster."""

from .catalog import STAGES
from .soul_arrivals import carries
from .soul_turns import inscribe
from .terms import status_name
from .trial_classic import _enemy
from .trial_extra_i_common import active, acted, applied, key
from .trial_spans import _window

RULES = {
    1465: ('iconComp', ('prepare', 'hit'), {36058: (1,)}),
    1495: ('iconHit', 'hit', {35045: (100, 2)}),
    1569: ('iconHit', 'hit', {28304: (100, 4, 1, 4, 1)}),
    1739: ('iconHit', 'hit', {35442: (2, 2, 2, 3)}),
    1800: ('iconHit', ('hit', 'incoming_damage'), {27949: (10, 10, 50, 50)}),
    1810: ('iconInherent', 'priority', {35909: (), 36689: ()}),
    1844: ('iconHit', 'hit', {36059: (40,)}),
    1881: ('iconInherent', 'prepare', {36589: ()}),
    1924: ('iconHit', ('hit', 'used'), {28351: (4, 500)}),
    1972: ('iconHit', 'hit', {36690: (100,)}),
    1982: ('iconHit', 'prepare', {36588: ()}),
    1983: ('iconHit', ('hit', 'used'), {36589: (4, 320)}),
    2023: ('iconHit', 'prepare', {36668: (1, 3), 37528: (1, 5)}),
    2032: ('iconHit', 'hit', {28351: (1, 50)}),
    2042: ('iconHit', 'hit', {36759: (6, 1)}),
    2043: ('iconInherent', 'priority', {28390: ()}),
    2044: ('iconHit', 'hit', {28391: (1,)}),
    2045: ('iconHit', 'hit', {36761: (1, 1)}),
    2046: ('iconHit', 'hit', {36761: (1, 4)}),
    2047: ('iconHit', 'hit', {36762: (2,)}),
    2048: ('iconHit', 'hit', {36762: (300, 1, 4, 1)}),
    2049: ('iconHit', 'hit', {36762: (300, 300, 4)}),
    2051: ('iconInherent', 'missed', {28384: ()}),
    2138: ('iconHit', 'hit', {37239: ()}),
    2139: ('iconHit', ('prepare', 'hit'), {37240: (30,)}),
    2140: ('iconHit', 'hit', {37241: (25, 5, 1)}),
    2141: ('iconHit', 'verdict', {37241: ()}),
    2161: ('iconHit', ('hit', 'use'), {28818: (3, -1, -1, -1, 0, -1, 0, 1, 100)}),
    2189: ('iconHit', 'hit', {37526: (100, 22)}),
    2308: ('iconHit', 'hit', {37966: (1,)}),
    2463: ('iconInherent', ('enter', 'finish'), {38370: ()}),
    2566: ('iconHit', ('prepare', 'hit', 'verdict'), {38515: ()}),
    2622: ('iconHit', ('hit', 'use'), {29525: (3, 3, 1)}),
    2623: ('iconHit', ('hit', 'use'), {29525: (3, 4, 1)}),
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


def _fallen(b, u):
    return sum(not p.hp and not p.reserve for p in b.teams[u.side] if p is not u)


def _empty(b, v, n):
    valid = [mid for mid, pp in v.pp.items() if pp]
    return bool(b.pp(v, -99, b.rng.sample(valid, min(n, len(valid)))))


def priority(b, u, mid, eid, a):
    v = b.enemy(u)
    return int(v.memory['诡符'] >= 2) if eid == 2043 else 3 * int(_enemy(u, v))


def prepare(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 1465 and c.first:
        c.glyph_critical = b.chance(0.5)
        c.crit |= c.glyph_critical
    elif eid == 1881 and v.status:
        u.temp['视强化为弱化'] = c.id
    elif eid == 1982 and u.stages == v.stages:
        c.multiplier *= 2
    elif eid == 2023:
        total = sum(p.skills[mid].pp - pp for p in (u, v) for mid, pp in p.pp.items())
        c.multiplier *= 1 + max(0, total) // a[0] * a[1] / 100
    elif eid == 2139:
        c.multiplier *= 1 + min(5, u.memory['秽黯之根']) * a[0] / 100
    elif eid == 2566:
        # 35288's four clauses. Keep the original slot and PP, never execute twice.
        c.executor = u.temp.get('执行者免伤') == u.entries
        c.ignore_positive_defense = True
        if not c.first or c.executor:
            c.multiplier *= 2 + (0.5 if v.hp > u.hp or c.executor else 0)
    else:
        return False
    return True


def _blessings(b, c, a):
    from .soul_group_b_tail import release_blessings

    u, v = c.user, c.target
    released = release_blessings(b, c)
    if released is None:
        return False
    if not released:
        return b.purge(v) and bool(b.heal(u, u.maxhp // a[3]))
    if '贤之庇护' in released:
        v.give('属性命中失效', a[0], missed_window=acted(v))
    if '威之庇护' in released:
        v.give('攻击命中失效', a[1], missed_window=acted(v))
    if '霸之庇护' in released:
        _empty(b, v, a[2])
    return True


def _release(v, threshold):
    if v.memory['诡符'] >= threshold:
        v.memory.pop('诡符')
        return True
    return False


def _root(u):
    u.memory['秽黯之根'] = min(5, u.memory['秽黯之根'] + 1)
    return True


def hit(b, c, eid, a):
    u, v, sid = c.user, c.target, c.id
    if eid == 1465:
        return c.first and not getattr(c, 'glyph_critical', True) and b.change(v, -a[0])
    if eid == 1495:
        return b.reverse_up(v) and b.chance(a[0] / 100) and _empty(b, v, a[1])
    if eid == 1569:
        if applied(b, u, v, status_name(a[1]), a[0]):
            u.charges['下次攻击增伤'] = 100 * a[2]
        else:
            b.inflict(u, u, status_name(a[3]))
            u.charges['免攻'] += a[4]
        return True
    if eid == 1739:
        return _blessings(b, c, a)
    if eid == 1800:
        living = sum(p is not u and bool(p.hp) for p in b.teams[u.side])
        layers = u.charges['群芳加护']
        u.charges[key(sid, eid)] = min(100, living * a[0] + layers * a[1])
        amount = _fallen(b, u) * a[2] + layers * a[3]
        if amount:
            b.drain(u, v, amount)
        return bool(amount or u.charges[key(sid, eid)])
    if eid == 1844:
        return bool(b.damage(u, v, (v.maxhp - v.hp) * a[0] // 100, '百分比'))
    if eid in (1924, 1983, 2161, 2622, 2623):
        return _window(b, u, sid, eid, a[0])
    if eid == 1972:
        return bool(b.damage(u, v, _fallen(b, v) * a[0], '固定'))
    if eid == 2032:
        return b.change(u, a[0] * (1 + int(b.chance(min(1, _fallen(b, v) * a[1] / 100)))))
    if eid == 2042:
        had = any(e.removable and e.start <= v.turn < e.stop for e in v.effects.values())
        removed = b.purge(v)
        if not had:
            inscribe(v, a[1])
        if removed:
            b.inflict(u, v, status_name(a[0]))
        return removed or not had
    if eid == 2044:
        return not v.status and inscribe(v, a[0])
    if eid == 2045 and not c.crit:
        u.charges['诡魅先制'] = v.memory['诡符'] // a[0] * a[1]
        return bool(u.charges['诡魅先制'])
    if eid == 2046 and c.crit:
        return bool(b.heal(u, u.maxhp * (v.memory['诡符'] // a[0]) // a[1]))
    if eid == 2047 and b.steal(u, v):
        v.give('属性命中失效', a[0], missed_window=acted(v))
        return True
    if eid == 2048 and c.damage < a[0]:
        party = b.party[u.side]
        party['免异常次数'] = party.get('免异常次数', 0) + a[1] + a[3] * _release(v, a[2])
        return True
    if eid == 2049 and c.damage > a[0]:
        return bool(b.damage(u, v, a[1], '真实' if _release(v, a[2]) else '固定'))
    if eid == 2138:
        if v.memory['晦暗之因'] >= 5:
            v.memory.pop('晦暗之因')
            return _root(u)
        v.memory['晦暗之因'] = max(1, v.memory['晦暗之因'])
        return True
    if eid == 2139:
        return b.inflict(u, v, '诅咒' if v.memory['晦暗之因'] else '害怕')
    if eid == 2140:
        old = v.hp
        b.drain(u, v, v.maxhp * (a[0] + a[1] * min(5, v.memory['晦暗之因'])) // 100)
        if v.hp >= old:
            v.give('禁换', a[2], later=True)
        return True
    if eid == 2189 and sum(u.pp.values()) > sum(v.pp.values()):
        return applied(b, u, v, status_name(a[1]), a[0])
    if eid == 2308:
        return c.crit and _empty(b, v, a[0])
    if eid == 2566:
        if c.first or getattr(c, 'executor', False):
            u.give('弹控', 2)
        c.zero_loss = b.damage(u, v, v.maxhp // 3, '百分比')
        return True
    return False


def use(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 2161:
        if not b.change(v, -1, [k for k, n in zip(STAGES, a[1:7]) if n]):
            u.charges['下次攻击增伤'] = a[8]
        return True
    if eid == 2622 and c.move.attack:
        return b.change(v, -a[2])
    if eid == 2623 and not c.move.attack:
        return b.change(u, a[2])
    return False


def used(b, u, v, sid, eid, a, c):
    if not active(b, u, sid, eid):
        return False
    if eid == 1983:
        return bool(b.drain(u, v, a[1]))
    return bool(b.damage(u, v, b.heal(u, a[1]), '固定'))


def incoming_damage(b, u, v, sid, eid, a, kind, amount, c):
    if kind in ('固定', '百分比'):
        return amount * (100 - u.charges.pop(key(sid, eid), 0)) // 100
    return amount


def missed(b, u, v, sid, eid, a, c):
    if sid == c.id:
        u.memory['刻'] = v.memory['痕'] = 1
        return True


def verdict(b, c, eid, a, ko):
    if eid == 2141:
        return ko and c.target.memory['晦暗之因'] and _root(c.user)
    if (not ko or getattr(c, 'executor', False)) and getattr(c, 'zero_loss', 0):
        return bool(b.heal(c.user, c.zero_loss))
    return False


def initialize(b, u):
    if u.uid == 3791 and carries(u, 38370, 2463, ()):
        u.element = '暗影'
        b.party[1 - u.side]['缚神结界'] = 1
        u.memory['缚神'] = 1


def enter(b, u, v, sid, eid, a):
    if u.memory['缚神']:
        u.element = '暗影'
        return True


def finish(b, u, v, sid, eid, a):
    if u.soul == 1067 and u.memory['缚神'] and not u.temp['使用技能']:
        from .soul_turns import _priest, defeated_at

        _priest(b, u, v, True)
        _priest(b, u, v, False)
        defeated_at(b, u, v)
        return True


def convert(b, u, status):
    # 509. Only the roll against status resistance can trigger the field.
    # Declared immunities and the three damage resistances do not participate.
    if status == '诅咒' or not b.party[u.side].get('缚神结界'):
        return False
    values = {k: v for k, v in u.resist.items() if k not in ('固定', '百分比', '暴击') and v}
    if status not in values:
        return False
    top = max(values.values())
    protected = [k for k, n in values.items() if n == top]
    if len(protected) != 1:
        protected = []
    if status in protected:
        return False
    for k, n in values.items():
        if k not in protected:
            u.resist[k] = max(0, n - 10)
    return True
