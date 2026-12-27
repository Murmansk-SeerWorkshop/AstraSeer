"""End of H, SeerAPI 4c7b35c4. Keep hit and final defeat checks separate."""
from .terms import status_name
from .trial_extra_h_common import applied, clear_protection


CLAUSES = {
    2400: ('iconHit', 'verdict', {38248: ()}),
    2440: ('iconHit', 'verdict', {38383: (100, 1)}),
    2470: ('iconHit', 'hit', {38383: ()}),
    2471: ('iconHit', 'hit', {38383: (100, 31, 14)}),
    2472: ('iconHit', 'hit', {38384: ()}),
    2485: ('iconHit', 'hit', {38408: (0, 22)}),
}


def verdict(b, c, eid, args, ko):
    if ko:
        return False
    u, v = c.user, c.target
    if eid == 2400:
        # Both souls 1356/2051 compare against the previous skill on the field.
        # Erase only this cast's record, not lifetime uses, PP or acquired layers.
        cleared = False
        if u.last_move == c.id:
            u.last_move = u.streak = 0
            cleared = True
        if u.charges['洪荒上次技能'] == c.id:
            del u.charges['洪荒上次技能']
            cleared = True
        return cleared
    if eid == 2440:
        # 411/598. 4444 makes one attack in the turn. Its credited total excludes
        # secondary damage, unlike temp['造成伤害']. A blocked heal is not zero damage.
        if c.damage:
            return bool(b.heal(u, c.damage*args[0]//100))
        if v.hp and b.enemy(u) is v and v.entries == c.target_entry:
            v.give('禁换', args[1], later=True)
            return True
    return False


def _team_damage(b, u, v):
    # Resolve every living target at the same amount. Only subsequent uses scale.
    key = '戾杀固定伤害'
    amount = min(u.maxhp, u.memory[key] or 4)
    targets = [p for p in b.teams[v.side] if p.hp and not p.memory['消逝']]
    if not targets:
        return False
    missed = sum(not b.damage(u, p, amount, '固定') for p in targets)
    if missed:
        u.memory[key] = min(u.maxhp, amount * 4**missed)
    return True


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2470:
        # The condition is absence of negative stages, not failure to clear.
        return bool(b.clear_stages(u, positive=False) if u.down else b.clear_stages(v))
    if eid == 2471:
        if applied(b, u, v, status_name(args[1]), args[0]/100):
            return True
        removed = b.purge(v)
        return b.inflict(u, u, status_name(args[2])) or removed
    if eid == 2472:
        return _team_damage(b, u, v)
    if eid == 2485 and v.hp and v.shield and v.cover:
        if not clear_protection(b, v):
            return False
        for code in args:
            b.inflict(u, v, status_name(code))
        return True
    return False
