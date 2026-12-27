"""J reactions after actual HP loss and before a lethal deduction (rule 5)."""

CLAUSES = {
    (29457, 855, (200,)): ('hit', 'after_damage'),
    (35796, 855, (100,)): ('hit', 'after_damage'),
    (19102, 864, (1, 2)): ('verdict', 'after_damage'),
    (38540, 864, (1, 2)): ('verdict', 'after_damage'),
    (37202, 1068, (3, 1)): ('hit', 'lethal_damage'),
}
_RETURN = '未击败反弹伤害'
_RETAIN = '致死保留体力'


def hit(b, c, eid, args):
    if eid == 855:
        # One charge per source. Reapplying refreshes it, leaving clears it.
        c.user.charges[f'{c.id}·下次伤害反馈'] = 1
    elif eid == 1068:
        c.user.give(_RETAIN, args[0], c.id, later=True)
    else:
        return False
    return True


def verdict(b, c, eid, args, ko):
    # Glossary 327. Defeat is settled only at the end of the turn.
    if eid != 864 or ko:
        return False
    c.user.give(_RETURN, args[0], c.id, later=True)
    return True


def _recipient(u, v, c):
    # Damage need not come from an attack. The dispatcher verifies the
    # current pair even for packets without a Cast.
    return c is None or (not c.bonus and c.user is v and c.target is u
                         and c.user_entry == v.entries and c.target_entry == u.entries)


def after_damage(b, u, v, sid, eid, args, kind, loss, c, reflected):
    # 580, 818, 855 and 864 share SeerAPI skill_effect_type_tag 51801 (反伤).
    # As for 580, use percentage damage and stop a second bounce (321, 409).
    # Helper 169. Only a positive attack loss spends 855, before re-entry.
    if (kind != '攻击' or reflected or loss <= 0 or not u.hp or not v.hp
            or (c is not None and not b._current_attack(c, v, u))):
        return False
    if eid == 855 and u.spend(f'{sid}·下次伤害反馈'):
        amount, reason = loss * args[0] // 100, '下次伤害反馈'
    elif eid == 864 and u.value(_RETURN) == sid:
        amount, reason = loss // args[1], _RETURN
    else:
        return False
    return bool(amount and b.damage(u, v, amount, '百分比', reflected=True, reason=reason))


def lethal_damage(b, u, v, sid, eid, args, kind, amount, c):
    # Tag 37677 (免死), glossaries 363/366. Retention follows absorption
    # and sharing, on every lethal packet including true damage.
    if (eid == 1068 and amount >= u.hp > 0 and u.value(_RETAIN) == sid
            and _recipient(u, v, c)):
        return max(0, u.hp - args[1])
    return amount
