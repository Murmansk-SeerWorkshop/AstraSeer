"""Rules 5 trial clauses from the B assignment, EIDs 1194–1652."""

from .catalog import effectiveness
from .terms import status_name


CLAUSES = {
    1194: ('iconHit', 'hit', {32668: (4,)}),
    1210: ('iconHit', 'hit', {30950: (40, 0)}),
    1235: ('iconHit', 'hit', {26244: (3, 70, 1)}),
    1248: ('iconHit', 'hit', {28603: (100, 1), 37303: (100, 1)}),
    1280: ('iconHit', 'hit', {31528: (20, 10, 40)}),
    1310: ('iconHit', 'hit', {33950: (1,)}),
    1423: ('iconHit', 'hit', {33208: (100, 6, 3)}),
    1491: ('iconInherent', 'priority', {33206: ()}),
    1563: ('iconHit', 'hit', {37355: (150, 300, 150)}),
}


def priority(b, u, mid, eid, args):
    return int(eid == 1491 and effectiveness(b.enemy(u).element, u.element) > 1)


def _status(b, u, v, percent, code):
    # Glossary 319. Conversion to 星赐 does not apply the requested ailment.
    name = status_name(code)
    before = v.status.get('星赐')
    return b.inflict(u, v, name, chance=percent/100) and v.status.get('星赐') == before


def rising_damage(b, u, v, count, args):
    base, step, cap = args
    percent = min(cap, base + step * max(0, count - 1))
    return bool(b.damage(u, v, u.hp * percent // 100, '百分比'))


def hit(b, c, eid, args):
    u, v = c.user, c.target
    # reverse_down returns the cleared keys even if an attempted boost was
    # blocked. A pre-existing positive stage cannot earn this reward.
    if eid == 1194 and any(u.stages[k] > 0 for k in b.reverse_down(u)):
        u.give('免弱化', args[0], missed_window=v.acted)
        return True
    if eid == 1210:
        return _status(b, u, v, args[0] * (2 if u.hp < v.hp else 1), args[1])
    if eid == 1235 and c.id != 26244:
        u.give('概率闪避削次',args[0],args[1]*10+args[2],missed_window=v.acted)
        return True
    if eid == 1235:
        # move_rules.evade handles exactly 31086's (3, 70, 1). The other
        # trial signature (26921) cannot share 26274's extra on-attack proc.
        u.give('煞白之影', args[0], later=v.acted)
        return True
    if eid == 1248 and v.status:
        return _status(b, u, v, *args)
    if eid == 1280:
        # This cast already counts as a use. Switching does not reset uses.
        return rising_damage(b, u, v, u.uses[c.id], args)
    if eid == 1310 and b.steal(u, v):
        # Glossary 434. Forced order is independent of numeric priority.
        u.give('必先', args[0], later=True)
        return True
    if eid == 1423 and b.purge(v):
        # SeerAPI nests the failed status under a successful purge, as in 1138.
        if not _status(b, u, v, args[0], args[1]):
            b.heal(u, u.maxhp // args[2])
        return True
    if eid == 1563 and u.hp:
        cost, amount, threshold = args
        low = u.hp < threshold
        b.set_hp(u, 0 if low else u.hp - cost, '消耗')
        b.damage(u, v, amount * (2 if low else 1), '固定')
        return True
    return False
