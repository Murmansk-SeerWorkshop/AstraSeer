"""C-group multi-phase clauses, reviewed against SeerAPI 4c7b35c4."""
from .peak_terms import stage_change
from .trial_extra_i_common import acted, active, arm


RULES = {
    1039: ('iconHit', ('hit', 'used'), {25563: (4, 3, 2), 25573: (4, 3, 2)}),
    1151: ('iconHit', ('hit', 'opponent_use'), {26429: (3, 1), 26687: (3, 1)}),
    1176: ('iconHit', ('before_damage', 'hit'), {30910: (30, 2, 300), 30930: (25, 4, 300)}),
    1266: ('iconHit', ('hit', 'opponent_used'), {25783: (4, 1)}),
    1313: ('iconHit', ('hit', 'missed'), {31662: (500,)}),
    1396: ('iconHit', ('hit', 'turn_end'), {26780: (4, 3, 2, 2)}),
    1428: ('iconHit', ('hit', 'turn_end'), {27346: (100, 3, 0, 0, 0, 0, -1, -1)}),
    1653: ('iconHit', 'hit', {37917: (10, 30)}),
    1673: ('iconHit', ('before_damage', 'hit'), {36747: (6, 666)}),
}


def _roll_hit_branch(b, eid, args):
    # Only the failed 1176 draw and successful 1673 draw act *after* strike.
    success = b.chance(args[0]/100)
    return not success if eid == 1176 else success


def before_damage(b, u, v, sid, eid, args, c):
    # Each reviewed move contains exactly one branching clause. Keep the
    # same draw for the complementary hit effect even when damage is zero.
    if hasattr(c, '_trial_c_hit_branch'):
        return False
    c._trial_c_hit_branch = _roll_hit_branch(b, eid, args)
    if c._trial_c_hit_branch:
        return False
    if eid == 1176:
        c.multiplier *= args[1]
        return True
    # The initial formula has already run. Apply the minimum before mitigation.
    if c.floor >= args[1]:
        return False
    c.floor = args[1]
    c.raw = max(c.raw, c.floor)
    return True


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1039:
        # 3437 can equip both copies. Like 927, refresh the same recovery.
        u.give('随招低血回满', args[0], c.id)
        return True
    if eid in (1151, 1266):
        return arm(b, u, c.id, eid, args[0], later=acted(v))
    if eid in (1176, 1673):
        # Glossary 246. Forced execution can skip the strike altogether. Only
        # the on-hit result can still take effect, never restore attack damage.
        if c.bypass and not hasattr(c, '_trial_c_hit_branch'):
            c._trial_c_hit_branch = _roll_hit_branch(b, eid, args)
        if not getattr(c, '_trial_c_hit_branch', False) or not v.hp:
            return False
        c._trial_c_hit_branch = False
        if eid == 1176:
            return bool(b.damage(u, v, args[2], '固定'))
        b.ko(u, v, instant=True)
        return True
    if eid == 1313:
        return bool(b.damage(u, v, args[0], '固定'))
    if eid == 1396:
        return arm(b, u, c.id, eid, args[0])
    if eid == 1428 and not u.temp['限制攻效']:
        # Immunity to the immediate drop does not cancel later attempts.
        if b.chance(args[0]/100):
            b.change(v, -1)
        return arm(b, u, c.id, eid, args[1])
    if eid == 1653:
        # 37917 measures full 10% steps at release, before even 1269 can
        # heal the target. Neither prepare nor hit has the original HP.
        hp = getattr(c, 'target_hp_at_use', None)
        cap = getattr(c, 'target_maxhp_at_use', None)
        if type(hp) is not int or type(cap) is not int or not 0 < hp <= cap:
            return False
        steps = hp * 100 // (cap * args[0])
        return bool(steps and b.damage(u, v, steps * args[1], '固定'))
    return False


def used(b, u, v, sid, eid, args, c):
    if eid != 1039 or u.value('随招低血回满') != sid:
        return False
    return bool(b.heal(u, u.maxhp if u.hp*args[2] < u.maxhp else u.maxhp//args[1]))


def opponent_use(b, u, v, sid, eid, args, c):
    # Glossary 476. Even an attack later invalidated reaches this phase.
    return eid == 1151 and c.move.attack and active(b, u, sid, eid) and b.change(u, args[1])


def opponent_used(b, u, v, sid, eid, args, c):
    # 1266 specifies invalidating the opponent's next attack after a status use.
    if (eid != 1266 or c.move.attack or not v.hp or not active(b, u, sid, eid)
            or v.charges['封攻'] >= args[1]):
        return False
    v.charges['封攻'] = args[1]
    return True


def missed(b, u, v, sid, eid, args, c):
    # Same miss boundary as 1101. Bypass already resolved the hit branch.
    if eid != 1313 or c.id != sid or not c.missed or c.invalid or c.hit_muted or c.bypass:
        return False
    b.set_hp(u, 0, '归零', src=u, reason='不灭亡魂未命中')
    v.charges['技能无效'] = max(1, v.charges['技能无效'])
    return True


def turn_end(b, u, v, sid, eid, args):
    if not v.hp or not active(b, u, sid, eid):
        return False
    if eid == 1396:
        divisor = args[3] if u.hp*args[2] < u.maxhp else args[1]
        return bool(b.drain(u, v, v.maxhp//divisor))
    return eid == 1428 and b.change(v, *stage_change(args[2:]))
