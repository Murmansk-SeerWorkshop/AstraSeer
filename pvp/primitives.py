"""Ordered, inspectable effects for kit hooks.

The engine still decides when a hit or soul hook fires, including bypass and
interruption rules. Build effects once at module import. A branch runs directly
after its own operation, before the next independent effect. Conditions use the
real operation's result, so a failed cleanse never consumes a second roll.
"""
from dataclasses import dataclass, replace
from functools import wraps
from inspect import signature
from typing import Callable

from .catalog import NAMES, STAGES


@dataclass(frozen=True)
class Effect:
    label: str
    operation: Callable
    keys: tuple
    args: tuple
    success: tuple = ()
    failure: tuple = ()
    terms: tuple = ()

    def then(self, *effects):
        return replace(self, success=effects)

    def otherwise(self, *effects):
        return replace(self, failure=effects)

    def parameters(self):
        return {k: list(v) if isinstance(v, tuple) else v for k, v in zip(self.keys, self.args)}

    def summary(self, params):
        text = self.label
        if 'key' in params:
            text += ('·对手' if params['foe'] else '·自身') + params['key']
        if 'status' in params:
            text += '·' + params['status']
        if 'turns' in params:
            text += f" {params['turns']} 回合（{params['start']}）"
        if 'count' in params:
            text += f" ×{params['count']}"
        if 'keys' in params:
            keys = params['keys']
            text += '·全属性' if tuple(keys) == STAGES else '·' + '、'.join(NAMES.get(k, '命中') for k in keys)
        if 'amount' in params:
            text += f" {params['amount']:+d}"
        return text

    def describe(self):
        """JSON-compatible mechanism features, without callbacks or battle state."""
        result = dict(effect=self.label, params=self.parameters(),
                      success=[x.describe() for x in self.success],
                      failure=[x.describe() for x in self.failure])
        if self.terms:
            result['seerapi'] = self.references()
        return result

    def references(self):
        return [dict(effect_id=eid, args=list(args)) for eid, args in self.terms]


def primitive(label):
    """Bind and validate arguments once. Every operation takes (battle, user, foe)."""
    def define(fn):
        spec = signature(fn)
        public = spec.replace(parameters=tuple(spec.parameters.values())[3:])
        keys = tuple(public.parameters)

        @wraps(fn)
        def build(*args, **kwargs):
            bound = public.bind(*args, **kwargs)
            bound.apply_defaults()
            return Effect(label, fn, keys, bound.args)
        build.__signature__ = public
        return build
    return define


@dataclass(frozen=True)
class Outcome:
    """Audit-only details for multi-target changes or random slot selection."""
    triggered: bool
    details: dict


def run(b, u, v, phase, effects):
    """Keep both endpoints fixed even if a nested effect changes the field."""
    ledger = b.ledger
    for effect in effects:
        result = effect.operation(b, u, v, *effect.args)
        ok = bool(result)
        if ledger is not None:
            details = {}
            if isinstance(result, Outcome):
                ok, details = result.triggered, result.details
            if effect.terms:
                details['seerapi'] = effect.references()
            params = effect.parameters()
            ledger.rule(b, u, phase + '·' + effect.summary(params), ok, params=params, **details)
        branch = effect.success if ok else effect.failure
        if branch:
            run(b, u, v, phase, branch)


def hit(b, c, table):
    """Return whether a skill was handled, independently of its effects' success."""
    if c.id not in table:
        return False
    run(b, c.user, c.target, '命中', table[c.id])
    return True


@primitive('消除对手回合效果')
def purge(b, u, v):
    return b.purge(v)


@primitive('消除对手强化')
def clear(b, u, v):
    return b.clear_stages(v)


@primitive('消除双方强化')
def clear_both(b, u, v):
    # Do not short-circuit the second clearance or give the reward twice.
    mine, other = b.clear_stages(u), b.clear_stages(v)
    if b.ledger is not None:
        return Outcome(bool(mine or other), dict(cleared_self=mine, cleared_foe=other))
    return mine or other


@primitive('吸取对手强化')
def steal(b, u, v):
    return b.steal(u, v)


@primitive('解除自身弱化')
def undebuff(b, u, v):
    return b.clear_stages(u, False)


@primitive('解除自身异常')
def cleanse(b, u, v):
    return b.cleanse(u)


@primitive('能力等级变化')
def change(b, u, v, amount, keys=STAGES, chance=1):
    """Positive values boost the user, negative values weaken the opponent."""
    if chance < 1 and not b.chance(chance):
        return False
    return b.change(u if amount > 0 else v, amount, keys)


@primitive('自身无强化')
def unboosted(b, u, v):
    return not u.up


@primitive('自身满血')
def full(b, u, v):
    return u.hp == u.maxhp


@primitive('自身不足半血')
def low(b, u, v):
    return u.low


@primitive('对手异常')
def inflict(b, u, v, status, chance=1, later=False):
    # Let inflict handle probability, resistance, reflection and control extension.
    return b.inflict(u, v, status, chance=chance, later=later)


@primitive('随机清空对手技能 PP')
def drain_pp(b, u, v, count):
    ids = b.rng.sample(list(v.pp), min(count, len(v.pp)))
    if b.ledger is None:
        return b.pp(v, -99, ids)
    before = [v.pp[sid] for sid in ids]
    delta = b.pp(v, -99, ids)
    slots = [dict(skill=sid, before=n, after=v.pp[sid]) for sid, n in zip(ids, before)]
    return Outcome(bool(delta), dict(slots=slots))


@primitive('自身技能 PP 变化')
def pp(b, u, v, amount):
    return b.pp(u, amount)


@primitive('恢复自身体力')
def heal(b, u, v, divisor=1, skill=True):
    return b.heal(u, u.maxhp // divisor, skill=skill)


@primitive('吸取对手体力')
def drain(b, u, v, divisor):
    return b.drain(u, v, v.maxhp // divisor)


@primitive('固定伤害')
def fixed(b, u, v, amount):
    return b.damage(u, v, amount, '固定')


@primitive('自身护盾')
def shield(b, u, v, amount):
    u.shield += amount
    return True


@primitive('设置触发次数')
def charges(b, u, v, key, count, foe=False):
    (v if foe else u).charges[key] = count
    return True


@primitive('己方免异常次数')
def guard_team(b, u, v, count):
    b.party[u.side]['免异常次数'] = count
    return True


NOW = '立即'
NEXT = '下回合'
ON_ACTION = '对手已行动则顺延'


def suppress_next_attacks(foe, turns, *, starfire=False):
    """738. Suppress damage and hit clauses without marking a whole skill invalid.

    Keep the original starfire key for diagnostic observers. Repeated triggers
    provisionally extend through the later deadline, as in Unit.give.
    """
    key = '星火抑制' if starfire else '属性后攻击抑制'
    foe.give(key, turns, later=True)


@primitive('回合效果')
def give(b, u, v, key, turns, value=1, start=NOW, foe=False, removable=True):
    if start not in (NOW, NEXT, ON_ACTION):
        raise ValueError(f'未知生效时机 {start}')
    (v if foe else u).give(key, turns, value, later=start == NEXT,
                          missed_window=start == ON_ACTION and v.acted, removable=removable)
    return True


HASTE = give('先制', 2, 2, start=NEXT)
LIFESTEAL = give('吸取', 4, 3)
DOUBLE_CRIT = give('必暴', 2, start=NEXT)
SUBMIT_OR_PP = inflict('臣服').otherwise(pp(2))
BOOST_WHEN_FULL = full().then(change(2)).otherwise(change(1))
BOOST_WHEN_LOW = low().then(change(2)).otherwise(change(1))
BOOST_WHEN_UNBOOSTED = unboosted().then(change(2)).otherwise(change(1))
RESTORE = (heal(), pp(99))
