"""One-turn planning on independent copies. Battle entropy and selected commands are private."""
from dataclasses import dataclass
from copy import copy
import random
from .state import Body, CONTROL


@dataclass(frozen=True)
class Option:
    command: object
    score: float
    replies: int
    worst: float


def _copy_unit(u):
    # Base panels and frozen Skill records are only read by the resolver.
    clone = copy(u)
    clone.body = Body(u.lead, u.hp, u.pp.copy())
    if u.reserve:
        r = u.reserve
        clone.reserve = Body(r.role, r.hp, r.pp.copy())
    for key in ('stages', 'memory', 'marks', 'uses', 'charges', 'temp', 'status', 'resist', 'attempts', 'base'):
        setattr(clone, key, getattr(u, key).copy())
    clone.effects = {key: copy(value) for key, value in u.effects.items()}
    clone.rival = None
    return clone


def fork(b, seed):
    new = copy(b)
    new.ledger = None
    new.rng = random.Random(seed)
    new.teams = [[_copy_unit(p) for p in team] for team in b.teams]
    new.party = [p.copy() for p in b.party]
    new.index = b.index.copy()
    new.previous = b.previous.copy()
    new.log = []
    new.opening = b.opening[:]
    for side in (0, 1):
        new.front(side).rival = new.front(1-side)
    return new


def _value(b, side):
    total = 0
    for u in b.teams[side]:
        if not u.hp:
            continue
        total += 40+60*u.hp/u.maxhp
        if u.reserve:
            total += 27+35*u.reserve.hp/u.maxhp
        if u.uid == 3788:
            total += 22*u.memory.get('辛', u.maxhp)/u.maxhp
        if u is b.front(side):
            total += 2*sum(u.stages.values()) + 30*min(1, (u.shield+u.cover)/u.maxhp)
            total -= 27*bool(set(u.status).intersection(CONTROL))
            total -= 15*bool(u.value('停动') or u.value('封攻'))
            total -= 7*bool(u.value('封属'))
            total += 5*sum(bool(u.value(k)) for k in ('先制', '攻击先制', '免攻', '免攻击',
                                                     '免弱化', '吸取', '弹控', '增伤', '虚空桎梏'))
            total += 10*bool(u.charges['转化']) + 23*bool(u.value('觉醒'))
            total -= 3*sum(v == 0 and u.skills[k].pp > 0 for k, v in u.pp.items())
    return total


def evaluate(b, side):
    if b.winner is not None:
        return 2000 if b.winner == side else -2000
    if b.done and b.finish_reason != '练习上限':
        return 0
    return _value(b, side) - _value(b, 1-side)


def rank(b, side, *, samples=1):
    """Compare legal responses without peeking at the rival's actual action or real RNG."""
    if samples < 1:
        raise ValueError('推演样本数应为正整数。')
    if b.done:
        return []
    options = []
    replies = b.actions(1-side)
    for action in b.actions(side):
        results = []
        for i, reply in enumerate(replies):
            for repeat in range(samples):
                simulated = fork(b, 7100003*b.turn + 10007*side + i + repeat*71)
                commands = (action, reply) if side == 0 else (reply, action)
                simulated.step(*commands)
                results.append(evaluate(simulated, side))
        worst = min(results)
        score = .8*sum(results)/len(results) + .2*worst
        options.append(Option(action, score, len(replies), worst))
    return sorted(options, key=lambda row: row.score, reverse=True)
