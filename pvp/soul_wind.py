"""SeerAPI soul 2479 and glossary 480. Wind knots belong to one pet."""

from .catalog import effectiveness

MARKS = {
    2058: (
        4871,
        2479,
        (1, 0),
        '开局获得风龙结。按异常尝试增加，超过 500 解异常，达 1000 回复满血、次数并转龙系。'
        '高血预约反强化和减伤，失败禁换，低血补结并吸取。龙系对天敌减伤',
        '同一技能多种随机异常如何计次、低血吸取与转系同时发生时的顺序待核',
    ),
}


def initialize(b, u, v):
    u.memory['风龙结'] = 1


def _gain(b, u, percent, attempted):
    if not u.hp or percent <= 0:
        return
    n = min(1000, (u.memory['风龙结'] + 50) * 100 // percent)
    u.memory['风龙结'] = n
    b.note(u, f'风龙结 {n}')
    if attempted and n > 500:
        b.cleanse(u)
    if n == 1000 and u.element != '龙':
        u.memory['风龙结'] = 0
        u.element = '龙'
        b.heal(u, u.maxhp, skill=False)
        b.pp(u, 99)
        b.note(u, '风龙结消耗，变为龙系')


def after_attempt(b, u, v, chance):
    # Count even a resisted or unsuccessful roll, after status application.
    # A reflected status is not a second application by the original user.
    _gain(b, u, min(100, round(100 * chance)), True)


def start(b, u, v):
    if u.charges.pop('风龙反转', 0) == b.turn:
        if b.reverse_up(v):
            u.temp['风龙减伤'] = 1
        elif v.hp:
            v.give('禁换', 2)
    if 2 * u.hp > u.maxhp:
        u.charges['风龙反转'] = b.turn + 1


def before_extra_damage(b, u, v, kind, amount):
    if kind in ('固定', '百分比') and u.temp['风龙减伤']:
        return amount // 2


def extra_attack_reduction(b, u, v, c):
    if u.element == '龙' and effectiveness(v.element, u.element) > 1:
        return 0.5
    return 0


def finish(b, u, v):
    if 2 * u.hp < u.maxhp:
        _gain(b, u, 100, False)
        if v.hp and not b.drain(u, v, 500, '固定', skill=False) and v.hp:
            b.inflict(u, v, '焚烬')


HOOKS = {
    2058: dict(
        initialize=initialize,
        after_attempt=after_attempt,
        start=start,
        finish=finish,
        before_extra_damage=before_extra_damage,
        extra_attack_reduction=extra_attack_reduction,
    )
}
