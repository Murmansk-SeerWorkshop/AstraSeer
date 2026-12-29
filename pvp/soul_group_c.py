"""Rule 5 trial soulmarks for owners 4364–4706. Registration lives upstream."""
from . import soul_group_c_early, soul_group_c_late, soul_group_c_middle, soul_group_c_special
from .soul_fire import matches_status
from .soul_group_c_common import active, current_cast, members, recorder
from .soul_terms import _verified


_GROUPS = (soul_group_c_early, soul_group_c_middle, soul_group_c_late)
_MODULE = {sid: group for group in _GROUPS for sid in group.MARKS}
MARKS = {sid: group.MARKS[sid] for sid, group in _MODULE.items()}
if len(MARKS) != sum(len(group.MARKS) for group in _GROUPS):
    raise ValueError('C 组魂印编号重复')
_record = recorder(MARKS)


def _handler(u, name):
    # 1588 and 2080 share both owner and EID. Route by mark, then validate
    # the battle and participants in the subgroup, also for its direct tests.
    return getattr(_MODULE.get(u.soul), name, None)


def _phase(name, b, u, v, *payload):
    handler = _handler(u, name)
    if (handler and b.rules_version >= 5 and b.experimental and u.trial_only
            and (u.uid, u.soul_eid) == MARKS[u.soul][:2] and u is b.front(u.side)
            and b.enemy(u) is v and not u.memory['消逝']
            and (u.hp or name in ('defeated', 'leave', 'opponent_action_end'))):
        return handler(b, u, v, *payload)


def initialize(b, u, v):
    """Before either entry, including a verified owner on the bench."""
    handler = _handler(u, 'initialize')
    if (handler and b.experimental and b.rules_version >= 5 and b.phase == '开局'
            and u.trial_only and not u.entries and u.hp and not u.memory['消逝']
            and u in b.teams[u.side] and b.enemy(u) is v
            and (u.uid, u.soul_eid) == MARKS[u.soul][:2]):
        return handler(b, u, v)


def enter(b, u, v):
    _phase('enter', b, u, v)


def enemy_entry(b, u, v):
    return _phase('enemy_entry', b, u, v)


def start(b, u, v):
    _phase('start', b, u, v)


def finish(b, u, v):
    _phase('finish', b, u, v)


def turn_end(b, u, v):
    _phase('turn_end', b, u, v)


def after_turn(b, u, v):
    _phase('after_turn', b, u, v)


def defeated(b, u, v):
    if not u.hp and not u.reserve and not u.temp['不触发遗愿']:
        return _phase('defeated', b, u, v)


def opponent_use(b, u, v, c):
    return _phase('opponent_use', b, u, v, c)


def action_end(b, u, v):
    return _phase('action_end', b, u, v)


def opponent_action_end(b, u, v):
    return _phase('opponent_action_end', b, u, v)


def leave(b, u, v, reason):
    return _phase('leave', b, u, v, reason)


def damage_bonus(b, u, v, c):
    return _phase('damage_bonus', b, u, v, c)


def before_extra_damage(b, u, v, kind, amount):
    return _phase('before_extra_damage', b, u, v, kind, amount)


def selected(b, u, v, command, opposing_command):
    if u.soul == 1764:
        soul_group_c_special.selected(b, u, v, command, opposing_command)


def priority_bonus(b, u, mid):
    handler = _handler(u, 'priority_bonus')
    return handler(b, u, mid) if handler else 0


def prepare(b, c):
    if handler := _handler(c.user, 'prepare'):
        handler(b, c)


def used(b, c):
    if handler := _handler(c.user, 'used'):
        handler(b, c)


def opponent_used(b, u, c):
    if handler := _handler(u, 'opponent_used'):
        handler(b, u, c)


def verdict(b, c, ko):
    handler = _handler(c.user, 'verdict')
    if handler and (c.bypass or not (c.invalid or c.missed)):
        handler(b, c, ko)


def pending_damage(b, u, v, kind, amount, c):
    """Final loss after shields and conversion. True damage keeps its old behavior."""
    return _phase('pending_damage', b, u, v, kind, amount, c)


def blocks_status(b, u, v, status):
    """Pure pre-application check. status_immunity is an after-the-fact event."""
    if u.soul == 1764:
        return (active(b, u, MARKS) and b.enemy(u) is v and u.memory['形态'] == 0)
    return _phase('blocks_status', b, u, v, status)


def blocks_heal(b, u, v):
    """1829. Query the opposing passive at actual recovery, including drains."""
    return (u.soul == 1829 and active(b, u, MARKS) and v is b.enemy(u)
            and v.hp > 0 and not v.memory['消逝'] and matches_status(b, v, '烧伤'))


def marked_attack(b, u, v, c):
    """After aggregate attack damage, before refreshing marks of this hit."""
    soul_group_c_early.marked_attack(b, u, v, c)
    soul_group_c_special.marked_attack(b, u, v, c)
    soul_group_c_late.tangle_hit(b, u, v, c)


def prevent_removal(b, u, v, kind, opponent_selected=None):
    """A real removal attempt, not a damage preview. The choice is side-specific."""
    return soul_group_c_special.prevent_removal(b, u, v, kind, opponent_selected)


def sure_hit(b, u, v, c):
    return _phase('sure_hit', b, u, v, c)


def extra_damage_bonus(b, u, v, kind, direct=False):
    """Old dispatch lacks the real recipient and reflection flag. Fail closed."""
    if direct is True and kind in ('固定', '百分比') and v.hp and not v.memory['消逝']:
        return _phase('extra_damage_bonus', b, u, v, kind)


def priority_cap(b, u, v, own_priority):
    """Maximum opposing priority for a skill vs skill decision, or None."""
    if not active(b, u, MARKS) or v is not b.enemy(u) or not v.hp:
        return
    if u.soul in (1716, 1745) and u.value('迹限先'):
        return u.value('迹限先')
    if u.soul == 1678 and u.value('回合初永昌玺') >= 5:
        return own_priority


def skip_pp_cost(b, u, v, mid):
    """176. Skip the PP debit only. Zero PP does not become a legal choice."""
    return (u.soul == 1638 and active(b, u, MARKS) and b.enemy(u) is v
            and mid in u.skills and u.memory['龙胆'] == 7)


def allow_zero_pp(b, u, v, mid):
    """359. Allow an empty second slot even after a mid-turn PP clear."""
    return (u.soul == 1791 and active(b, u, MARKS) and b.enemy(u) is v
            and len(u.skills) > 1 and tuple(u.skills)[1] == mid)


def skill_use(b, u, v, c):
    """Actual use before accuracy or invalidation, including status skills."""
    if (u.soul != 1898 or not active(b, u, MARKS) or c.user is not u or c.target is not v
            or not v.hp or not current_cast(b, c) or c.id not in u.skills
            or not u.value('华光附伤') or getattr(c, '_starlight_used', False)):
        return
    c._starlight_used = True
    b.damage(u, v, u.value('华光附伤'), '固定', reason='华光附伤')
    _record(b, u, '使用技能附加固定伤害')


def switch_transfer(b, u, v, reason, successor):
    """1806. Needs the chosen incoming slot while the old unit is still active."""
    if (u.soul != 1806 or reason != '主动' or not active(b, u, MARKS)
            or b.enemy(u) is not v or successor is u or successor not in b.teams[u.side]
            or not successor.hp or successor.memory['消逝']):
        return
    levels = successor.memory['未来链接']
    if not 1 <= levels <= 3:
        return
    if levels >= 3:
        b.limit_hp(successor, u.maxhp, src=u, reason='未来链接')
    if levels >= 2:
        b.set_hp(successor, u.hp, '同步体力', src=u, reason='未来链接')
    # Slot order is the configured move order. An absent fifth has no peer.
    for source, target in zip(u.skills, successor.skills):
        delta = u.pp[source] - successor.pp[target]
        if delta:
            b.pp(successor, delta, (target,))
    _record(b, u, f'主动换下，按 {levels} 级未来链接同步给{successor.name}')


# These events concern transferable markers. A carrier may be a standard
# unit in a trial battle. Never resolve it as the owner of the original soul.
def _carrier(b, u, v, event, *args):
    if (b.rules_version < 5 or not b.experimental or b.done or u is not b.front(u.side)
            or v is not b.enemy(u) or u.memory['消逝'] or not u.entries):
        return
    if event == 'carrier_defeated':
        if u.hp or not u.out or u.reserve or u.temp['主动退场'] or u.temp['不触发遗愿']:
            return
    elif event == 'carrier_victory':
        if (not u.hp or u.out or v.hp or not v.out or v.reserve
                or v.memory['消逝'] or v.temp['主动退场']):
            return
    elif event == 'carrier_leave':
        # 1805. Take the snapshot here for standard teammates too, before
        # reset_field clears their ailments. Replace even an empty snapshot.
        for owner in members(b, u.side):
            if (owner is not u and owner.soul == 1805 and owner.trial_only and owner.hp
                    and (owner.uid, owner.soul_eid) == MARKS[1805][:2]):
                _verified(1805, owner.soul_eid, MARKS[1805][2])
                u.marks['离场异常'] = tuple(u.status)
                break
    elif not u.hp or u.out:
        return
    entries = u.entries, v.entries
    for group in _GROUPS:
        handler = getattr(group, event, None)
        if handler is None:
            continue
        if (b.done or u is not b.front(u.side) or v is not b.enemy(u)
                or entries != (u.entries, v.entries) or u.memory['消逝']
                or (event in ('carrier_enter', 'carrier_used') and not u.hp)):
            break
        handler(b, u, v, *args)


def carrier_enter(b, u, v):
    _carrier(b, u, v, 'carrier_enter')


def carrier_leave(b, u, v, reason):
    _carrier(b, u, v, 'carrier_leave', reason)


def carrier_defeated(b, u, v):
    _carrier(b, u, v, 'carrier_defeated')


def carrier_victory(b, u, v):
    _carrier(b, u, v, 'carrier_victory')


def carrier_used(b, u, v, c):
    if (c.user is not u or c.target is not v or not current_cast(b, c)
            or c.id not in u.skills or getattr(c, '_c_carrier_used', False)
            or b.rules_version < 5 or not b.experimental):
        return
    c._c_carrier_used = True
    _carrier(b, u, v, 'carrier_used', c)
