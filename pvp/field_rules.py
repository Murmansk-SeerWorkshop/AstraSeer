"""Team and field effects at the boundaries of a turn or a switch."""
from . import ancient, armor, constellation, forest, monica, mystic, star, thunder, warriors
from .peak_terms import params


def initialize_team(b, side):
    if any(p.uid == 3291 for p in b.teams[side]):
        b.party[side]['星皇之佑'] = star.PROTECTION_TURNS


def grant_successor_resistance(b, u):
    """2379. Only a defeat can transfer the armed amount to another slot."""
    if b.rules_version >= 5 and u.trial_only and not u.temp['主动退场']:
        if amount := u.charges.pop('阵亡后继增伤抗', 0):
            b.party[u.side]['后继伤害抗性'] = amount


def successor_defenses(b, u):
    """Prepare both replacements before either entrant can deal damage."""
    if b.rules_version >= 5 and b.experimental and b.party[u.side].pop('后继入魅', 0):
        u.memory['入魅'] = 1
        b.note(u, '入魅')
    if turns := b.party[u.side].pop('后继攻击固定减伤', 0):
        # 821 is a soul effect, outside glossary 313's unnamed skill timers.
        u.give('后继攻击固定减伤', turns, .5, removable=False)
        b.note(u, f'出战前 {turns} 回合攻击和固定伤害减半')
    if amount := b.party[u.side].pop('后继伤害抗性', 0):
        u.charges['后继伤害抗性'] = amount
        b.note(u, f'本次在场伤害抗性提升 {amount}%')


def entered(b, u):
    party = b.party[u.side]
    if b.rules_version >= 11:
        if pair := party.pop('后继双升', None):
            from .catalog import STAGES
            b.change(u, 1, tuple(STAGES[i] for i in pair))
        if party.pop('后继首攻', False):
            u.charges['后继首攻'] = 1
        if healing := party.pop('后继恢复', None):
            u.give('后继恢复', *healing)
    if b.rules_version >= 5 and (uses := party.pop('后继技能强化', 0)):
        u.charges['后继技能强化'] = uses
        u.marks.update(后继技能先制=party.pop('后继技能先制'), 后继攻击倍率=party.pop('后继攻击倍率'))
    if b.rules_version >= 5 and (turns := b.party[u.side].pop('后继必先必暴必中', 0)):
        for key in ('必先', '必暴', '必中'):
            u.give(key, turns)
        b.note(u, f'出战前 {turns} 回合必先、必暴、必中')
    if n := b.party[u.side].pop('后继首招无效', 0):
        u.charges['首招附加失效'] = n
    if b.party[u.side].pop('后继满血', False):
        b.heal(u, u.maxhp)
    if b.party[u.side].pop('后继满气', False):
        b.pp(u, 99)
    if b.rules_version < 6:
        deployment_grants(b, u)
    forest.renew(b, u)
    if n := b.party[u.side].pop('后继封属', 0):
        b.enemy(u).give('封属', n, later=b.enemy(u).acted)
    for _ in range(b.party[u.side].pop('后继回气', 0)):
        used = [s for s in u.pp if u.pp[s] < u.skills[s].pp]
        if used:
            b.pp(u, 1, [b.rng.choice(used)])
    if u.uid == 4766:
        u.marks.update(武道='血', 逆转=False)
        u.memory['衍化次数'] = u.memory['抵挡'] = 0
    if u.lead == '钺' and u.reserve:
        b.cleanse(u)
        b.cleanse(b.enemy(u))
        u.give('固有免控', 2, removable=False)
        u.give('登场先制', 2, 2, removable=False)


def successor_multiplier(b, u, move):
    """707 counts actual skill uses, including attributes, but never bonus segments."""
    if b.rules_version < 5 or u is not b.front(u.side) or not u.spend('后继技能强化'):
        return 1
    multiplier = u.marks['后继攻击倍率']
    if not u.charges['后继技能强化']:
        del u.marks['后继技能先制'], u.marks['后继攻击倍率']
    return multiplier if move.attack else 1


def expire_blessing(b, u):
    if 0 < u.memory['芳馨截止'] <= b.turn:
        del u.memory['芳馨截止']
        b.limit_hp(u, u.maxhp-500, reason='芳馨之祝到期')


def before_start(b, u):
    side = u.side
    if b.rules_version >= 5 and b.experimental:
        for seal in ('攻击失效回合', '属性失效回合'):
            if b.party[side].get(seal, b.turn) < b.turn:
                del b.party[side][seal]
    if b.rules_version >= 5 and 0 < b.party[side].get('全队封属截止', 0) < b.turn:
        del b.party[side]['全队封属截止']
    moon = b.party[side].get('没夜之月', 0)
    if moon >= b.turn:
        b.inflict(u, u, '魇昧', min(5, moon-b.turn+1))
    elif moon:
        del b.party[side]['没夜之月']
        b.cleanse(u, ['魇昧'])


def can_switch(u, v):
    return not any(x.uid == 3311 and x.element == '神灵' for x in (u, v))


def unlocked(u, mid):
    if u.rules_version >= 11 and mid == u.memory.get('解析技能'):
        return False
    return mid != 28328 or u.memory['第五解封']


def free_pp(u, mid):
    return (mid == 38568 or u.uid == 4661 or u.value('觉醒') or u.memory['宁界之律']
            or (u.uid == 3311 and u.element == '神灵'))


def transfer(b, old, entering, replacement):
    prayer = old.marks.pop('星祈', 0)
    if entering or replacement:
        prayer = 0
    stacks = old.memory.pop('荒古之慑', 0)
    # Bind both teams' old marks before either entry hook. New marks
    # created by an entry must wait for the following switch.
    penalties = {}
    if b.rules_version >= 5:
        party = b.party[old.side]
        for key in ('后继体力上限削减', '后继削减分母', '后继吸取分母'):
            if key in party:
                penalties[key] = party.pop(key)
    return prayer, stacks, penalties


def deployment_grants(b, u, prayer=0):
    """1702, 1911. Receive the departing unit's grants before entry damage."""
    u.shield += b.party[u.side].pop('后继护盾', 0)
    u.cover += b.party[u.side].pop('后继护罩', 0)
    if prayer:
        b.heal(u, prayer)


def deployment_costs(b, u, penalties, stacks=0):
    """67, 883, 840, 468 apply to the incoming unit before post-deployment summons."""
    if n := b.party[u.side].pop('龙神惩戒', 0):
        b.limit_hp(u, u.maxhp*(10-n)//10, reason='龙神惩戒')
    if penalty := penalties.get('后继体力上限削减'):
        b.limit_hp(u, u.maxhp*(100-penalty)//100, reason='后继体力上限削减')
        b.note(u, f'体力上限降至 {u.maxhp}')
    if divisor := penalties.get('后继削减分母'):
        b.limit_hp(u, u.maxhp*(divisor-1)//divisor, reason='击败后削减体力上限')
        b.note(u, f'体力上限削减 1/{divisor}，降至 {u.maxhp}')
    if divisor := penalties.get('后继吸取分母'):
        # 840 and glossaries 323, 356, 386. The user's side owns the
        # drain, so use the living front after both switches.
        source = b.enemy(u)
        if source.hp and u.hp:
            b.note(source, f'吸取对方出战精灵最大体力的 1/{divisor}')
            b.drain(source, u, u.maxhp//divisor)
    if stacks:
        b.damage(b.enemy(u), u, max(90*stacks, u.maxhp*9//100), '固定')


def switched(b, u, transfer, entering, replacement):
    side = u.side
    prayer, stacks, penalties = transfer
    if b.rules_version < 6:
        if prayer:
            b.heal(u, prayer)
        deployment_costs(b, u, penalties, stacks)
    if b.party[side].pop('继任臣服', False):
        b.inflict(b.enemy(u), u, armor.NEXT_STATUS, later=not replacement)
    elif not entering and not replacement and armor.active(b, side, '切换臣服'):
        b.inflict(b.enemy(u), u, armor.SWITCH_STATUS, chance=armor.SWITCH_CHANCE, later=True)


def finish_conditions(b, side):
    if (b.rules_version >= 6 and b.party[side].get('星皇之佑')
            and not (b.rules_version >= 13 and b.front(side).reserve)):
        b.party[side]['星皇之佑'] -= 1
    for p in b.teams[side]:
        if p.memory['蚩庸之锁'] and b.front(1-side).uid != 4676:
            p.memory['蚩庸之锁'] -= 1


def action_end(b, u):
    if b.enemy(u).temp.pop('初选', 0):
        ancient.gain(b, b.enemy(u))
    if b.rules_version < 6:
        gift(b, u)


def gift(b, u):
    # 407 is after the action has ended, outside 405's healing restriction.
    if u.hp and b.star_aid(u):
        star_user = next((p for p in b.members(u.side) if p.uid == 3291), None)
        # The summoned emperor provides the passive, without a bench body.
        if star_user is None or star_user is u or b.bench_target(star_user, u):
            b.heal(u, u.maxhp*(2 if u.reserve else 1)//star.GIFT_DIVISOR, skill=False)


def battle_end(b, u):
    if u.uid == 4766 and '武道' in u.marks:
        b.heal(u, u.maxhp*(2 if u.marks['武道'] == '血' else 1)//warriors.GAIA_HEAL, skill=False)


def turn_end(b, u):
    side = u.side
    if u.value('圣甲气魄'):
        b.damage(u, b.enemy(u), u.value('圣甲气魄'), '固定')
    if u.value('心朽'):
        b.change(b.enemy(u), mystic.DECAY_AMOUNT, mystic.DECAY_KEYS)
    if u.value('龙寤'):
        b.damage(u, b.enemy(u), params(38075, 793)[2], '固定')
    if u.value('反馈'):
        for key, n in b.clear_stages(u, False).items():
            b.change(b.enemy(u), -n, (key,))
    if b.rules_version < 6 and not u.reserve and b.party[side].get('星皇之佑'):
        b.party[side]['星皇之佑'] -= 1


def after_turn(b, side):
    u = b.front(side)
    if b.rules_version >= 5 and u.uid == 3711 and u.hp:
        # 1909 and glossary 329. Same clock as the other 1909 users.
        monica.reprise(b, u)
    if b.rules_version >= 6:
        # 266 and 568 both settle at 329, before the death and victory checks.
        team_phase(b, side)
    elif not b.legacy_replay:
        # glossary_entry/568. Consume pending 辰律 even if 雷伊 is on the bench.
        thunder.team_phase(b, side)


def team_phase(b, side):
    thunder.team_phase(b, side)
    if b.party[side].get('星执者'):
        constellation.spend(b, b.front(side), recovery=True)


def defeated_at(b, u):
    side = u.side
    if b.rules_version >= 6 and u.memory['曝'] and not u.temp['主动退场']:
        # 307 and 239. The unit is absent before either death hook can fire.
        u.memory['消逝'] = 1
        u.maxhp = 0
        b.note(u, '曝使被击败效果失效并消逝')
    if b.party[side].get('星执者') and u.uid != 4643:
        b.party[side]['星执者'] += 300
