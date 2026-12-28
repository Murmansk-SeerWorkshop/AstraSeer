"""Rule-5 J order and accuracy clauses, after the parent module's source gates."""
from .catalog import effectiveness


CLAUSES = {
    (23270, 81, (3,)): 'hit',
    (24184, 81, (3,)): 'hit',
    (28587, 81, (2,)): 'hit',
    (17827, 694, (1,)): 'hit',
    (24266, 694, (1,)): 'hit',
    (24319, 694, (2,)): 'hit',
    (26032, 694, (2,)): 'hit',
    (37684, 1860, ()): ('priority', 'sure_hit'),
    (37218, 2000, ()): ('priority', 'sure_hit'),
    (36744, 2028, ()): 'sure_hit',
    (38492, 2028, ()): 'sure_hit',
}


def hit(b, c, eid, args):
    # Both texts say 下 N 回合. Never change the priority number or a
    # non-attack's accuracy (in particular 3541 can also equip 21698).
    if eid == 81:
        c.user.give('攻击必中', args[0], later=True)
    elif eid == 694:
        c.user.give('攻击必先', args[0], later=True)
    else:
        return False
    return True


def sure_hit(b, u, mid, eid, args):
    if eid == 1860:
        return not u.up
    if eid == 2000:
        return bool(b.enemy(u).up)
    # Same direction as 2058. Compare both current unit types, not the move.
    return eid == 2028 and effectiveness(u.element, b.enemy(u).element) > 1


def priority(b, u, mid, eid, args):
    # Glossaries 312/339. Evaluate the shared condition again at hit time.
    return int(eid in (1860, 2000) and sure_hit(b, u, mid, eid, args))
