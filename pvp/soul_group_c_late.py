"""Rule 5 trial callbacks for seven soulmarks, SeerAPI 4c7b35c4."""
from dataclasses import replace
from .catalog import effectiveness
from .soul_group_c_common import active, attack_bonus, current_cast, landed, members, recorder
from .soul_terms import _verified
from .state import CONTROL


_OPHELIA = '唯一存活时登场限一次回满体力和 PP，第五转为本系特攻'
_STARS = '，转化后被击败消回合。晨星授予免控制类异常，每层攻伤增减及固定、百分比减伤 10%，回合结束时减一层'
_MISSING = '后备星命之愿、击败后支援回血及固定、百分比增伤待队伍入口，其余支援、免控同名叠加、免秒杀及第五技能词条'
_STAR_LIMIT = {1901: 4, 1940: 5}
MARKS = {
    1839: (4633, 2238, (1, 3, 1, 1, 200, 1),
           '回合初按对方异常和弱化分判先制、用招后定额吸取、降速和攻击限伤，对方用招后寄生、流血及失败补偿',
           '整招多段累计限伤与其他限伤的独立叠加'),
    1841: (4636, 2242, (30, 50, 25, 3),
           '回合初反转弱化成功回 30%，原无弱化时攻伤提升 50%、承受攻伤减少 25%。被击败后消强、消回合并给存活队友 3 回合必暴',
           '必暴与同名效果并存、期间下场再入及回合初阵亡计时'),
    1845: (4644, 2231, (1, 0),
           '先手命中按四种构造去重，守备缺项减伤与攻击回气，激发增伤与攻击先制。选招无法行动时守备麻痹加盾、激发按最优克制造成伤害',
           '核威强袭并列系别待核，构造实际生效判据与其余词条'),
    1847: (4647, 2235, (3, 3, 50, 35, 25, 50, 100),
           '天敌登场与用攻击后挂星芳之缠，受缠者攻伤减半、受击追加百分比伤害，纯火系解缠真伤，回合初比体力减伤或回合结束后回血',
           '星芳之缠输出降幅按文字暂取 50%，第五参数 25 含义、双系和逐段判定待核'),
    1898: (4697, 2298, (100, 100, 350, 1),
           '命中无异常目标附加失明或失神，已有异常且结算时满 PP 转睡眠，回合结束后回血 350、低于半血下回合先制 +1，高于半血下回合用招时固伤 350',
           '满 PP 的读取时点、已异常且 PP 非满的有争议分支'),
    1901: (4706, 2291, (1, 0), _OPHELIA + '（初始威力 0）' + _STARS, _MISSING),
    1940: (4706, 2344, (1, 0), _OPHELIA + '（初始威力 160），转化后暴击增伤 35% 并叠晨星、被击败随机清一槽 PP'
           + _STARS + '并按余层回血', _MISSING),
}

# Skills 37354 / 28725 / 28726 / 37357 carry hit effects 2149..2152.
# Record eligibility for the soul only. The skill clauses belong to the skill table.
_STRUCTURES = {37354: '构造I', 28725: '构造II', 28726: '构造III', 37357: '构造IV'}


_record = recorder(MARKS)


def _structures(u):
    return sum(bool(u.charges[key]) for key in _STRUCTURES.values())


def _attack_reduction(u, percent):
    # The current engine has a single timed reduction slot, also used by 599.
    # Keep a skill's independent duration and removability if that slot is busy.
    old = u.effects.get('减伤')
    if percent and (not old or old.stop <= u.turn):
        u.give('减伤', 1, percent / 100, removable=False)
        return True
    return False


def _remove_star_grant(u, key):
    old = u.effects.get(key)
    if (getattr(old, '_trial_soul', None) == u.soul and not old.removable
            and old.start == u.turn and old.stop == u.turn + 1):
        u.effects.pop(key)


def _star_bonuses(u):
    # A critical can add a layer after the opening snapshot. Only replace
    # one-turn effects still matching the last grants from this mark.
    percent = u.memory['命运晨星'] * 10
    attack_bonus(u, percent)
    _remove_star_grant(u, '减伤')
    if _attack_reduction(u, percent):
        u.effects['减伤']._trial_soul = u.soul
    if not percent:
        _remove_star_grant(u, '免控制类异常')
    elif '免控制类异常' not in u.effects:
        u.give('免控制类异常', 1, removable=False)
        u.effects['免控制类异常']._trial_soul = u.soul


def _self_support(u):
    return (u.soul in _STAR_LIMIT and u.memory['赫星黎明转化']
            and u.memory['命运晨星'] < _STAR_LIMIT[u.soul])


def _alone(b, u):
    return not any(p is not u and (p.hp or (p.reserve and p.reserve.hp))
                   for p in members(b, u.side))


def enter(b, u, v):
    if not active(b, u, MARKS):
        return
    if u.temp['魂印攻伤百分数']:
        attack_bonus(u, 0)
    if u.soul in _STAR_LIMIT and u.memory['命运晨星']:
        _star_bonuses(u)
    if u.soul == 1847 and v.hp:
        if effectiveness(u.element, v.element) > 1:
            v.give('星芳之缠', MARKS[1847][2][0], removable=False)
            _record(b, u, '天敌登场附加星芳之缠')
    elif u.soul in _STAR_LIMIT and not u.memory['赫星黎明转化'] and _alone(b, u):
        u.memory['赫星黎明转化'] = 1
        b.heal(u, u.maxhp, skill=False)
        b.pp(u, 99)
        # 13747 and 13748 have the same PP, priority, accuracy and ordered
        # effects as 28886. Keep its action/PP key and the shared Skill intact.
        # Glossary 357. The opaque (1, 0) does not encode either attack panel.
        fifth = u.skills[28886]
        # snapshot.fork shares this lookup with the original until a form changes.
        u.skills = u.skills.copy()
        u.skills[28886] = replace(fifth, attack=True, special=True, element=u.element,
                                  power=160 if u.soul == 1940 else 0, crit=.0625)
        _record(b, u, '终梦·赫星黎明转为本系特殊攻击')


def start(b, u, v):
    if not active(b, u, MARKS):
        return
    args = MARKS[u.soul][2]
    if u.soul == 1839 and v.hp:
        power = sum(m.power for m in u.skills.values() if m.attack)
        if not v.status:
            u.give('腐坏先制', 1, args[0], removable=False)
            u.give('腐坏吸取', 1, power, removable=False)
            _record(b, u, f'先制 +{args[0]}，用招后吸取 {power}')
        if not v.down:
            b.change(v, -args[1], ('spe',))
            if power and '承伤上限' not in u.effects:
                u.give('承伤上限', 1, power, removable=False)
                _record(b, u, f'攻击承伤上限 {power}')
    elif u.soul == 1841:
        if u.down:
            reversed_keys = b.reverse_down(u)
            if any(u.stages[key] > 0 for key in reversed_keys):
                b.heal(u, u.maxhp * args[0] // 100, skill=False)
                _record(b, u, '反转弱化后回复')
        else:
            attack_bonus(u, args[1])
            _attack_reduction(u, args[2])
            _record(b, u, '无弱化时提升攻击伤害')
    elif u.soul == 1845:
        count = _structures(u)
        if count < 2:
            _attack_reduction(u, 10 * (len(_STRUCTURES) - count))
            u.give('德莱赫默守备', 1, removable=False)
        else:
            attack_bonus(u, 15 * count)
            u.give('德莱赫默激发', 1, removable=False)
        _record(b, u, f'德莱赫默持有 {count} 种构造')
    elif u.soul == 1847 and v.hp:
        if u.hp > v.hp:
            _attack_reduction(u, args[2])
        elif u.hp < v.hp:
            u.give('星芳回复', 1, args[3], removable=False)
            _record(b, u, '回合结束后回复')
    elif u.soul in _STAR_LIMIT and u.memory['命运晨星']:
        _star_bonuses(u)
        _record(b, u, f'命运晨星 {u.memory["命运晨星"]} 层')


def defeated(b, u, v):
    # Glossary 413. The final retirement still occupies the front slot.
    if (u.soul not in (1841, 1901, 1940) or b.rules_version < 5 or not b.experimental
            or not u.trial_only or (u.uid, u.soul_eid) != MARKS[u.soul][:2]
            or u is not b.front(u.side) or v is not b.enemy(u) or u.hp or not u.out
            or u.reserve or u.memory['消逝'] or u.temp['不触发遗愿'] or u.temp['主动退场']):
        return
    if u.soul == 1841:
        if v.hp:
            b.clear_stages(v)
            if v.hp and v is b.enemy(u):
                b.purge(v)
        # 辛之印记 would grant unrelated immunities. A slot-local grant expires
        # on departure, and a removable critical buff must keep its own clock.
        turns = MARKS[1841][2][3]
        granted = 0
        for ally in members(b, u.side):
            if not ally.hp or ally.out:
                continue
            old = ally.effects.get('必暴')
            if old and old.stop > ally.turn and (old.removable or old.value != 1):
                continue
            ally.give('必暴', turns, later=ally.turn <= b.turn, removable=False)
            granted += 1
        _record(b, u, f'西塔伦被击败，{granted} 名队友获得 {turns} 回合必暴')
    elif v.hp and _self_support(u):
        _wish(b, u, u, v)


def _wish(b, owner, fallen, v):
    # A purge may itself notify both teams. Decide once before any nested
    # response or support check, including one denied by 五行 or 隔绝.
    if fallen.temp['星命之愿判定']:
        return
    fallen.temp['星命之愿判定'] = 1
    if owner is not fallen and not b.bench_target(owner, fallen):
        return
    entry = v.entries
    b.purge(v)
    # 1901's formatted description names only the purge. The PP clear
    # in glossary 346 is also explicit on 1940, not on the base mark.
    if owner.soul == 1940 and v.hp and v is b.enemy(fallen) and v.entries == entry:
        b.pp(v, -99, [b.rng.choice(tuple(v.skills))])
    _support_star(b, owner)
    _record(b, owner, '星命之愿')


def _support_star(b, owner):
    if (not owner.hp or owner.out or owner.memory['消逝']
            or (b.rules_version < 11 and owner.soul == 1901 and owner.memory['赫星黎明转化'])):
        return
    owner.memory['命运晨星'] = min(_STAR_LIMIT[owner.soul], owner.memory['命运晨星'] + 1)
    if owner is b.front(owner.side):
        _star_bonuses(owner)


def _supporter(b, u):
    for owner in members(b, u.side):
        if (not owner.trial_only or not owner.hp or owner.out or owner.soul not in _STAR_LIMIT
                or owner.memory['命运晨星'] >= _STAR_LIMIT[owner.soul]
                or (owner is u and not _self_support(u))):
            continue
        uid, eid, args, *_ = MARKS[owner.soul]
        if (owner.uid, owner.soul_eid) == (uid, eid):
            _verified(owner.soul, eid, args)
            return owner


def _factor(b, owner, *, spend=True):
    # 2236 doubles a numeric benefit, without repeating the support event.
    # 346 dispels turns and clears a slot, it has no doubled variant.
    if b.rules_version < 11 or not owner.memory['赫星黎明翻倍']:
        return 1
    if spend:
        owner.memory['赫星黎明翻倍'] -= 1
    return 2


def _can_receive(b, owner, u):
    return owner is u or b.bench_target(owner, u)


def _recipient(b, u):
    return b.rules_version >= 11 and b.experimental and u.hp > 0 and u is b.front(u.side)


def status_support(b, u):
    """344, 348. Only a newly applied status can start this reaction."""
    if not _recipient(b, u):
        return
    owner = _supporter(b, u)
    if (not owner or owner.memory['宿命支援回合'] == b.turn or not _can_receive(b, owner, u)):
        return
    owner.memory['宿命支援回合'] = b.turn
    n = (100 if owner.soul == 1901 else 140)*_factor(b, owner)
    u.shield += n
    u.cover += n
    _support_star(b, owner)
    _record(b, owner, '宿命之护' if owner.soul == 1901 else '宿命之佑')


def invalid_support(b, c):
    """343, 347. Keep the invalid verdict. Only substitute the attack damage."""
    u, v = c.user, c.target
    if (not c.move.attack or not c.invalid or c.bypass or c.bonus or not _recipient(b, u)
            or not v.hp or v is not b.enemy(u) or v.entries != c.target_entry
            or getattr(c, '_dawn_granted', False)):
        return
    owner = _supporter(b, u)
    if not owner or not _can_receive(b, owner, u):
        return
    c._dawn_granted = True
    c.floor = c.raw = (300 if owner.soul == 1901 else 350)*_factor(b, owner)
    _support_star(b, owner)
    _record(b, owner, '逆命之曦' if owner.soul == 1901 else '逆命之曙')
    c.damage = b.damage(u, v, c.raw, '攻击', cast=c, reason='逆命支援')
    c.limited = c.damage < c.raw


def ally_critical(b, c):
    """350. A transformed user's self-support is handled by damage_bonus/used."""
    u = c.user
    if (not c.crit or c.segment or c.bonus or not _recipient(b, u)
            or c.raw <= 0 or getattr(c, '_morning_star_granted', False)):
        return 0
    owner = _supporter(b, u)
    if not owner or owner is u or owner.soul != 1940 or not _can_receive(b, owner, u):
        return 0
    c._morning_star_granted = True
    value = .35*_factor(b, owner)
    _support_star(b, owner)
    _record(b, owner, '天命之耀')
    return value


def intercept_instant_ko(b, u):
    # A team protection independent of the support cap and the support count.
    if not _recipient(b, u):
        return False
    for owner in members(b, u.side):
        if (owner.uid == 4706 and owner.soul in _STAR_LIMIT and owner.hp and not owner.out
                and not owner.memory['免疫首次秒杀'] and owner.soul_eid == MARKS[owner.soul][1]):
            _verified(owner.soul, owner.soul_eid, MARKS[owner.soul][2])
            owner.memory['免疫首次秒杀'] = 1
            u.charges['免异常'] += 2
            _record(b, owner, '免疫首次秒杀，免疫下两次异常')
            return True
    return False


def carrier_defeated(b, u, v):
    """Glossaries 342, 346, 413. The fallen teammate can be a standard unit."""
    if (b.rules_version < 5 or not b.experimental or b.done or u is not b.front(u.side)
            or v is not b.enemy(u) or u.hp or not u.out or u.reserve or not v.hp
            or u.memory['消逝'] or v.memory['消逝'] or u.temp['主动退场']
            or u.temp['不触发遗愿'] or u.temp['星命之愿判定']):
        return
    if owner := _supporter(b, u):
        _wish(b, owner, u, v)


def carrier_victory(b, u, v):
    """345, 349, 414. After final wishes, before replacing the defeated foe."""
    if (b.rules_version < 5 or not b.experimental or b.done or u is not b.front(u.side)
            or v is not b.enemy(u) or not u.hp or u.out or v.hp or not v.out or v.reserve
            or u.memory['消逝'] or v.memory['消逝'] or v.temp['主动退场']
            or v.temp['不触发遗愿'] or v.temp['终命支援判定']):
        return
    owner = _supporter(b, u)
    if owner is None:
        return
    # A heal may trigger nested effects. Another opponent can fall in this turn.
    v.temp['终命支援判定'] = 1
    if owner is not u and not b.bench_target(owner, u):
        return
    label, percent = ('终命之辉', 30) if owner.soul == 1901 else ('终命之璨', 35)
    b.heal(u, u.maxhp * percent * _factor(b, owner) // 100, skill=False)
    # Provisionally count the support attempt even when recovery is zero.
    _support_star(b, owner)
    _record(b, owner, label)


def action_end(b, u, v):
    if (u.soul != 1845 or b.done or not active(b, u, MARKS)
            or not v.hp or v is not b.enemy(u) or v.memory['消逝']
            or not u.acted or not u.temp['行动开始'] or not u.temp['选择技能']
            or u.temp['选择编号'] not in u.skills or u.temp['使用技能'] or u.temp['德莱赫默追击']):
        return
    from . import move_rules
    # Match Battle._execute's inability test. Empty PP alone is a different
    # reason for a chosen skill to go unused. A forced switch clears selection.
    if not (set(CONTROL).intersection(u.status) or u.value('停动')
            or b.annihilated(u) or move_rules.bound(u, v)):
        return
    u.temp['德莱赫默追击'] = 1
    extra_action(b, u, v)


def extra_action(b, u, v):
    if _structures(u) < 2:
        b.inflict(u, v, '麻痹')
        if active(b, u, MARKS):
            u.shield += 300
        if u.soul==1845:
            _record(b, u, '激鸣雷封')
    else:
        # Glossaries 267, 331, 489. Resolve ties in description order.
        # The engine applies the matchup to the original 300 exactly once.
        element = max(('电', '机械', '电机械'), key=lambda name: effectiveness(name, v.element))
        b.element_damage(u, v, 300, element, reason='核威强袭')
        if u.soul==1845:
            _record(b, u, f'核威强袭，{element}系属性伤害')


def extra_damage_bonus(b, u, v, kind):
    """Glossary 351. The caller excludes reflected and bonus-action packets."""
    if (u.soul in _STAR_LIMIT and active(b, u, MARKS) and not b.done and v is b.enemy(u)
            and v.hp and not v.memory['消逝'] and kind in ('固定', '百分比')):
        return u.memory['命运晨星'] / 10


def before_extra_damage(b, u, v, kind, amount):
    if (u.soul in _STAR_LIMIT and active(b, u, MARKS) and v is b.enemy(u)
            and kind in ('固定', '百分比') and amount > 0):
        return amount * (100 - 10 * u.memory['命运晨星']) // 100
    return amount


def blocks_status(b, u, v, status):
    # Glossary 351. This is a pure query for the engine's immunity check.
    # 固有免控 would block all ailments, including non-control effects.
    return bool(u.soul in _STAR_LIMIT and active(b, u, MARKS) and v is b.enemy(u)
                and u.memory['命运晨星'] > 0 and (status in CONTROL or status == '狂信'))


def damage_bonus(b, u, v, c):
    # The strike knows the critical result. Queries, including previews, may
    # repeat and must never generate a star or consume the support.
    if (u.soul == 1940 and active(b, u, MARKS) and v.hp and c.crit
            and _self_support(u) and b._current_attack(c, u, v)):
        return .35 * _factor(b, u, spend=False)
    return 0


def priority_bonus(b, u, mid):
    if not active(b, u, MARKS) or mid not in u.skills:
        return 0
    if u.soul == 1839:
        return u.value('腐坏先制')
    if u.soul == 1845 and u.skills[mid].attack:
        return u.value('德莱赫默激发')
    if u.soul == 1898:
        return u.value('华光先制')
    return 0


def _applied(b, u, v, name):
    # Glossary 319. A conversion to 星赐 is not the requested result.
    before = v.status.get(name, 0)
    return b.inflict(u, v, name) and v.status.get(name, 0) > before


def opponent_used(b, u, c):
    v = c.user
    if u.soul != 1839 or not active(b, u, MARKS) or not v.hp or u is not c.target or not current_cast(b, c):
        return
    down, ailment = bool(u.down), bool(u.status)
    multiplier = 2 if down and ailment else 1
    heal, step = MARKS[1839][2][-2:]
    if down and not _applied(b, u, v, '寄生'):
        b.heal(u, heal * multiplier, skill=False)
        _record(b, u, '寄生未触发，回复体力')
    if ailment and not _applied(b, u, v, '流血'):
        # b.shorten would immediately expire a one-turn ailment.
        for name, stop in u.status.items():
            u.status[name] = max(u.turn + 1, stop - step * multiplier)
        _record(b, u, '流血未触发，缩短自身异常至至少 1 回合')


def tangle_hit(b, u, v, c):
    """Glossary 268. u bears 星芳之缠, v landed this attack. Once per cast."""
    if (b.rules_version < 5 or not b.experimental or b.done or not u.hp or not v.hp
            or u.memory['消逝'] or v.memory['消逝'] or not b._current_attack(c, v, u)
            or getattr(c, '_tangle_checked', False) or c.damage <= 0
            or c.id not in v.skills):
        return
    if not u.value('星芳之缠'):
        # A later recipient callback must not trigger on this cast's fresh mark.
        if v.soul == 1847:
            c._tangle_checked = True
        return
    uid, eid, args, *_ = MARKS[1847]
    owner = next((p for p in members(b, v.side) if p.trial_only and p.soul == 1847
                  and (p.uid, p.soul_eid) == (uid, eid)), None)
    if owner is None:
        return
    _verified(1847, eid, args)
    c._tangle_checked = True
    old = u.effects['星芳之缠']
    pure_fire = v.element == '火'  # The wording does not mention dual types.
    b.damage(v, u, c.damage * args[5] // 100, '百分比', reason='星芳之缠')
    if (pure_fire and u.hp and v.hp and b._current_attack(c, v, u)
            and u.effects.get('星芳之缠') is old):
        u.effects.pop('星芳之缠')
        b.damage(v, u, c.damage * args[6] // 100, '真实', reason='星芳之缠解缠')
        _record(b, owner, '火系攻击解缠')


def used(b, c):
    u, v = c.user, c.target
    if not active(b, u, MARKS) or not current_cast(b, c):
        return
    hit = landed(c, allow_bypass=True)
    if u.soul == 1845 and c.first and c.id in _STRUCTURES and hit and (c.bypass or not c.hit_muted):
        key = _STRUCTURES[c.id]
        if not u.charges[key]:
            u.charges[key] = 1
            _record(b, u, '德莱赫默获得' + key)
    elif (u.soul == 1940 and c.crit and c.raw > 0 and _self_support(u)
          and not getattr(c, '_morning_star_granted', False)
          and b._current_attack(c, u, v)):
        # The engine aggregates critical segments onto the original cast.
        c._morning_star_granted = True
        _factor(b, u)
        u.memory['命运晨星'] += 1
        _star_bonuses(u)
        _record(b, u, '天命之耀，命运晨星 +1')
    if not v.hp:
        return
    if u.soul == 1839 and u.value('腐坏吸取'):
        b.drain(u, v, u.value('腐坏吸取'), '固定', skill=False)
    elif u.soul == 1847 and c.move.attack:
        tangle_hit(b, v, u, c)
        if u.hp and v.hp and current_cast(b, c):
            v.give('星芳之缠', MARKS[1847][2][1], removable=False)
            _record(b, u, '使用攻击后附加星芳之缠')
    elif u.soul == 1898 and hit:
        if not v.status:
            chance = MARKS[1898][2][0 if c.move.attack else 1] / 100
            b.inflict(u, v, '失明' if c.move.attack else '失神', chance=chance)
        elif c.pp_slot in u.skills and u.pp[c.pp_slot] == u.skills[c.pp_slot].pp:
            b.convert_status(v, '睡眠')


def turn_end(b, u, v):
    # Glossary 351. Off-field support events need separate engine hooks.
    if active(b, u, MARKS) and u.soul in _STAR_LIMIT and u.memory['命运晨星'] > 0:
        u.memory['命运晨星'] -= 1
        _star_bonuses(u)
        if u.soul == 1940:
            u.temp['晨星递减'] = u.entries


def after_turn(b, u, v):
    if not active(b, u, MARKS):
        return
    if u.soul == 1845 and u.due_value('德莱赫默守备'):
        b.pp(u, 1, [m.id for m in u.skills.values() if m.attack])
    elif u.soul == 1847 and (amount := u.due_value('星芳回复')):
        b.heal(u, u.maxhp * amount // 100, skill=False)
    elif u.soul == 1898:
        heal, priority = MARKS[1898][2][2:]
        b.heal(u, heal, skill=False)
        if u.low:
            u.give('华光先制', 1, priority, later=True, removable=False)
            _record(b, u, f'下回合技能先制 +{priority}')
        elif u.hp * 2 > u.maxhp:
            u.give('华光附伤', 1, 350, later=True, removable=False)
    elif u.soul == 1940 and u.temp.pop('晨星递减', None) == u.entries and u.memory['命运晨星']:
        b.heal(u, 100 * u.memory['命运晨星'], skill=False)
