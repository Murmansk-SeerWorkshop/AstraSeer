"""Rule-5 trial hooks for 707 and 841, including two zero-HP windows."""
from .terms import skill_args, trigger_tag


MARKS = {
    707: (3389, 989, (2, 2, 2, 1),
          '死亡后己方下只精灵下两次技能先制 +2、攻击翻倍，对手下两回合先制 -2、攻击伤害减半',
          '后继与其他增益的叠加及双亡时的特殊处理'),
    841: (3532, 1125, (2, 1, 50, 1, 1),
          '首登两回合内对手行动结束时零体力重置并封攻、消回合、消强。50% 反弹异常，携带神暮时 100%，失败时当回合战斗阶段末令对手全属性 -1',
          '重置基准、多次反弹失败叠加与双方同时归零'),
}

_WINDOW = '堕落泰坦·首登重置'
_PENALTY = '堕落泰坦·反弹未触发'


def _matches(b, u, v, sid):
    return (b.rules_version == 5 and b.experimental and u.trial_only
            and u.soul == sid and (u.uid, u.soul_eid) == MARKS[sid][:2]
            and u is b.front(u.side) and v is b.enemy(u) and not u.memory['消逝'])


def _record(b, u, label, triggered=True, **details):
    if b.ledger is not None:
        _, eid, args, *_ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + label, bool(triggered),
                      soul=u.soul, eid=eid, args=list(args), **details)


def defeated(b, u, v):
    # Final retirement, still in the front slot. A potential KO is too early.
    if (not _matches(b, u, v, 707) or u.hp or not u.out or u.reserve
            or u.temp['不触发遗愿']):
        return
    # The text supplies both factors. EID 989 has no named parameter schema.
    count, priority, turns, _ = MARKS[707][2]
    b.grant_successor_boost(u, count, priority, 2)
    if v.hp:
        v.give('降先制', turns, priority, later=True)
        v.give('输出降低', turns, .5, later=True)
    _record(b, u, '费德约克遗愿', opponent_weakened=bool(v.hp))


def enter(b, u, v):
    if _matches(b, u, v, 841) and u.hp and u.entries == 1:
        # The entrant's clock can already be one turn ahead of b.turn.
        u.give(_WINDOW, MARKS[841][2][0], removable=False)
        _record(b, u, '堕落泰坦首次登场')


def opponent_action_end(b, u, v):
    # The formatted description says 每次. Keep the window after a reset.
    if (not _matches(b, u, v, 841) or u.hp or u.out or u.reserve or not u.value(_WINDOW)
            or u.temp['不触发遗愿'] or u.temp['主动退场']):
        return
    b.set_hp(u, u.maxhp, '重置', reason='堕落泰坦首登')
    b.note(u, f'试验 · 魂印 841 重置体力至 {u.hp}')
    if v.hp:
        v.charges['封攻'] = max(v.charges['封攻'], MARKS[841][2][1])
        b.purge(v)
        b.clear_stages(v)
    _record(b, u, '堕落泰坦重置体力', countered=bool(v.hp))


def reflect_status(b, u, v, status):
    """Return only the reflection decision. The engine owns the reflected attempt."""
    if not _matches(b, u, v, 841) or not u.hp or u.out:
        return False
    # 2190 selects skill_effect_param 26[9]. Carrying the move is sufficient,
    # even at zero PP. A guaranteed outcome must not advance the RNG.
    boosted = (38064 in u.skills and trigger_tag(2190) == 'iconInherent'
               and skill_args(38064, 2190, 1) == (9,))
    reflected = boosted or b.chance(MARKS[841][2][2] / 100)
    if not reflected:
        # An entry status can precede reset_turn. This marker survives it,
        # expires on switching, and cannot spill into the next battle phase.
        u.give(_PENALTY, 1, removable=False)
    _record(b, u, '堕落泰坦反弹异常', reflected, status=status, shenmu=boosted)
    return reflected


def finish(b, u, v):
    if not _matches(b, u, v, 841) or not u.hp or u.out or not u.value(_PENALTY):
        return
    u.effects.pop(_PENALTY)
    if v.hp:
        changed = b.change(v, -MARKS[841][2][3])
        _record(b, u, '堕落泰坦反弹未触发时弱化', changed)
