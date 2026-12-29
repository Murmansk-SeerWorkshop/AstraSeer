"""Ultra-dimensional Ryze. Each bonus carries its own first and last round."""

from .trial_extra_a_common import inflict

MARKS = {
    2050: (
        4865,
        2471,
        (1, 0),
        '时空加速逐次叠加先制，乱流按对方阵亡体力总和判定消逝，折跃按实回附伤，交错按实扣分档',
        '多段乱流是否合并，交错过量及护罩扣除前后的阈值、速度是否计等级待核',
    ),
}


def use(b, u, v, c):
    if not c.move.attack:
        return
    loss = b.damage(u, v, u.base['spe'] * 3 // 5, '百分比')
    if loss:
        v.temp['受到时空加速'] = b.turn
    for turn in (b.turn + 1, b.turn + 2):
        u.charges[f'时空加速{turn}'] += 1


def priority_bonus(b, u, mid):
    return u.charges[f'时空加速{b.turn}']


def attacked(b, u, v, loss):
    fallen = [p for p in b.members(v.side) if not p.hp and not p.reserve]
    if fallen and loss * 5 > 3 * sum(p.maxhp for p in fallen):
        for p in fallen:
            p.memory['消逝'] = 1
            b.note(p, '时空乱流·消逝')


def finish(b, u, v):
    gained = b.heal(u, (u.maxhp - u.hp) * 3 // 5, skill=False)
    if gained and v.hp:
        b.damage(u, v, gained, '百分比')
    if gained <= 200 and u.hp:
        if v.hp:
            b.inflict(u, v, '神游')
        b.cleanse(u)


def turn_end(b, u, v):
    if not v.hp or v.temp['受到时空加速'] == b.turn:
        return
    lost = b.drain(u, v, 1000, '固定', skill=False)
    if lost > 400:
        if u.hp and v.hp:
            b.drain(v, u, 1000, '固定')
    elif lost < 200:
        if v.hp:
            v.give('禁换', 2, later=True, removable=False)
    else:
        b.party[u.side]['时空交错减伤回合'] = b.turn + 1


def bind(b, u, v, args):
    if not inflict(b, u, v, '束缚', chance=args[0] / 100):
        return False
    v.give('多维一心', args[2], args)
    return True


def successor(b, u):
    party = b.party[u.side]
    if pending := party.pop('多维一心', None):
        owner, args = pending
        bind(b, b.teams[u.side][owner], u, args)
    if party.pop('刹那天迁', 0):
        for status in ('混乱', '束缚'):
            b.inflict(b.enemy(u), u, status)


HOOKS = {
    2050: dict(use=use, priority_bonus=priority_bonus, after_strike=attacked, finish=finish, turn_end=turn_end)
}
