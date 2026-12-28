"""Rule 11. Effects that depend on a particular layer, entry or attack slot."""

from . import relics
from .soul_group_b_late import _tether
from .soul_group_c_early import _ghost

RULES = {
    2526: ('iconInherent', ('enter', 'action_end'), {38455: ()}),
    2284: ('iconHit', ('hit', 'action_end'), {29011: (2, 250)}),
    2079: ('iconComp', ('priority', 'prepare'), {37087: (), 36878: ()}),
    2107: ('iconHit', 'hit', {28584: (200,)}),
    2108: ('iconHit', ('hit', 'verdict'), {37088: (40, 1)}),
    2396: ('iconInherent', ('used', 'damage_bonus'), {38249: ()}),
    2397: ('iconHit', 'verdict', {38249: ()}),
    2398: ('iconHit', 'hit', {29253: (1, 3)}),
    2399: ('iconHit', 'hit', {38248: ()}),
    2401: ('iconComp', ('prepare', 'hit'), {38248: ()}),
    2481: ('iconHit', ('hit', 'enemy_entry'), {38409: ()}),
    2469: ('iconHit', 'hit', {38384: ()}),
    2473: ('iconHit', 'hit', {38382: ()}),
    1296: ('iconHit', ('hit', 'on_attack'), {32662: (2, 100), 37119: (5, 100)}),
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


def vanished(b):
    return sum(bool(m.memory['消逝']) for team in b.teams for m in team)


def priority(b, u, mid, eid, args):
    return int(eid == 2079 and b.effective_shield(b.enemy(u)) > 0)


def prepare(b, c, eid, args):
    if eid == 2079 and b.effective_shield(c.target):
        c.ignore_shield = True
        return True
    if eid == 2401:
        count = vanished(b)
        if count:
            c.multiplier *= 1 + 0.3 * count
            return True
    return False


def damage_bonus(b, u, v, sid, eid, args, c):
    return 0.3 * u.charges['天衍星霜'] if eid == 2396 else 0


def used(b, u, v, sid, eid, args, c):
    if eid == 2396 and c.id == sid:
        u.charges['天衍星霜'] = min(4, u.charges['天衍星霜'] + 1)
        return True
    return False


def _sealed(b, p):
    return (
        p.value('封属')
        or p.value('技能无效')
        or p.charges['崩溃封属']
        or p.charges['封属']
        or p.charges['技能无效']
        or b.party[p.side].get('全队封属截止', 0) >= b.turn
    )


def _all_fallen(b, u):
    return [p for p in b.members(u.side) if p is not u and not p.hp and p.out and not p.reserve]


def _consume(b, u):
    count = 0
    for name, effect in zip('魑魅魍魉', ('鬼祰·魑', '免攻击', '鬼祰·魍', '穿限')):
        key = '鬼祰持有' + name
        if not u.value(key):
            continue
        count += 1
        u.effects.pop(key)
        # Other sources of an attack guard or cap bypass survive spending this ghost.
        previous = u.marks.pop('鬼祰原效' + name, None)
        current = u.effects.get(effect)
        if current and current.stop <= u.turn + 2:
            u.effects.pop(effect)
        if previous and previous[1] > u.turn:
            start, stop, value, removable = previous
            u.give(effect, stop - u.turn, value, removable=removable)
            u.effects[effect].start = start
    if count:
        b.heal(u, u.maxhp * count // 4)
        b.pp(u, count)
        if count == 4:
            for party in b.party:
                party['四杀鬼囹'] = b.turn + 3
            b.note(u, '四杀鬼囹 4 回合')
    return bool(count)


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2284:
        return relics.strip(b, u, v, *args)
    if eid == 2107:
        if u.memory['命起']:
            u.memory['命起'] -= 1
            u.memory['魂落'] += 1
        if u.memory['魂落'] > u.memory['命起']:
            fallen = _all_fallen(b, v)
            for p in fallen:
                p.memory['消逝'] = 1
                p.maxhp = 0
                b.note(p, '魂殒若梦·消逝')
            if not fallen:
                b.element_damage(u, v, args[0], '轮回')
        return True
    if eid == 2108:
        u.memory['命起'], u.memory['魂落'] = u.memory['魂落'], u.memory['命起']
        c.nest_layers = u.memory['命起'], u.memory['魂落']
        return True
    if eid == 2398:
        b.change(u, args[0])
        if not u.status:
            _tether(b, u, v, 1)
        elif (p := b.previous_member(u.side)) and p.hp:
            b.heal(p, u.maxhp // args[1])
        return True
    if eid == 2399 and (_sealed(b, u) or _sealed(b, v)):
        if '衰弱' in v.status:
            v.status['衰弱'] = v.turn + 1 + u.memory['旧日之晷']
        elif not v.status:
            _tether(b, u, v, 1)
        else:
            return False
        return True
    if eid == 2401:
        count = vanished(b)
        return bool(count and b.drain(u, v, v.maxhp * count // 10))
    if eid == 2481:
        u.charges['焚罡九虺'] = 1
        return True
    if eid == 2473 and not u.charges['百罗新鬼']:
        available = [k for k in '魑魅魍魉' if not u.value('鬼祰持有' + k)]
        n = min(len(available), len(_all_fallen(b, u)))
        if n:
            u.charges['百罗新鬼'] = 1
            for name in b.rng.sample(available, n):
                _ghost(b, u, name)
            return True
    if eid == 2469:
        return _consume(b, u)
    if eid == 1296:
        u.give('自然庇佑', args[0], c.id, missed_window=v.acted)
        return True
    return False


def verdict(b, c, eid, args, ko):
    u, v = c.user, c.target
    if eid == 2108 and not ko and hasattr(c, 'nest_layers'):
        up, down = c.nest_layers
        u.charges['命起蓄力'] = up * args[0]
        u.charges['魂落先制'] = down * args[1]
        return True
    if eid == 2397 and ko:
        count = v.charges.pop('宙变之殢', 0)
        names = ('星赐', '星哲', '星赎')
        options = [name for name in names if name not in u.status]
        for _ in range(count):
            name = b.rng.choice(options or names)
            if name in options:
                options.remove(name)
            if name in u.status:
                u.status[name] += 1
            else:
                b.inflict(u, u, name)
        return bool(count)
    return False


def knockout(u):
    if u.spend('焚罡九虺'):
        u.charges['焚罡继承'] = min(3, u.charges['九劫之痕'], u.charges['百炼之炎'])


def enemy_entry(b, u, v, sid, eid, args):
    if eid == 2481 and (n := u.charges.pop('焚罡继承', 0)):
        for status in ('束缚', '麻痹', '焚烬')[:n]:
            b.inflict(u, v, status)
        b.drain(u, v, v.maxhp * n // 10)
        return True
    return False


def enter(b, u, v, sid, eid, args):
    return eid == 2526 and relics.enter(b, u)


def action_end(b, u, v, sid, eid, args):
    if eid == 2526:
        return relics.consume(b, u, v)
    if eid == 2284:
        return relics.extra(b, u, v)
    return False


def on_attack(b, u, v, sid, eid, args, c):
    if eid == 1296 and u.value('自然庇佑') == sid and b.chance(args[1] / 100):
        # Provisional split. The public table gives the proc, not the recovery roll.
        roll = b.rng.random()
        return bool(b.heal(u, 200 if roll < 0.5 else 300 if roll < 0.8 else 400))
    return False
