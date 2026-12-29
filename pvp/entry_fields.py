"""Rule 10. Team fields from glossary 306 and 420–425."""
from .catalog import STAGES
from .terms import references, skill_args


def tree_sources(refs):
    # Decline the carried effect if a linked move is missing, reordered,
    # conflicted or has different arguments in a later data snapshot.
    skills = refs['skills']
    return (not any(sid in refs['conflicts'] for sid in ('22517', '19461'))
            and skills.get('22517') == [[5, [3, 100, -2]], [5, [4, 100, -1]]]
            and skills.get('19461') == [[450, [100, 200]], [683, [100, 200]]])


def _record(b, u, label, **detail):
    b.note(u, label)
    if b.ledger is not None:
        b.ledger.rule(b, u, '试验·场地·'+label, True, **detail)


def curtain(b, u, colour):
    """Use the curtain that existed when the current entry group arrived."""
    if not colour or not u.hp:
        return
    if colour == 1:
        paid = b.damage(u, u, u.hp//100, '真实', reason='白幕')
        _record(b, u, '白幕', damage=paid)
    elif colour == 2:
        ranks = [(v, k) for k, v in u.resist.items()
                 if v > 0 and k not in ('固定', '百分比', '暴击')]
        if ranks:
            top, status = max(ranks)
            if sum(v == top for v, _ in ranks) == 1:
                # reset_field discards charges, while the build stays untouched.
                u.charges['红幕抗性·'+status] = 20
                _record(b, u, '红幕', status=status, amount=20)
    elif colour == 3:
        _record(b, u, '蓝幕', applied=b.inflict(u, u, '砥砺', from_field=True))
    elif colour == 4:
        u.give('黄幕抵暴', 2, removable=False)
        _record(b, u, '黄幕', turns=2)
    elif colour == 5:
        rage = b.inflict(u, u, '狂暴', from_field=True)
        if not rage:
            u.give('黑幕降伤', 3, removable=False)
        _record(b, u, '黑幕', rage=rage)


def _owner(b, side):
    # Keep only an integer in party: saved steps must not share a mutable field.
    slot = b.party[side].get('苍茫树海')
    if slot:
        return b.teams[side][slot-1]


def enter_trees(b, u):
    if u.uid != 3739 or not u.hp or 29211 not in u.skills or _owner(b, u.side):
        return
    from .trial_effects import has
    if not has(29211, 2190, rules_version=b.rules_version):
        return
    cap = u.maxhp*21//100
    if not cap:
        return
    b.party[u.side]['苍茫树海'] = u.slot+1
    u.memory['树海临时上限'] = cap
    b.limit_hp(u, u.maxhp + cap, src=u, reason='苍茫树海')
    # 2190[11] specifies recovery, so anti-healing and recovery caps apply.
    gain = b.heal(u, cap)
    _record(b, u, '苍茫树海', linked_skill=29211, eid=2190, args=[11], cap=cap, healed=gain)


def true_loss(b, u):
    if u is b.front(u.side) and _owner(b, u.side):
        v = b.enemy(u)
        if v.hp:
            b.purge(v)
            b.clear_stages(v)


def opponent_used(b, c):
    if c.bonus:
        return
    tree = _owner(b, c.target.side)
    if not tree:
        return
    if tree.hp and c.power > 0:
        b.damage(c.user, tree, c.power, '真实', reason='苍茫树海')
    # Trigger the two verified clauses of 22517 in order, without an extra
    # selection, PP cost or "used" signal. Being unable to act skips this event.
    v = b.front(c.user.side)
    for _ in range(tree.memory['树海临时上限']//210):
        if v.hp and b.enemy(v).hp:
            for _, (key, _, amount) in references()['skills']['22517']:
                b.change(v, amount, (STAGES[key],))
            _record(b, b.enemy(v), '苍茫之森', linked_skill=22517)


def turn_end(b, u):
    tree = _owner(b, u.side)
    if not tree:
        return
    if tree.hp:
        b.pp(tree, 2)
    # 306 specifies a linked trigger for the active ally. Only the listed
    # recovery and fixed damage are applied. A separate attack is unconfirmed.
    for _ in range(tree.memory['树海临时上限']//210):
        if u.hp:
            gain = b.heal(u, b.rng.randint(*skill_args(19461, 450, 2)))
            foe = b.enemy(u)
            loss = (b.damage(u, foe, b.rng.randint(*skill_args(19461, 683, 2)),
                             '固定', reason='灵魂指引') if foe.hp else 0)
            _record(b, u, '灵魂指引', linked_skill=19461, healed=gain, damage=loss)


def after_turn(b, side):
    tree = _owner(b, side)
    if not tree:
        return
    cap = tree.memory['树海临时上限']
    if tree.hp and b.present(tree) and tree.hp > tree.maxhp - cap:
        return
    del b.party[side]['苍茫树海']
    del tree.memory['树海临时上限']
    if tree.maxhp and b.present(tree):
        b.limit_hp(tree, tree.maxhp - cap, src=tree, reason='苍茫树海消失')
    _record(b, tree, '苍茫树海消失', cap=cap)
