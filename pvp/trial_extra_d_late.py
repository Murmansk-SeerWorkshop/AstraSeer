"""Rule-5 D clauses with source-bound triggers. See SeerAPI 4c7b35c4."""
from .terms import status_name
from .trial_extra_a_common import clear_pp


CLAUSES = {
    (37385, 1202, (200, 1, 300)): ('hit', 'incoming_damage'),
    (31537, 1282, (500,)): ('hit', 'missed'),
    (33403, 1479, (3,)): 'hit',
    (34905, 1479, (3,)): 'hit',
    (37123, 1510, (2, 100, 2)): ('hit', 'enemy_entry'),
    (38101, 1663, (5,)): ('verdict', 'enemy_entry'),
    (28881, 1937, (240,)): ('hit', 'leave'),
    (38102, 1937, (350,)): ('hit', 'leave'),
    (28989, 2270, (1, 100, 0)): ('hit', 'opponent_use', 'opponent_used'),
}

_REDUCE = '星光·克制抵减'
_SWITCH = '环纹锁定'
_CLEAR_PP = '极武棱杀·后继清气'
_SHIELD = '主动离场护盾来源'
_GUARD = '赫星千年·免攻麻痹'


def _sacrifice(b, u, v, turns):
    if not u.hp or u.reserve:
        return False
    b.sacrifice(u)
    b.clear_stages(v)
    b.purge(v)
    b.clear_shield(v)
    b.clear_cover(v)
    if v.uid == 2987 and v.soul in (372, 574) and v.memory['神耀能量']:
        # Clear all tier protections together, including four-layer 免固定.
        from .soul_group_a_early import _set_energy
        _set_energy(b, v, 0)
    if v.uid == 3711 and v.soul == 987:
        v.memory.pop('自然祝福', None)  # Distinct from 宁界之律 and 琼华之庇.
    # As for 753, a first-action sacrifice interrupts the turn. This seal
    # belongs to the opponent on the field, not the whole opposing party.
    v.give('封属', turns, later=True)
    return True


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1202 and c.damage < args[0]:
        u.charges[_REDUCE] = args[1]
    elif eid == 1282:
        return bool(b.damage(u, v, args[0], '固定'))
    elif eid == 1479:
        return _sacrifice(b, u, v, args[0])
    elif eid == 1510:
        # The active-switch window for this turn has already closed.
        u.give(_SWITCH, args[0], c.id, later=True)
    elif eid == 1937:
        u.charges[_SHIELD] = c.id
    elif eid == 2270:
        u.charges['免攻'] = max(u.charges['免攻'], args[0])
        u.charges[_GUARD] = c.id
    else:
        return False
    return True


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    # As in 1226, this hook sees individual positive packets before shields.
    if eid == 1202 and kind == '攻击' and amount > 0 and u.spend(_REDUCE):
        return max(0, amount-args[2])
    return amount


def _attack(c, user, target):
    # May be missed or invalid, so b._current_attack would reject these casts.
    return (c is not None and not c.bonus and c.move.attack and c.user is user
            and c.target is target and c.id in user.skills
            and c.user_entry == user.entries and c.target_entry == target.entries)


def missed(b, u, v, sid, eid, args, c):
    # As with 1101, an actual miss is distinct from invalidation or a
    # suppressed hit clause. Death here is not a voluntary sacrifice.
    if (eid != 1282 or not _attack(c, u, v) or c.id != sid or not c.missed
            or c.invalid or c.bypass or c.hit_muted or not u.hp):
        return False
    b.set_hp(u, 0, '归零', src=u, reason='亡魂撕裂未命中')
    return True


def leave(b, u, v, sid, eid, args, reason):
    if eid != 1937 or u.charges[_SHIELD] != sid:
        return False
    del u.charges[_SHIELD]
    if reason != '主动' or not u.hp:
        return False
    party = b.party[u.side]
    party['后继护盾'] = party.get('后继护盾', 0) + args[0]
    return True


def verdict(b, c, eid, args, ko):
    u, v = c.user, c.target
    if (eid != 1663 or not ko or v.hp or v.reserve or v.temp['主动退场']
            or not u.hp or b.enemy(u) is not v):
        return False
    # As for 2027, bind the defeated body and the incoming turn. A manual
    # replacement may be pending, and may choose any surviving party member.
    v.temp[_CLEAR_PP] = u.turn + 1
    u.charges[_CLEAR_PP] = c.id
    return True


def enemy_entry(b, u, v, sid, eid, args):
    slot = b.previous[v.side]
    if slot is None or slot == v.slot or not v.hp:
        return False
    previous = b.teams[v.side][slot]
    if eid == 1510:
        if (u.value(_SWITCH) != sid or b.phase not in ('切换', '登场时') or not v.temp['已切换']
                or not previous.hp or not b.chance(args[1]/100)):
            return False
        from .dragon import random_status
        random_status(b, u, v, args[2])
        return True
    if (eid != 1663 or u.charges[_CLEAR_PP] != sid or not previous.out
            or previous.hp or previous.temp['主动退场'] or not previous.temp['已判被击败']
            or previous.temp[_CLEAR_PP] != u.turn):
        return False
    del u.charges[_CLEAR_PP]
    return clear_pp(b, v, args[0])


def opponent_use(b, u, v, sid, eid, args, c):
    # Only the engine may spend 免攻. Snapshot the pending charge on this
    # particular enemy attack, without rolling or firing an effect yet.
    if (eid == 2270 and _attack(c, v, u) and u.charges[_GUARD] == sid
            and u.charges['免攻'] and not u.value('免攻')):
        c._trial_2270 = (sid, u.charges['免攻'])
    return False


def opponent_used(b, u, v, sid, eid, args, c):
    if eid != 2270 or not _attack(c, v, u):
        return False
    source, count = c.__dict__.pop('_trial_2270', (None, 0))
    if (source != sid or u.charges[_GUARD] != sid
            or u.charges['免攻'] >= count or not c.invalid or not c.blocked or c.pierce):
        return False
    del u.charges[_GUARD]
    return b.inflict(u, v, status_name(args[2]), chance=args[1]/100, later=True)
