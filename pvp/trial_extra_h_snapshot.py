"""Rules 5, SeerAPI 4c7b35c4. H use-time checks and 荒予咒缚."""
from .terms import combat
from .trial_extra_h_common import actual_use


CLAUSES = {
    1708: ('iconHit', 'hit', {28296: (1, 2), 37340: (2, 2), 37639: (1, 1)}),
    2388: ('iconHit', 'hit', {29246: (35, 50, 18)}),
    2461: ('iconHit', ('hit', 'used'), {29330: (5, 3)}),
}
_DRAIN = '零时诳语额外吸取'


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1708:
        # Unity helper 169 and skill 27776 / 1031. Unqualified 伤害 here
        # means attack damage. Reactions to this use are already too late.
        if c.damage_taken_at_use:
            return False
        v.give('降先制', *args, later=True)
        return True
    if eid == 2388:
        # Neither the HP cost nor the separate element hit requires a
        # successful cleanse. Only the former uses current HP.
        cleared = b.cleanse(u)
        cost = u.hp * args[0] // 100
        if cost:
            b.set_hp(u, u.hp-cost, '消耗', reason=c.move.name)
        amount = u.maxhp * args[1] // 100
        element = combat()['elements'][str(args[2])]  # skill_effect_param 22
        loss = v.hp and b.element_damage(u, v, amount, element, reason=c.move.name)
        return bool(cleared or cost or loss)
    if eid == 2461:
        u.give(_DRAIN, args[0], c.id)
        return True
    return False


def used(b, u, v, sid, eid, args, c):
    if eid != 2461 or u.value(_DRAIN) != sid or not actual_use(u, v, c) or not v.hp:
        return False
    # Glossary 476 precedes even the same cast's 2193 stage increase.
    amount = v.maxhp * (1 if c.user_up_at_use else 2) // args[1]
    return bool(b.drain(u, v, amount))
