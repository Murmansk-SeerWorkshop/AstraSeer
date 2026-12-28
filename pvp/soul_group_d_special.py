"""EID 2475 for the expanded trial roster. Registration belongs to trial_souls."""
from .soul_group_d_team import party_members

_LIMIT = {2052: 8, 2101: 10}
_COUNT = '埃斯宾诺受伤次数'
_DRAIN = 240
_PENDING = '对手零 PP 的倍数、并列扣量、禁疗叠加、相邻位置与造成或附加真伤的差异待核'

# Durations and caps come from the descriptions, not the opaque EID inputs.
MARKS = {
    soul: (4866, 2475, args,
           f'按总 PP 倍数减半固定和百分比伤害，单次最多 8 层。每回合前 {_LIMIT[soul]} 次实扣'
           '按 PP 高低回满对手并扣己方最高招、归零禁疗，或吸 PP 和体力、未减血时相邻真伤',
           _PENDING)
    for soul, args in ((2052, (0, 1, 1)), (2101, (1, 1, 1)))
}


def _eligible(b, u, v, kind):
    mark = MARKS.get(u.soul)
    return (mark and b.rules_version >= 5 and b.experimental and not b.done and u.trial_only
            and (u.uid, u.soul_eid) == mark[:2] and kind in ('固定', '百分比')
            and u is b.front(u.side) and v is b.enemy(u) and u.hp and v.hp
            and not u.memory['消逝'] and not v.memory['消逝'])


def before_extra_damage(b, u, v, kind, amount):
    """Read live leading-body PP after resistance and other reductions, before cover."""
    if amount <= 0 or not _eligible(b, u, v, kind):
        return amount
    opposing = sum(v.pp.values())
    if not opposing:  # No defined multiple in either description.
        return amount
    halves = min(8, sum(u.pp.values()) // opposing)
    return amount // (1 << halves)


def _restore_opponent(b, u, v):
    peak = max(u.pp.values())  # Strictly higher total implies a positive peak.
    highest = [mid for mid in u.skills if u.pp[mid] == peak]
    restored = b.pp(v, 99)
    if not restored:
        return
    # Debit each tied skill. Passing -99 or less would request a PP *clear*
    # instead of an ordinary numerical loss and could consume clear protection.
    b.pp(u, -min(peak, restored), highest)
    if any(u.pp[mid] == 0 for mid in highest):
        # skill_effect_param/23[100] also prevents non-skill healing.
        if v.value('受疗降低') != 100 or v.effects['受疗降低'].stop < v.turn + 2:
            v.give('受疗降低', 2, 100, removable=False)
        b.note(u, '最高 PP 技能归零，对手两回合无法恢复体力')


def _drain_opponent(b, u, v):
    # Glossaries 464/465. Skill insertion order is the configured slot order.
    first = min(u.skills, key=u.pp.__getitem__)
    taken = -b.pp(v, -1)
    if taken:
        b.pp(u, taken, [first])
    before = v.hp
    entries = u.entries, v.entries
    b.drain(u, v, _DRAIN, '固定', skill=False)
    # Check net HP after nested healing. Never retarget a replacement or
    # continue a dead actor's follow-up after a reflection.
    if (v.hp < before or (u.entries, v.entries) != entries
            or not _eligible(b, u, v, '固定')):
        return
    for other in party_members(b, v.side):
        # Compare physical slots. A vanished member never closes the gap.
        if other.hp and abs(other.slot - v.slot) == 1:
            # The common resolver owns bench protection and the 1 HP floor.
            b.damage(u, other, _DRAIN, '真实', reason='埃斯宾诺相邻真伤')


def after_extra_damage(b, u, v, kind, loss):
    """One response per positive surviving hit. A mirror drain can re-enter here."""
    if loss <= 0 or not _eligible(b, u, v, kind) or u.temp[_COUNT] >= _LIMIT[u.soul]:
        return
    u.temp[_COUNT] += 1
    mine, enemy = sum(u.pp.values()), sum(v.pp.values())
    label = '回满对手 PP' if mine > enemy else '吸取 PP 和体力'
    b.note(u, f'试验 · 魂印 {u.soul} 第 {u.temp[_COUNT]} 次受伤响应 · {label}')
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + label, True, soul=u.soul, eid=eid,
                      args=list(args), kind=kind, loss=loss, count=u.temp[_COUNT],
                      own_pp=mine, opposing_pp=enemy)
    if mine > enemy:
        _restore_opponent(b, u, v)
    else:
        _drain_opponent(b, u, v)
