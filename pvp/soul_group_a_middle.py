"""Trial soulmarks for 3406–3491. The caller binds rules, owner, EID and args."""
from .state import ATTACHED, WEAK


_AIO_PENDING = '使用技能时低体吸取 200、未生效攻击的无视强化及忽略双防以外的强化'
_SLEEP_PENDING = '减伤前不足 300 的睡眠判定'
MARKS = {
    718: (3406, 1003, (65, 1, 3, 3, 3, 1, 1),
          '回合初按对手强化种类每种附伤 65 或攻击先制 +1 并概率麻痹。阶段末双低自救一次，跨换宠保留下三招先制 +3 与攻击翻倍',
          '零攻击伤害的响应、麻痹概率取血时点及未写明的时长'),
    722: (3407, 1007, (1, 50, 2, 2, 2, 80, 3, 1),
          '回合初体力较高则攻击先制 +1、增伤 50%，对手异常则阶段末回血并按实回附伤。阶段末体力较低则麻痹，成功烧伤，失败下两次攻击先制 +2',
          '麻痹失败后 80% 焚烬的时点、附伤基数待核'),
    2093: (3407, 2511, (1, 0),
           '回合初高血攻击先制 +1 与雷解，阶段末低血麻痹，双印记累积与回合末转化，结束后异常回血及低血对手未烧伤时下两次攻击先制 +2 和焚烬',
           '使用时早于命中判定的雷解、两印记即时替换与免疫及换宠传承、限制对手属性技、结束后比较顺序和焚烬时长'),
    752: (3437, 1035, (50, 25, 200, 50, 50),
          '攻击增伤 50%，低体额外增伤 25%，当回合无视双防提升，50% 附加攻击伤害一半的百分比伤害',
          _AIO_PENDING),
    1209: (3437, 1035, (60, 25, 200, 60, 50),
           '攻击增伤 60%，低体额外增伤 25%，当回合无视双防提升，60% 附加攻击伤害一半的百分比伤害',
           _AIO_PENDING),
    782: (3467, 1067, (1, 2, 1, 2, 1), '战斗阶段结束时体力较低，恢复已损失体力的一半',
          '首次致死保命与消强、消回合、烧伤，受击焚烬与消回合'),
    804: (3491, 1086, (3, 250, 2, 75, 300, 1),
          '回合初低于 1/3 当回合免攻并在阶段末恢复 250，高于 1/2 攻击减伤 75%', _SLEEP_PENDING),
    1736: (3491, 2128, (3, 300, 3, 75, 300, 300, 1),
           '回合初低于 1/3 当回合免攻并在阶段末固定吸取 300，高于 1/3 攻击减伤 75%', _SLEEP_PENDING),
}


def _record(b, u, label, **details):
    _, eid, args, *_ = MARKS[u.soul]
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·魂印·' + label, True, soul=u.soul,
                      eid=eid, args=list(args), **details)


def enter(b, u, v):
    # reset_field drops effects, but temp normally lasts until the next turn.
    if u.soul in (804, 1736):
        u.temp.pop('魔君减伤', None)


def start(b, u, v):
    if not u.hp:
        return
    # Non-removable one-turn snapshots expire on leaving, even on a forced return.
    if u.soul == 718 and v.hp:
        if v.up:
            u.give('圣霆·强化种类', 1, v.up, removable=False)
        else:
            u.give('圣霆·无强化', 1, removable=False)
        _record(b, u, '记录对手强化种类', kinds=v.up)
    elif u.soul in (722, 2093) and v.hp:
        if u.hp > v.hp:
            u.give('格劳恩斯·攻击先制', 1, removable=False)
            _record(b, u, '攻击先制 +1')
        if u.soul == 722 and v.status:
            u.give('格劳恩斯·对手异常', 1, removable=False)
            _record(b, u, '记录对手异常')
    elif u.soul in (804, 1736):
        low, _, high, percent = MARKS[u.soul][2][:4]
        if u.hp * low < u.maxhp:
            u.give('免攻', 1, removable=False)  # 318: invalidates the attack itself.
            u.give('修普诺斯·低体', 1, removable=False)
            _record(b, u, '当回合免攻')
        elif u.hp * high > u.maxhp:
            # attack_reductions adds this ordinary temporary slot to 减伤.
            # Replacing the latter would erase 24586 / 599 and its remaining turns.
            u.temp['魔君减伤'] = percent / 100
            _record(b, u, f'攻击减伤 {percent}%')


def priority_bonus(b, u, mid):
    if not u.hp or mid not in u.skills:
        return 0
    attack = u.skills[mid].attack
    if u.soul == 718:
        args = MARKS[718][2]
        return ((args[4] if u.memory['圣霆·强化余次'] else 0)
                + (args[1] if attack and u.value('圣霆·无强化') else 0))
    if u.soul in (722, 2093) and attack:
        # 2093's actual arguments are opaque. Its text explicitly gives +1 and +2.
        initial, bonus = (1, 2) if u.soul == 2093 else (MARKS[722][2][0], MARKS[722][2][4])
        return ((initial if u.value('格劳恩斯·攻击先制') else 0)
                + (bonus if u.charges['格劳恩斯·攻击余次'] else 0))
    return 0


def _apply(b, u, v, name, turns, *, later=False):
    # 319: replacement with 星赐 counts as failure, even if inflict returned True.
    before = v.status.get(name, 0)
    return (b.inflict(u, v, name, turns, later=later)
            and v.status.get(name, 0) > before)


def _layer(u, name):
    # 519/520: at most three. Only the current stay is modeled.
    u.charges[name] = min(3, u.charges[name] + 1)


def prepare(b, c):
    u, v = c.user, c.target
    if not u.hp or not v.hp or not b._current_attack(c, u, v):
        return
    if u.soul == 718 and u.memory['圣霆·强化余次']:
        c.multiplier *= 2
        _record(b, u, '圣霆攻击翻倍')
    elif u.soul == 2093 and u.value('格劳恩斯·攻击先制'):
        # 522: the engine will deal the true damage on this very attack.
        if _apply(b, u, u, '雷解', 3):
            _layer(u, '九劫之痕')
            _record(b, u, '雷解触发，累积九劫之痕')
        else:
            b.inflict(u, v, '焚烬', 3)
    elif u.soul in (752, 1209) or (u.soul == 722 and u.value('格劳恩斯·攻击先制')):
        args = MARKS[u.soul][2]
        if u.soul == 722:
            ordinary = args[1]
        else:
            ordinary = args[0]
            u.give('无视强化', 1)  # 173: unlike a standing passive this may be purged.
            if u.hp < v.hp:
                c.multiplier *= 1 + args[1] / 100  # 325: independent multiplier.
        # Ordinary increases share one additive accumulator across all segments.
        c._prior_group_a_bonus = u.temp['增伤']
        u.temp['增伤'] += ordinary / 100
        _record(b, u, f'攻击增伤 {ordinary}%', multiplier=c.multiplier)


def after_attack(b, c):
    u, v = c.user, c.target
    if not u.hp or not v.hp or c.damage <= 0 or not b._current_attack(c, u, v):
        return
    if u.soul == 718:
        kinds = u.value('圣霆·强化种类')
        if kinds:
            b.damage(u, v, kinds * MARKS[718][2][0], '固定')
        elif u.value('圣霆·无强化'):
            b.inflict(u, v, '麻痹', chance=v.hp / v.maxhp)
    elif u.soul in (752, 1209):
        chance, ratio = MARKS[u.soul][2][3:]
        if b.chance(chance / 100):
            b.damage(u, v, c.damage * ratio // 100, '百分比')
            _record(b, u, '攻击后附伤', attack_damage=c.damage)


def used(b, c):
    u, v = c.user, c.target
    if c.bonus or not u.hp or u is not b.front(u.side) or u.entries != c.user_entry:
        return
    if u.soul in (722, 752, 1209) and hasattr(c, '_prior_group_a_bonus'):
        u.temp['增伤'] = c._prior_group_a_bonus
    if u.soul == 718 and u.memory['圣霆·强化余次']:
        u.memory['圣霆·强化余次'] -= 1  # Includes status moves and unsuccessful casts.
    if u.soul in (722, 2093) and c.move.attack and u.spend('格劳恩斯·攻击余次'):
        if u.soul == 2093 and v.hp and v is b.enemy(u) and v.entries == c.target_entry:
            b.inflict(u, v, '焚烬')


def finish(b, u, v):
    if not u.hp:
        return
    if u.soul == 718:
        args = MARKS[718][2]
        if u.hp < v.hp and u.hp * args[2] < u.maxhp and not u.memory['圣霆·已触发']:
            u.memory['圣霆·已触发'] = 1
            u.memory['圣霆·强化余次'] = args[3]
            b.heal(u, u.maxhp, skill=False)
            b.clear_stages(u, positive=False)
            b.cleanse(u)
            b.purge(v)
            b.clear_shield(v)
            _record(b, u, '圣霆自救与后三招强化')
    elif u.soul in (722, 2093):
        if u.hp < v.hp:
            turns = 3 if u.soul == 2093 else MARKS[722][2][2]
            if _apply(b, u, v, '麻痹', turns, later=True):
                b.inflict(u, v, '烧伤', 3, later=True)
            elif u.soul == 2093:
                _layer(u, '百炼之炎')
                _record(b, u, '麻痹未触发，累积百炼之炎')
            else:
                u.charges['格劳恩斯·攻击余次'] = MARKS[722][2][3]
                _record(b, u, '麻痹未触发，下两次攻击先制 +2')
        if u.soul == 722 and u.value('格劳恩斯·对手异常'):
            gain = b.heal(u, u.maxhp // 3, skill=False)
            if gain and v.hp:
                b.damage(u, v, gain, '百分比')
    elif u.soul == 782 and u.hp < v.hp:
        b.heal(u, (u.maxhp - u.hp) // MARKS[782][2][3], skill=False)
    elif u.soul in (804, 1736) and u.value('修普诺斯·低体'):
        amount = MARKS[u.soul][2][1]
        if u.soul == 804:
            b.heal(u, amount, skill=False)
        elif v.hp:
            b.drain(u, v, amount, '固定', skill=False)


def turn_end(b, u, v):
    if u.soul == 2093 and u.hp:
        if u.charges['九劫之痕']:
            b.convert_status(u, '雷解', WEAK, turns=3, later=True)
        if v.hp and u.charges['百炼之炎']:
            b.convert_status(v, '烧伤', ATTACHED, turns=3, later=True)


def after_turn(b, u, v):
    if u.soul == 2093 and u.hp:
        if u.status or (v.hp and v.status):
            b.heal(u, u.maxhp // 3, skill=False)
        if u.hp < v.hp and '烧伤' not in v.status:
            u.charges['格劳恩斯·攻击余次'] = 2
            _record(b, u, '下两次攻击先制 +2，使用后尝试焚烬')
