"""Reviewed SeerAPI 4c7b35c4 trial clauses, EIDs 2057–2342."""
from .catalog import effectiveness
from .terms import status_name
from .trial_extra_a_common import clear_pp
from .trial_extra_g_common import inflict


CLAUSES = {
    2057: ('iconHit', 'hit', {29011: (1,)}),
    2058: ('iconInherent', 'priority', {29011: ()}),
    2116: ('iconHit', 'hit', {28702: (2, 100), 37671: (1, 50)}),
    2144: ('iconHit', 'hit', {29390: (2,)}),
    2148: ('iconHit', 'hit', {37750: (1,), 38087: (3,)}),
    2163: ('iconHit', 'hit', {38163: (2,)}),
    2164: ('iconHit', 'hit', {37906: (20,)}),
    2203: ('iconInherent', 'invalid', {37641: ()}),
    2226: ('iconHit', 'hit', {38450: (1,)}),
    2252: ('iconHit', 'verdict', {38088: (2,)}),
    2303: ('iconHit', 'hit', {37929: (3, 8, 3, 1)}),
    2342: ('iconHit', 'hit', {38086: (1, 40)}),
}


def _counters(u, v):
    # Opposite direction to 567. Compare the current units, not the move.
    return effectiveness(u.element, v.element) > 1


def priority(b, u, mid, eid, args):
    return int(eid == 2058 and _counters(u, b.enemy(u)))


def invalid(b, c, eid, args):
    if eid == 2203 and c.invalid:
        # Glossary 318, like 2269. The next attack itself becomes invalid.
        c.user.charges['免攻'] = max(1, c.user.charges['免攻'])
        return True
    return False


def verdict(b, c, eid, args, ko):
    if eid == 2252 and ko:
        c.user.charges['免异常'] = args[0]
        return True
    return False


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 2057:
        return b.change(u, args[0] * (2 if _counters(u, v) else 1))
    if eid == 2116 and c.first:
        v.give('受疗降低', *args)  # 761 uses the same recipient-side percentage.
        return True
    if eid == 2144:
        for unit in (u, v):
            unit.give('禁换', args[0], later=True)
        return True
    if eid == 2148:
        # A preceding sacrifice does not invalidate the team's grant.
        party = b.party[u.side]
        party['免异常次数'] = max(args[0], party.get('免异常次数', 0))
        return True
    if eid == 2163:
        # 821 and 1756 distinguish a protected effect from an empty removal.
        if v.value('锁回合'):
            return clear_pp(b, v, args[0])
        return b.purge(v)
    if eid == 2164:
        levels = sum(n for n in u.stages.values() if n > 0)
        amount = levels * args[0] * (2 if u.status or v.status else 1)
        return bool(amount and b.drain(u, v, amount, '固定'))
    if eid == 2226:
        mine, theirs = b.cleanse(u), b.cleanse(v)
        if mine or theirs:
            u.charges['免攻'] = max(args[0], u.charges['免攻'])
            return True
    if eid == 2303:
        cost, status, divisor, loss = args
        if u.hp == u.maxhp:
            amount = u.maxhp // cost
            b.set_hp(u, u.hp - amount, '消耗')
            return inflict(b, u, v, status_name(status)) or bool(amount)
        drained = b.drain(u, v, v.maxhp // divisor)
        return bool(b.pp(v, -loss) or drained)
    if eid == 2342:
        removed = b.clear_stages(v)
        if removed:
            b.damage(u, v, sum(removed.values()) // args[0] * args[1], '固定')
            return True
    return False
