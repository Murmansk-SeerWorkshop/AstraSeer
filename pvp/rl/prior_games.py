"""Matched standard games for an offline outcome prior. No model or optimizer."""
from . import baselines
from .env import Arena
from .season import Season


def _policies(seed):
    # Cycle through all four ordered matchups. Addressing by absolute seed
    # keeps the policy pairing identical when a run is generated in chunks.
    choices = baselines.balanced, baselines.damage
    return choices[seed // 2 % 2], choices[seed % 2]


def _bars(report):
    me, enemy = report['me'], report['enemy']
    return dict(turn=report['turn'], me=dict(uid=me['uid'], hp=me['hp'], max=me['max']),
                enemy=dict(uid=enemy['uid'], pct=enemy['pct']))


def _score(arena):
    b = arena.battle
    if (not b.done or b.pending or b.phase != '终局' or b.limit != 50 or not 1 <= b.turn <= 50
            or b.finish_reason not in ('阵亡', '存活数')
            or (b.finish_reason == '存活数' and b.turn != 50)
            or (b.winner is not None and (type(b.winner) is not int or b.winner not in (0, 1)))):
        raise ValueError('需要完整的标准对局终局')
    scores = arena.result()
    expected = 0 if b.winner is None else (1 if b.winner == 0 else -1)
    if (not isinstance(scores, tuple) or not all(type(s) is int for s in scores)
            or scores != (expected, -expected)):
        raise ValueError('终局胜负与双方分数不符')
    return expected


def _game(arena, views, policies):
    left, right = [], []
    # Same decision bound as rollout.play, including replacement and wait.
    while not arena.battle.done and len(left) < 128:
        left.append(_bars(arena.report(0)))
        right.append(_bars(arena.report(1)))
        views = arena.step(policies[0](views[0]), policies[1](views[1]))
    if not left or not arena.battle.done:
        raise ValueError('缺少有效决策或超过 128 步仍未到终局')
    return (tuple(left), tuple(right)), _score(arena)


def _pair(split, seed, season):
    a = Arena(seed, split=split, season=season, inventory='mixed')
    b = Arena(seed, split=split, season=season, inventory='mixed')
    forward = a.reset(size=6)
    reverse = b.reset(size=6, swap=True)

    # Check the referee-only data before playing. No setup, build identifiers
    # or strategy labels are attached to any of the decision reports.
    swapped = dict(a.setup, left=a.setup['right'], right=a.setup['left'])
    if 'inventory' in swapped:
        swapped['inventory'] = swapped['inventory'][::-1]
    if swapped != b.setup or a.group_ids[::-1] != b.group_ids:
        raise ValueError('换边没有保持相同的阵容、配置、库存、房主与战斗种子')
    if any(env.split != split or env.sampler.split != split or env.battle.experimental for env in (a, b)):
        raise ValueError('只接受同一分组的标准池对局')
    for team, groups in zip((a.setup['left'], a.setup['right']), a.group_ids, strict=True):
        if (len(team) != 6 or len(groups) != 6
                or any(g not in a.sampler.group_ids(p['uid']) for p, g in zip(team, groups, strict=True))):
            raise ValueError('双方各需要本分组的 6 份首选标准配置')

    policies = _policies(seed)
    return _game(a, forward, policies), _game(b, reverse, policies[::-1])


def pairs(split, seed, count):
    """Yield count matched pairs, each game as ((left_reports, right_reports), left_score).

    The caller allocates disjoint intervals for training, temperature fitting
    and independent validation. Both games of seed+i always stay in one split.
    """
    if type(split) is not str or split not in ('train', 'validation'):
        raise ValueError('只接受 train 或 validation 分组')
    if (type(seed) is not int or type(count) is not int or count < 1
            or seed < 0 or seed + count > 2**63):
        raise ValueError('换边对数须为正整数，所有种子须为非负 63 位整数')
    season = Season.load()
    return (_pair(split, i, season) for i in range(seed, seed+count))
