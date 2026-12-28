"""Reviewed SeerAPI 4c7b35c4 trial rows, EIDs 6–474. Caller validates each tuple."""
from .catalog import STAGES, parts
from .trial_extra_a_common import inflict, streak_percent


CLAUSES = {
    6: ('iconHit', 'hit', {10038: (4,), 10039: (4,), 10043: (4,), 37378: (2,)}),
    13: ('iconHit', 'hit', {20007: (5,)}),
    62: ('iconHit', ('hit', 'leave'), {37740: (4,)}),
    135: ('iconHit', 'prepare', {14770: (150,)}),
    167: ('iconHit', 'hit', {37390: (300,)}),
    190: ('iconHit', 'hit', {21631: (5,), 22638: (5,)}),
    198: ('iconHit', 'hit', {23800: (2, 2), 26093: (2, 2)}),
    411: ('iconHit', 'hit', {31054: (8, 4, 20)}),
    432: ('iconHit', 'hit', {23729: (3,), 23800: (2,)}),
    451: ('iconHit', 'hit', {30813: (100, 1)}),
    474: ('iconHit', 'hit', {14902: (0, 100, 1)}),
}


def prepare(b, c, eid, args):
    # Same pre-mitigation floor as EID 447.
    if eid != 135 or c.floor >= args[0]:
        return False
    c.floor = args[0]
    return True


def leave(b, u, v, sid, eid, args, reason):
    # The victim drops the deadline on reset_field. Replacing the caster
    # must also disarm it, without clearing a later 36140 from another source.
    deadline = v.effects.get('七式')
    if eid != 62 or not deadline or deadline.value != sid:
        return False
    del v.effects['七式']
    return True


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 6:
        # Glossaries 321 and 409. Follow Battle.strike's reflection convention.
        return bool(b.damage(v, u, c.damage//args[0], '百分比', reflected=True, reason='反弹'))
    if eid == 13:
        # Glossaries 12 and 279. The existing status clock owns all five drains.
        return '草' not in parts(v.element) and inflict(b, u, v, '寄生', turns=args[0])
    if eid == 62 and v.hp:
        # 36140 uses the same EID. conditions.finish owns the final KO check.
        v.give('七式', args[0], c.id, later=True)
        return True
    if eid == 167:
        return bool(v.down and b.damage(u, v, args[0], '固定'))
    if eid in (190, 432):
        # 24930 uses this same 190 reaction. 23729.info and the single-clause
        # 28053/28081 describe 432 as evasion by the user (glossaries 313/419).
        u.give('地岩装甲' if eid == 190 else '闪避攻击', args[0], missed_window=v.acted)
        return True
    if eid == 198:
        count, amount = args
        return b.change(v, -amount, b.rng.sample(STAGES, count))
    if eid == 411:
        percent = streak_percent(u, *args)
        return bool(b.damage(u, v, v.hp*percent//100, '百分比'))
    if eid == 451 and v.hp:
        # Only [100, 1] occurs in this assignment. Select once before immunity.
        status = b.rng.choice(('烧伤', '冻伤', '中毒'))
        return inflict(b, u, v, status, chance=args[0]/100)
    if eid == 474 and c.first:
        index, chance, amount = args  # skill_effect_param/2 follows STAGES.
        return b.chance(chance/100) and b.change(u, amount, (STAGES[index],))
    return False
