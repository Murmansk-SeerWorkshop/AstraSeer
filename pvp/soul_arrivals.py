"""Rule 11. SeerAPI 4c7b35c4. Entry, carry, and next-entrant effects."""

from .catalog import STAGES, skill
from .terms import references, trigger_tag

# (owner, soul EID, ordered arguments, implemented text, verification boundary)
MARKS = {
    796: (
        3488,
        1083,
        (150, 250, 100, 1),
        '首次命中前吸取 150、后续 250。使用过技能后击败对手，吸强并向后继转弱，未吸取则后继害怕',
        '跨回合间接击败归属、入场前体力已为零及吸取取整待核',
    ),
    1859: (
        4657,
        2254,
        (50, 100, 50, 50, 100, 50, 1),
        '登场吸盾罩。双刃按携带的日轮和月轮调整概率，必中攻击联动冰封、焚烬和当回合攻防。出招后对异常目标消耗双盾附伤',
        '双轮同带相抵、暖雪与其他免疫的先后及护盾被无视时的判定待核',
    ),
}

# The only legal zero-PP cases here are passive equipment. They remain in
# the five-slot loadout and do not become legal moves via a global waiver.
PASSIVE = {37429: (1,), 28764: (2,)}
GHOST = {25803: ('邪灵', 38462), 25415: ('神秘', 38463)}


def carries(u, sid, eid, args):
    if (
        sid not in u.skills
        or trigger_tag(eid) != 'iconInherent'
        or type(sid) is not int
        or type(eid) is not int
    ):
        return False
    rows = references()['skills'].get(str(sid), ())
    found = [row[1] for row in rows if isinstance(row, list) and len(row) == 2 and row[0] == eid]
    return found == [list(args)] and all(type(n) is int for n in found[0])


def passive(u, sid):
    return u.uid == 4657 and sid in PASSIVE and carries(u, sid, 2190, PASSIVE[sid]) and u.skills[sid].pp == 0


def ghost_enter(b, u):
    if u.uid != 3488 or not carries(u, 29402, 2545, ()):
        return
    equipped = GHOST.keys() & u.skills.keys()
    if len(equipped) != 1:
        return
    (source,) = equipped
    u.charges['黄泉妖偈'] = source
    b.override_element(u, GHOST[source][0])
    # Glossaries 544 / 545. Test whether all PP were full BEFORE restoring.
    if source == 25415:
        b.enemy(u).give('属性命中失效', 1)
    elif all(u.pp[mid] >= m.pp for mid, m in u.skills.items()):
        for ally in b.members(u.side):
            if ally.hp:
                b.heal(ally, 100, skill=False)
    else:
        b.pp(u, 1)
    if b.ledger is not None:
        b.ledger.rule(
            b,
            u,
            '幽迹之秘' if source == 25415 else '冥妖之悼',
            True,
            source_skill=29402,
            seerapi=[dict(effect_id=2545, args=[])],
        )


def fifth(b, u, mid):
    """Return a replacement only. Leave PP, command IDs and replay slots intact."""
    if (
        b.rules_version < 11
        or not b.experimental
        or u.uid != 3488
        or not u.hp
        or u is not b.front(u.side)
        or mid not in u.skills
        or not u.skills[mid].fifth
    ):
        return
    form = u.charges['黄泉妖偈']
    if form in GHOST and form in u.skills:
        new = GHOST[form][1]
        if new != mid:
            return skill(3488, new, experimental=True)


def converted(b, c):
    return (
        c.user.uid == 3488
        and c.original_id is not None
        and c.id in (38462, 38463)
        and c.move == fifth(b, c.user, c.original_id)
    )


def _ghost_impact(b, u, v, c):
    if c.bonus or c.segment or c.pp_slot not in u.skills or not v.hp:
        return
    first, later = MARKS[796][2][:2]
    amount = later if u.memory['妖姬已吸取'] else first
    u.memory['妖姬已吸取'] = 1
    u.charges['妖姬已用招'] = 1
    b.drain(u, v, amount, '固定', skill=False)


def _ghost_use(b, u, v, c):
    if not c.bonus and c.pp_slot in u.skills:
        u.charges['妖姬已用招'] = 1


def _ghost_victory(b, u, v):
    if not u.charges['妖姬已用招']:
        return
    if u.temp['使用技能']:
        u.memory.pop('妖姬已吸取', None)
    levels = {k: value for k, value in v.stages.items() if value > 0}
    stolen = bool(levels) and b.steal(u, v)
    if b.choices(v.side):
        # Party state is read by both the replay and the text renderer. Keep
        # scalar amounts and consume on the next actual entry, even after a swap.
        if stolen:
            for key, value in levels.items():
                b.party[v.side]['冥妖弱化' + key] = value
        else:
            b.party[v.side]['冥妖害怕'] = 1


def successor(b, u):
    from .trial_corona import recipient

    side = b.party[u.side]
    recipient(b, u, side)
    from .soul_wings import recipient as wing_recipient

    wing_recipient(b, u, side)
    if n := side.pop('砥砺盾', 0):
        u.shield += n
        u.charges['砥砺盾'] = n
    for stat, n in zip(STAGES, side.pop('遗赠等级', ())):
        if n:
            b.change(u, n, (stat,))
    if side.pop('冥妖害怕', 0):
        b.inflict(b.enemy(u), u, '害怕')
    for key in STAGES:
        value = side.pop('冥妖弱化' + key, 0)
        if value:
            b.change(u, -value, (key,))


def warm_snow(b, u, status):
    # Glossary 484. Store on the team. A partial final stack also blocks.
    if b.rules_version < 11 or not b.experimental or status not in ('烧伤', '焚烬', '冻伤', '冰封'):
        return False
    team = b.party[u.side]
    size = team.get('暖雪', 0)
    if not size:
        return False
    team['暖雪'] = max(0, size - 50)
    b.note(u, f'暖雪免疫{status}，消耗 {min(50, size)} 片')
    return True


def _blades_enter(b, u, v):
    u.shield += b.clear_shield(v)
    u.cover += b.clear_cover(v)


def _blade(b, u, v, c, fire):
    if not c.move.attack or c.bonus or not v.hp:
        return False
    # 2197 grants a move-level guarantee while a cover remains. The passive
    # does not turn high accuracy, or an unrelated status, into this clause.
    if not c.move.sure and not (c.user.cover and c.id == 37431 and carries(c.user, 37431, 2197, ())):
        return False
    if not (b.effective_shield(u) if fire else u.cover):
        return False
    # 2190 parameters 1/2 are modes, not percentage values. Glossaries
    # 482 and 483 distinguish an ordinary increase from an extra multiplier.
    delta = (int(passive(u, 37429)) - int(passive(u, 28764))) * 50
    extra = 50 if carries(u, 38296, 2424, ()) else 0
    args = MARKS[1859][2]
    base, chance, rate = args[3:6] if fire else args[:3]
    if not b.chance((base + extra + (delta if fire else -delta)) / 100):
        return False
    b.inflict(u, v, '焚烬' if fire else '冰封', chance=chance / 100)
    if fire:
        u.temp['灼掠之刃'] = rate / 100
    else:
        u.temp['霜浮之刃'] = rate / 100
    return True


def _blades_use(b, u, v, c):
    return _blade(b, u, v, c, True)


def _blades_foe(b, u, v, c):
    return _blade(b, u, v, c, False)


def _blades_bonus(b, u, v, c):
    return u.temp['灼掠之刃']


def _blades_used(b, c):
    u, v = c.user, c.target
    if (
        not c.move.attack
        or c.bonus
        or not u.hp
        or not v.hp
        or not v.status
        or b.enemy(u) is not v
        or v.entries != c.target_entry
    ):
        return
    spent = b.consume_shield(u) + b.clear_cover(u)
    if spent:
        b.damage(u, v, spent, '固定', reason='浮掠双刃')


HOOKS = {
    796: dict(use=_ghost_use, before_impact=_ghost_impact, post_ko=_ghost_victory),
    1859: dict(
        enter=_blades_enter,
        use=_blades_use,
        opponent_use=_blades_foe,
        damage_bonus=_blades_bonus,
        used=_blades_used,
    ),
}
