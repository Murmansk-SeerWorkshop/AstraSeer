"""Rule-5 trial soulmarks for 萨瑞卡、混沌魔尊、混沌·哈肯萨."""
from .oracle import draw as draw_statuses
from .catalog import parts
from .soul_group_a_roster import members
from .state import CONTROL, WEAK


_SARIKA = '回合初自身双防和速度 +1、对手双防和速度 -1，受击高于 {} 回满、低于则附加实扣一半的百分比伤害'
_SARIKA_PENDING = '低伤反击的固定反弹口径与多段逐段结算'
MARKS = {
    928: (3637, 1217, (1, 1, 350, 350, 50, 1), _SARIKA.format(350), _SARIKA_PENDING),
    1474: (3637, 1217, (1, 1, 340, 340, 50, 1), _SARIKA.format(340), _SARIKA_PENDING),
    968: (3683, 1263, (100, 1, 100, 1, 280, 100, 1, 1),
          '首登随机控制，返场或攻击伤害高于 280 随机异常，低于 280 含零伤则下回合攻击先制 +1 且必暴',
          '完整随机异常池、权重和持续时间'),
    999: (3724, 1299, (18, 3, 1, 1),
          '攻击技能使用时附加回合数 ×18 固伤，战斗阶段末体力落后则回 1/3 并按实回附伤，领先则下回合先制 +1',
          '固伤提前击败时与其他使用时效果的顺序'),
    1756: (3724, 2141, (1, 0),
           '首登按龙系积黯龙余恨增伤，回合初更新堕龙残怨，每层用攻击技能附加 20 固伤，阶段末按体力与层数回血附伤和加先制',
           '达到上限时两种印记的优先顺序与结算时点'),
}

# As in skill 36134. Keep the sequence stable across hash seeds. The exact
# server distribution and the inclusion of other ailments are unknown.
_AILMENTS = (*CONTROL, *sorted(WEAK))
_STATS = ('def', 'spd', 'spe')


def _record(b, u, name, triggered=True, **details):
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·'+name, bool(triggered),
                      soul=u.soul, eid=eid, args=list(args), **details)


def _random_ailment(b, u, v, rate, *, controls=False):
    if v.hp:
        for name in draw_statuses(b, u, CONTROL if controls else _AILMENTS):
            applied = b.inflict(u, v, name, chance=rate/100)
            _record(b, u, '混沌魔尊随机异常', applied, ailment=name)


def enter(b, u, v):
    if u.soul == 968:
        args = MARKS[968][2]
        first = u.entries == 1
        _random_ailment(b, u, v, args[0] if first else args[2], controls=first)
    elif u.soul == 1756 and u.entries == 1:
        # Soul 1756 has opaque [1, 0]. Use its text and glossaries 230/231.
        # 239 excludes vanished units from both the count and the 3809
        # multiplier. Ordinary fallen units still belong to the backpack.
        dragons, step = 0, 10
        for p in members(b, 1-u.side):
            dragons += '龙' in parts(p.element)
            if p.uid == 3809:
                step = 20
        u.memory['黯龙余恨'] = min(50, dragons*step)
        _record(b, u, '黯龙余恨', dragons, layers=u.memory['黯龙余恨'])


def start(b, u, v):
    if u.soul in (928, 1474):
        up, down = MARKS[u.soul][2][:2]
        raised = b.change(u, up, _STATS)
        lowered = v.hp and b.change(v, -down, _STATS)
        _record(b, u, '双防与速度', raised or lowered)
    elif u.soul == 1756:
        u.memory['堕龙残怨'] = min(b.turn, 50-u.memory['黯龙余恨'])
        _record(b, u, '堕龙残怨', u.memory['堕龙残怨'], layers=u.memory['堕龙残怨'])


def priority_bonus(b, u, mid):
    if mid in u.skills:
        if u.soul == 968 and u.skills[mid].attack:
            return u.value('魔尊强攻')
        if u.soul in (999, 1756):
            return u.value('哈肯萨先制')
    return 0


def use(b, u, v, c):
    # Glossaries 230 and 476. Spend neither mark. Accuracy, invalidation and
    # the number of attack segments do not change the amount or repeat it.
    if u.soul not in (999, 1756) or not c.move.attack:
        return
    amount = b.turn*MARKS[999][2][0] if u.soul == 999 else 20*u.memory['堕龙残怨']
    if amount:
        loss = b.damage(u, v, amount, '固定')
        _record(b, u, '哈肯萨使用攻击技能附伤', loss, amount=amount, loss=loss)


def on_attack(b, u, v, c):
    if u.soul not in (928, 1474) or c.damage <= 0:
        return
    high, low, percent = MARKS[u.soul][2][2:5]
    if c.damage > high:
        gain = b.heal(u, u.maxhp, skill=False)
        _record(b, u, '萨瑞卡受击恢复', gain, attack_damage=c.damage, recovered=gain)
    elif c.damage < low and v.hp:
        # desc and analyze_desc say 百分比. The formatted text instead says
        # reflected fixed damage. Never apply both interpretations.
        amount = c.damage*percent//100
        if amount:
            loss = b.damage(u, v, amount, '百分比')
            _record(b, u, '萨瑞卡受击附伤', loss, attack_damage=c.damage, loss=loss)


def prepare(b, c):
    if not c.move.attack or c.invalid or c.missed:
        return
    u = c.user
    if u.soul == 968 and u.value('魔尊强攻'):
        c.crit = True
        _record(b, u, '魔尊强攻必暴')
    elif u.soul == 1756 and u.memory['黯龙余恨']:
        _record(b, u, '黯龙增伤', percent=u.memory['黯龙余恨']*2)


def damage_bonus(b, u, v, c):
    # 231. Query once per formula, never add a persistent combatant modifier.
    if u.soul == 1756:
        return u.memory['黯龙余恨']*2/100


def _grant_next_attack(b, u, damage):
    u.give('魔尊强攻', 1, MARKS[968][2][6], later=True, removable=False)
    _record(b, u, '下回合攻击先制与必暴', attack_damage=damage)


def used(b, c):
    # Glossary 598 explicitly assigns zero attack damage to ineffective
    # attacks. Only the zero case is missing from the after_attack callback.
    if c.user.soul == 968 and c.move.attack and c.damage == 0:
        _grant_next_attack(b, c.user, 0)


def after_attack(b, c):
    u, v = c.user, c.target
    if u.soul != 968 or c.invalid or c.missed or not c.move.attack or c.damage <= 0:
        return
    threshold, chance = MARKS[968][2][4:6]
    if c.damage > threshold:
        _random_ailment(b, u, v, chance)
    elif c.damage < threshold:
        _grant_next_attack(b, u, c.damage)


def finish(b, u, v):
    if u.soul not in (999, 1756):
        return
    strong = u.soul == 1756 and u.memory['黯龙余恨'] + u.memory['堕龙残怨'] > 30
    # Both comparisons use the original HP. The enhanced heal may cross the
    # threshold or defeat the foe and must not itself earn the priority bonus.
    ahead = v.hp > 0 and u.hp > v.hp
    if strong or u.hp < v.hp:
        divisor = MARKS[999][2][1] if u.soul == 999 else 3
        recovered = b.heal(u, u.maxhp//divisor, skill=False)
        if recovered and v.hp:
            b.damage(u, v, recovered, '百分比')
        _record(b, u, '哈肯萨回血与附伤', recovered, recovered=recovered)
    if ahead and u.hp:
        bonus = 2 if strong else 1
        u.give('哈肯萨先制', 1, bonus, later=True, removable=False)
        _record(b, u, '哈肯萨下回合先制', bonus=bonus)
