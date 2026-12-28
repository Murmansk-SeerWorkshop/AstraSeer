"""Rule 11. Previous-turn facts never read the current bucket."""

from .catalog import effectiveness
from .terms import status_name
from .trial_hunts import siphon

RULES = {
    2344: ('iconHit', ('hit', 'leave'), {38087: ()}),
    2488: ('iconInherent', ('priority', 'prepare'), {38420: ()}),
    2489: ('iconInherent', 'priority', {29371: ()}),
    2490: ('iconInherent', ('priority', 'prepare'), {38421: ()}),
    2491: ('iconInherent', ('priority', 'prepare'), {38422: ()}),
    2493: ('iconHit', 'hit', {38422: (4, 1, 17, 1, 1, 1, 1)}),
    2494: ('iconHit', 'hit', {29371: (170, 9, 260, 1)}),
    2497: ('iconHit', 'hit', {29371: ()}),
    2562: ('iconHit', 'hit', {29448: (39,)}),
    2635: ('iconInherent', 'prepare', {38676: ()}),
    2639: ('iconHit', 'prepare', {38678: ()}),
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


# Glossary 190. SP is not interchangeable with the named original form.
TEMPLE = frozenset((2607, 2873, 2987, 3291, 3311, 3404, 3512, 3550, 3661, 3788, 3888, 4069, 4677, 4682))


def _last(b, store, name):
    return b.turn > 1 and store.get(name + str((b.turn - 1) % 2), 0) == b.turn - 1


def stamp(b, store, name):
    store[name + str(b.turn % 2)] = b.turn


def last_loss(b, src, dst, kind, cast):
    if kind == '真实' and dst is b.front(dst.side):
        stamp(b, b.party[dst.side], '真伤回合')
    if kind == '攻击' and dst.uid == 4000:
        stamp(b, dst.memory, '红伤回合')
        attack = getattr(cast, 'applied_attack', None)
        if attack is None:
            attack = src.stat('spa' if cast and cast.move.special else 'atk')
        dst.memory['红伤攻击' + str(b.turn % 2)] = attack


def deity(b, u, v, eid):
    if eid == 2488:
        return any(_last(b, p, '真伤回合') for p in b.party)
    if eid == 2489:
        return bool(u.status or v.status)
    if eid == 2490:
        return 38421 in u.skills and effectiveness(u.skills[38421].element, v.element) < 1
    return _last(b, u.memory, '清气回合')


def priority(b, u, mid, eid, a):
    return 3 if deity(b, u, b.enemy(u), eid) else 0


def prepare(b, c, eid, a):
    if eid == 2635:
        c.cancel_crit = True
    elif eid == 2639:
        c.bell_attack = True
    elif deity(b, c.user, c.target, eid):
        c.deity = True


def cancel_crit(b, c):
    if c.crit:
        c.crit = False
        c.user.charges['斥空必暴'] = 1
        if getattr(c, '_rage_source', False):
            c.bolt_rider = True


def end_attack(b, c):
    u, v = c.user, c.target
    if getattr(c, 'bolt_rider', False):
        b.damage(u, v, v.maxhp * 3 // 10, '百分比')
    if (
        getattr(c, 'bell_attack', False)
        and getattr(c, '_rage_source', False)
        and c.crit
        and not u.charges['天殛九陨']
        and c.damage
    ):
        u.charges['天殛九陨'] = 1
        n = max(1, getattr(c, '_rage_count', 1))
        amount = c.damage // 5
        for i in range(n):
            if v.hp:
                b.damage(u, v, amount, '百分比', reason='天殛九陨')
            else:
                old = b.party[v.side].get('天殛余罚', ())
                b.party[v.side]['天殛余罚'] = old + ((b.turn, amount),)


def delayed(b, u):
    team = b.party[u.side]
    for turn, n in team.pop('天殛余罚', ()):
        if turn >= b.turn or not u.hp:
            team['天殛余罚'] = team.get('天殛余罚', ()) + ((turn, n),)
        else:
            b.damage(b.enemy(u), u, n, '百分比', reason='天殛余罚')


def hit(b, c, eid, a):
    u, v = c.user, c.target
    if eid == 2344:
        if not u.hp or u.reserve:
            return False
        u.charges['圣殿告别'] = 1
        b.sacrifice(u)
    elif eid == 2493:
        restored = max(0, b.pp(u, a[0]))
        priority = max(0, u.temp['本招先制'])
        # HP transfer cannot exceed the entire health bar.
        n = restored // a[1] * a[2] * (1 << min(v.maxhp.bit_length(), priority))
        return siphon(b, u, v, n)
    elif eid == 2494 and _last(b, u.memory, '红伤回合'):
        attack = u.memory['红伤攻击' + str((b.turn - 1) % 2)]
        n = a[0] * (1 << min(30, attack // a[2] * a[3]))
        divine = deity(b, u, v, 2489)
        if getattr(b, 'review_terms', ()):
            from .trial_review import element

            return b.element_damage(
                u, v, n * 3 // 2 if divine else n, '神灵' if divine else '冰', review_cast=element(b, c)
            )
        return b.element_damage(u, v, n * 3 // 2 if divine else n, '神灵' if divine else '冰')
    elif eid == 2497:
        name = u.marks.get('白皑免疫')
        matched = name in u.status
        b.cleanse(u)
        if matched and name not in u.status:
            b.party[u.side]['白皑免疫' + name] = 1
    elif eid == 2562 and _last(b, u.memory, '星域无异常'):
        b.purge(v)
        b.inflict(u, v, status_name(a[0]))
    else:
        return False
    return True


def leave(b, u, v, sid, eid, a, reason):
    if reason != '献祭' or not u.spend('圣殿告别'):
        return False
    u.memory['消逝'] = 1
    for p in tuple(b.members(u.side)):
        if p.uid not in TEMPLE or not p.hp or p.memory['英雄之诫']:
            continue
        p.memory['英雄之诫'] = 1
        for stat in p.base:
            p.base[stat] += 65
        b.adjust_hp_stat(p, 65, '英雄之诫')
        resist = {k: n for k, n in p.resist.items() if k not in ('固定', '百分比', '暴击')}
        top = max(resist.values(), default=0)
        for name, level in resist.items():
            if level == top and level:
                p.resist[name] = 100
    return True
