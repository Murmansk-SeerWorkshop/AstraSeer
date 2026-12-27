"""Opt-in rule 5 clauses for reactive moves in the trial roster."""
from . import trial_extra_i_purge as purge
from . import trial_extra_i_shield as shield
from . import trial_extra_i_use as use
from .catalog import STAGES
from .terms import status_name
from .trial_extra_i_common import acted, active, actual_cast, applied, arm, attack_charge, key


_GROUPS = (purge, shield, use)
_HANDLERS = {eid: group for group in _GROUPS for eid in group.RULES}
RULES = {
    692: ('iconHit', 'hit', {29025: (3,), 38250: (3,)}),
    1011: ('iconHit', ('hit', 'incoming_damage'), {29128: (3, 100)}),
    1023: ('iconHit', ('hit', 'opponent_used'), {29444: (3, 100, 3)}),
    1784: ('iconHit', ('hit', 'opponent_use', 'incoming_damage'), {37872: (1,)}),
    2050: ('iconHit', ('hit', 'opponent_use'), {28382: (1, 1, 2)}),
    2343: ('iconHit', 'hit', {38088: ()}),
    2444: ('iconHit', 'hit', {38624: (2, 2, 1)}),
    2548: ('iconHit', 'hit', {38473: (35, 35)}),
    2549: ('iconHit', 'hit', {38471: (100, 0, 70)}),
    2602: ('iconHit', 'hit', {38624: (7, 3)}),
    **{eid: group.RULES[eid] for eid, group in _HANDLERS.items()},
}
TAGS = {eid: row[0] for eid, row in RULES.items()}


def compile_clause(sid, eid, args: tuple):
    """Only accept the exact, ordered argument tuple from the reviewed slot."""
    if (type(sid) is not int or type(eid) is not int or type(args) is not tuple
            or any(type(n) is not int for n in args)):
        return None
    row = RULES.get(eid)
    return row[1] if row and row[2].get(sid) == args else None


def _eligible(b, u, v, sid, eid, args, phase):
    phases = compile_clause(sid, eid, args)
    return (b.rules_version >= 5 and b.experimental and u.trial_only and sid in u.skills and u.hp > 0
            and b.front(u.side) is u and b.enemy(u) is v
            and (phases == phase or isinstance(phases, tuple) and phase in phases))


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if (not _eligible(b, u, v, c.id, eid, args, 'hit') or not actual_cast(c, u, v)
            or (c.invalid or c.missed or c.hit_muted) and not c.bypass):
        return False
    if eid in _HANDLERS:
        return _HANDLERS[eid].hit(b, c, eid, args)
    if eid == 692:
        # Same critical-only HP deduction as 27922. The engine owns revival.
        u.give('反暴', args[0], later=acted(v))
    elif eid in (1011, 1023, 1784):
        if eid == 1023:
            u.give('闪避攻击', args[0], args[1]/100, later=acted(v))
        return arm(b, u, c.id, eid, args[0], later=acted(v))
    elif eid == 2050:
        u.charges[key(c.id, eid)] = args[0]
    elif eid == 2343:
        # Glossary 302. Count only the active remainder of 2348, without consuming it.
        if not v.hp or not v.value('威怯'):
            return False
        v.give('技能无效', v.effects['威怯'].stop - v.turn, later=acted(v))
    elif eid == 2444:
        # Glossary 434. A protected boost is not an absent boost.
        if not v.up:
            u.give('攻击先制', args[1], args[2], later=True)
        elif b.steal(u, v):
            v.give('封属', args[0], later=acted(v))
        else:
            return False
    elif eid == 2548:
        # The second condition refers to the foe before either cleanse.
        clean_foe = not v.status
        removed = b.cleanse(u) + b.cleanse(v)
        defenses = v.stat('def') + v.stat('spd')
        if removed:
            b.damage(u, v, defenses*args[0]//100, '真实')
        if clean_foe:
            return bool(b.drain(u, v, defenses*args[1]//100) or removed)
        return bool(removed)
    elif eid == 2549:
        if not c.first:
            return False
        if not applied(b, u, v, status_name(args[1]), args[0]):
            u.give('减伤', 1, args[2]/100)
    elif eid == 2602:
        if b.purge(v):
            b.inflict(u, v, status_name(args[0]))
        elif v.value('锁回合'):
            v.give('停动', args[1], later=acted(v))
        else:
            return False
    return True


def opponent_use(b, u, v, sid, eid, args, c):
    if not _eligible(b, u, v, sid, eid, args, 'opponent_use') or not actual_cast(c, v, u):
        return False
    if eid == 1784:
        if not active(b, u, sid, eid):
            return False
        # The timed listener grants one independent charge even on a status move.
        u.charges[key(sid, eid)] = 1
        return True
    if eid == 2050:
        if v.temp.get('本招先制') not in args[1:] or not u.spend(key(sid, eid)):
            return False
        c.invalid = True
        return True
    return _HANDLERS[eid].opponent_use(b, u, v, sid, eid, args, c)


def opponent_used(b, u, v, sid, eid, args, c):
    if not _eligible(b, u, v, sid, eid, args, 'opponent_used') or not actual_cast(c, v, u):
        return False
    if eid == 1023:
        return bool(c.move.attack and c.missed and not c.invalid and active(b, u, sid, eid)
                    and b.heal(u, u.maxhp//args[2]))
    return _HANDLERS[eid].opponent_used(b, u, v, sid, eid, args, c)


def on_attack(b, u, v, sid, eid, args, c):
    return (_eligible(b, u, v, sid, eid, args, 'on_attack') and actual_cast(c, v, u)
            and c.move.attack and not c.invalid and not c.missed
            and shield.on_attack(b, u, v, sid, eid, args, c))


def shield_broken(b, u, v, sid, eid, args, kind):
    return (_eligible(b, u, v, sid, eid, args, 'shield_broken')
            and shield.shield_broken(b, u, v, sid, eid, args, kind))


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    if amount <= 0 or not _eligible(b, u, v, sid, eid, args, 'incoming_damage'):
        return amount
    if kind == '攻击' and (not actual_cast(c, v, u) or not c.move.attack or c.invalid or c.missed):
        return amount
    if eid in _HANDLERS:
        return _HANDLERS[eid].incoming_damage(b, u, v, sid, eid, args, kind, amount, c)
    if kind != '攻击' or b.attack_immunity_disabled(u):
        return amount
    if eid == 1784 and not c.crit and attack_charge(u, v, key(sid, eid), c):
        return 0
    if eid == 1011 and active(b, u, sid, eid) and b.chance(args[1]/100):
        # Direct HP deduction follows the 692 revival path.
        b.set_hp(v, v.hp-amount, '直接扣除', src=u, reason='免疫攻击伤害')
        b.blessing(v)
        return 0
    return amount


def boosts_cleared(b, u, v, sid, eid, args, removed):
    return (_eligible(b, u, v, sid, eid, args, 'boosts_cleared')
            and isinstance(removed, dict) and bool(removed)
            and all(k in STAGES and type(n) is int and 1 <= n <= 6 for k, n in removed.items())
            and purge.boosts_cleared(b, u, v, sid, eid, args, removed))


def purged(b, u, v, sid, eid, args, removed):
    return (_eligible(b, u, v, sid, eid, args, 'purged')
            and isinstance(removed, dict)
            and purge.purged(b, u, v, sid, eid, args, removed))


def status_immunity(b, u, v, sid, eid, args, status):
    return (_eligible(b, u, v, sid, eid, args, 'status_immunity')
            and isinstance(status, str) and bool(status)
            and purge.status_immunity(b, u, v, sid, eid, args, status))
