"""Rule 9. Entry effects 1851 / 2173 and glossary 271, selected by trial_souls."""


def _record(b, u, label, **details):
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·'+label, True, soul=u.soul,
                      eid=u.soul_eid, args=[1, 0], **details)


def exchange(b, u, v):
    # Both values refer to the original bodies. Compare only after each
    # assignment has applied its own maximum HP.
    if not u.hp or not v.hp:
        return
    left, right = u.hp, v.hp
    b.set_hp(u, right, '交换体力', reason='菲姆梅德')
    b.set_hp(v, left, '交换体力', src=u, reason='菲姆梅德')
    if u.hp > v.hp:
        b.inflict(u, v, '害怕', chance=.5)
    elif u.hp < v.hp:
        v.give('封属', 1, removable=False)
    _record(b, u, '登场交换体力', before=[left, right], after=[u.hp, v.hp])


def _low(move, pp):
    return pp <= (move.pp + 2)//3


def enter(b, u, v):
    u.give('逆维封效', 2, removable=False)


def mute_hit(b, u, v, cast):
    mid = cast.original_id or cast.id
    return (u.value('逆维封效') and cast.user is v and cast.target is u
            and mid in v.skills and _low(v.skills[mid], cast.pp_before_use))


def _empty_one(b, v):
    mid = b.rng.choice(list(v.pp))
    b.pp(v, -99, [mid])
    return mid


def enemy_entry(b, u, v):
    if not v.hp:
        return
    event = (v.slot, v.entries)
    if u.temp.get('对手登场清气') == event:
        return
    u.temp['对手登场清气'] = event
    mid = _empty_one(b, v)
    b.grant_next_crit(u, 2)
    _record(b, u, '对手登场清气与下两次必暴', move=mid)


def matrix(b, u, v):
    # 271 samples the opponent's slots once at round start. A later change
    # to PP or the opponent's identity does not change the two decisions.
    low = {move.attack for mid, move in v.skills.items() if _low(move, v.pp[mid])}
    if True in low:
        u.temp['逆维矩阵减伤'] = 1
    if False in low:
        u.temp['逆维矩阵恢复'] = 1
    _record(b, u, '逆维矩阵', reduce=True in low, restore=False in low)


def after_turn(b, u, v):
    if u.temp.pop('逆维矩阵恢复', 0):
        b.heal(u, u.maxhp//3, skill=False)


def used(b, c):
    u, v = c.user, c.target
    if (not u.hp or not v.hp or c.bonus or not c.move.attack or not b._current_attack(c, u, v)):
        return
    if c.crit:
        mid = _empty_one(b, v)
        _record(b, u, '暴击清气', move=mid)
    else:
        b.drain(u, v, v.maxhp//3, skill=False)
        _record(b, u, '未暴击吸取')


HOOKS = {
    2173: {'enter': exchange},
    1851: {'enter': enter, 'enemy_entry': enemy_entry, 'start': matrix, 'mute_hit': mute_hit,
           'after_turn': after_turn, 'used': used},
}
