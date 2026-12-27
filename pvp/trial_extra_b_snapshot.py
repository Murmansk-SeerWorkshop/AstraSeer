"""B clauses using HP at skill use and the opponent's actual recovery."""
from .terms import status_name
from .trial_extra_h_common import actual_use, applied


CLAUSES = {
    746: ('iconHit', ('hit', 'enemy_heal'), {37091: (5, 4)}),
    1652: ('iconHit', 'prepare', {37002: (10, 20)}),
    1672: ('iconHit', 'hit', {28724: (300,), 34897: (200,), 37642: (320,)}),
    1762: ('iconHit', 'hit', {28935: (100, 23, 1)}),
}
_RECOVERY = '因律耦合'


def prepare(b, c, eid, args):
    # Glossary 324. Each complete 10% missing when the skill was used
    # contributes 20 power, before reactions such as 虚空桎梏.
    step, increment = args
    maximum = c.user_maxhp_at_use
    groups = (maximum - c.user_hp_at_use)*100 // (maximum*step)
    c.power += groups*increment
    return bool(groups)


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if not actual_use(u, b.enemy(u), c):
        return False
    if eid == 746:
        # An end-of-turn recovery can still occur after both actions.
        u.give(_RECOVERY, args[0], c.id)
        return True
    if not v.hp:
        return False
    if eid == 1672 and c.user_hp_at_use < c.user_maxhp_at_use:
        return bool(b.drain(u, v, args[0], '固定'))  # Glossary 323
    if eid == 1762 and c.user_hp_at_use < c.target_hp_at_use:
        # The formatted fallback belongs to the low-HP branch. Glossary 319.
        if not applied(b, u, v, status_name(args[1]), args[0]/100):
            u.give('先制', 1, args[2], later=True)
        return True
    return False


def enemy_heal(b, u, v, sid, eid, args, gain):
    # trial_hooks excludes the same listener during a mirrored recovery.
    if u.value(_RECOVERY) != sid or type(gain) is not int or gain <= 0:
        return False
    amount = gain*args[1]//5
    return bool(amount and b.heal(u, amount))
