"""Rules 5 group L. The provider verifies each skill, slot and argument tuple."""


def priority(b, u, mid, eid, args) -> int:
    if (eid != 2143 or mid != 37810 or u.uid != 3886 or mid not in u.skills
            or '束缚' in u.status or u.value('失先')):
        return 0
    # For 37810 neither of 3886's soulmarks (1155/1971) nor another clause
    # adds priority. Match Battle.priority before opponent-specific overrides.
    value = u.skills[mid].priority + u.value('先制') - u.value('降先制') + u.value('登场先制')
    if u.charges['后继技能强化']:
        value += u.marks['后继技能先制']
    value += u.temp['先制'] + ('超频' in u.status) + bool(u.value('觉醒'))
    value += u.value('攻击先制') + u.temp['攻击先制'] + 2*bool(u.charges['攻击先制'])
    return max(0, -value)


def _first_attack(c):
    return (c.id == 37357 and c.first and not c.bonus and not c.invalid and not c.missed
            and (not c.hit_muted or c.bypass))


def prepare(b, c, eid, args) -> bool:
    if eid != 2152 or not _first_attack(c):
        return False
    # Soul 1845 records the structure at used(), only after the hit check.
    c._trial_2152 = b.turn
    return True


def damage_bonus(b, u, v, sid, eid, args, c):
    # Helper 174. The wording lacks the separate multiplier in glossary 325.
    # A structure gained earlier in this stay cannot activate a new cast.
    if (eid == 2152 and getattr(c, '_trial_2152', None) == b.turn and sid == c.id and _first_attack(c)
            and u is c.user and v is c.target and u.entries == c.user_entry and v.entries == c.target_entry):
        return .5
    return 0


def hit(b, c, eid, args) -> bool:
    u, v = c.user, c.target
    if eid == 2149 and c.first:
        return b.purge(v)
    if eid == 2227 and b.clear_stages(v):
        v.give('禁换', args[0], later=True)
        return True
    if eid == 2406:
        # A single changed stage suffices. Only complete failure costs PP.
        return b.change(v, -args[0]) or bool(b.pp(v, -args[1]))
    if eid == 2407:
        step, amount = args
        deficit = sum(v.pp.values()) - sum(u.pp.values())
        return deficit >= step and bool(b.damage(u, v, deficit//step*amount, '固定'))
    return False
