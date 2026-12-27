"""Trial forms and per-cast checks. The EID flags are not numeric effect sizes."""
from dataclasses import replace

from .state import WEAK


_PP_ACTIVE = '命中按该招损失 PP 扣对手所选技能 PP 或附加神游，回合结束后逐招随机重置 PP'
_PP_MISSING = '固定和百分比增伤 25%、命中与同招改 PP 的先后及特殊面板空区间'
MARKS = {
    2059: (4872, 2478, (1, 0),
           '百天浮世络三回合弹控免弱，按累计实扣 54% 分双态，光系随机弱化或回后排，混沌系先制、必暴、增伤',
           '复制通用特性、一莲托生改时长与形态、技能重开浮世络及随机池实战核对'),
    2089: (4902, 2510, (1, 0), _PP_ACTIVE + '，总和 ≥25 加罩，≤25 加盾免异常', _PP_MISSING),
    2105: (4902, 2510, (1, 1), _PP_ACTIVE + '，总和 ≥20 加罩，≤30 加盾免异常', _PP_MISSING),
    2162: (13311, 2567, (1, 0), '单段攻击实扣达到攻击前体力时免疫对手下次攻击',
           '神魂之器、特殊致死判定、转系、免疫、跨队友支援、选招限制及其他伤害的致死响应'),
}


def _record(b, u, label, **details):
    b.note(u, f'试验 · 魂印 {u.soul} 部分接入 · {label}')
    if b.ledger is not None:
        _, eid, args, _, _ = MARKS[u.soul]
        b.ledger.rule(b, u, '试验·魂印·' + label, True, soul=u.soul, eid=eid,
                      args=list(args), **details)


def enter(b, u, v):
    if u.soul == 2059:
        # 477. Charges and timers reset on departure, temp survives a same-turn return.
        u.charges['百天浮世络'] = 3
        u.temp['浮世络入场前承伤'] = u.temp['受到伤害']
        u.give('弹控', 3, removable=False)
        u.give('免弱化', 3, removable=False)
        _record(b, u, '百天浮世络')


def _form(b, u):
    # Effects._damage credits loss before survival effects. Healing, HP costs
    # and amounts absorbed by shields or cover do not count as damage here.
    u.charges['浮世络承伤'] += u.temp['受到伤害'] - u.temp['浮世络入场前承伤']
    u.spend('百天浮世络')
    if not u.charges['百天浮世络']:
        loss = u.charges.pop('浮世络承伤')
        form = '怀生菩怜态' if 100*loss < 54*u.maxhp else '拒赦怒威态'
        u.charges[form] = 1
        _record(b, u, form, total_loss=loss, max_hp=u.maxhp)


def start(b, u, v):
    if u.soul == 2059 and u.charges['拒赦怒威态']:
        # Ordinary bonus (479), summed with ordinary increases by Battle.strike.
        u.give('增伤', 1, 1, removable=False)


def priority_bonus(b, u, mid):
    return int(u.soul == 2059 and mid in u.skills and bool(u.charges['拒赦怒威态']))


def prepare(b, c):
    u = c.user
    if not c.move.attack or c.invalid or c.missed:
        return
    if u.soul == 2059:
        # Cast-local copy. Catalog skills are frozen and shared across battles.
        if u.charges['怀生菩怜态']:
            c.move = replace(c.move, element='光')
        elif u.charges['拒赦怒威态']:
            c.move = replace(c.move, element='混沌')
            c.crit = True
    elif u.soul == 2162:
        # Glossaries 363/435. The target may have healed, revived or taken
        # different damage before after_attack. Never infer lethality from KO.
        c._sp_target_hp = c.target.hp


def after_attack(b, c):
    u = c.user
    if (u.soul == 2162 and c.move.attack and c.hits == 1 and c.damage > 0
            and not c.invalid and not c.missed and c.target.entries == c.target_entry
            and c.damage == getattr(c, '_sp_target_hp', None)):
        u.charges['免攻'] = max(1, u.charges['免攻'])  # 318, 560
        _record(b, u, '致死攻击后免疫下次攻击', attack_damage=c.damage)


def _reroll(b, u):
    low, high = sorted((u.hp//100, (u.maxhp-u.hp)//100))
    high = min(10, high)
    if low > high:
        b.note(u, f'试验 · 魂印 {u.soul} 的随机 PP 区间为空，跳过')
        return
    for mid in u.pp:
        b.pp(u, b.rng.randint(low, high) - u.pp[mid], [mid])
    total = sum(u.pp.values())
    cover_at, shield_at = (25, 25) if u.soul == 2089 else (20, 30)
    # Inclusive, overlapping conditions in both variants of EID 2510.
    if total >= cover_at:
        u.cover += 10*total
    if total <= shield_at:
        u.shield += 10*(sum(m.pp for m in u.skills.values()) - total)
        u.give('固有免控', 1, later=True, removable=False)
    _record(b, u, '随机调整 PP 与盾罩', low=low, high=high, pp_total=total)


def after_turn(b, u, v):
    if u.soul == 2059 and u.charges['百天浮世络']:
        _form(b, u)
    elif u.soul in (2089, 2105):
        _reroll(b, u)


def used(b, c):
    u, v = c.user, c.target
    if not v.hp or v is not b.enemy(u) or v.entries != c.target_entry:
        return
    if u.soul == 2059 and u.charges['怀生菩怜态']:
        # 478 is a use effect, independent of the move's hit. Sort the
        # 16 glossary weaknesses before drawing to avoid hash-seed drift.
        status = b.rng.choice(sorted(WEAK))
        applied = b.inflict(u, v, status)
        if not applied:
            for ally in b.teams[u.side]:
                if ally is not u and ally.hp and not ally.memory['消逝']:
                    b.heal(ally, 99, skill=False)
        _record(b, u, '怀生菩怜态', status=status, applied=applied)
    elif u.soul in (2089, 2105) and not (c.invalid or c.missed or c.hit_muted):
        lost = c.move.pp - u.pp[c.id]
        if lost >= 5:
            applied = b.inflict(u, v, '神游')  # 305, expiry handled by conditions
            _record(b, u, '尝试附加神游', lost_pp=lost, applied=applied)
        elif lost > 0 and v.temp['选择技能'] and v.temp['选择编号'] in v.pp:
            b.pp(v, -lost, [v.temp['选择编号']])
            _record(b, u, '削减所选技能 PP', lost_pp=lost)
