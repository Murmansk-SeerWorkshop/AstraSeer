"""Rule 5. Reactions before attack damage and after actual HP loss."""
from .terms import status_name
from .trial_extra_b_middle import _STATUS_POOL
from .trial_extra_i_common import acted, active, applied, arm, random_pair


RULES = {
    545: ('iconHit', ('hit', 'after_damage'), {29128: (3, 500, 16)}),
    1236: ('iconHit', ('hit', 'before_opponent_damage'), {25678: (4, 3)}),
    1300: ('iconHit', ('hit', 'after_damage'), {25898: (3, 50, 280, 2)}),
}


def hit(b, c, eid, args):
    later = acted(c.target)
    if not arm(b, c.user, c.id, eid, args[0], later=later):
        return False
    if eid == 1300:
        # Ordinary attack reduction. Let the engine apply caps, pierce and
        # shields before comparing actual HP loss in the second phase.
        c.user.give('减伤', args[0], args[1]/100, later=later)
    return True


def before_opponent_damage(b, u, v, sid, eid, args, c):
    # The engine dispatches once per landed attack, even one with zero power.
    return (eid == 1236 and active(b, u, sid, eid) and v.hp > 0
            and b._current_attack(c, v, u) and not getattr(c, 'segment', 0)
            and bool(b.damage(u, v, v.maxhp//args[1], '百分比')))


def after_damage(b, u, v, sid, eid, args, kind, loss, c, reflected):
    # Both thresholds refer to damage without a type restriction. Reflected
    # HP loss also qualifies. The dispatcher excludes extra actions and
    # prevents recursive reactions to a nested purge or status immunity.
    if not v.hp or not active(b, u, sid, eid):
        return False
    if eid == 545:
        # Bleeding uses conditions.deadline to count the next periodic tick.
        return loss > args[1] and applied(b, u, v, status_name(args[2]))
    if eid == 1300 and loss > args[2]:
        # 26608 has the same EID and explicitly names the opponent. Follow
        # 1089's pool and glossary 319. A sub-threshold hit makes no attempt.
        applied_any = random_pair(b, u, v, _STATUS_POOL, args[3], later=acted(v) or c is not None)
        return applied_any or b.purge(v)
    return False
