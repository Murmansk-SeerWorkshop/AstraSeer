"""Static features only. Neither opponent builds nor battle objects enter the scorer."""
from dataclasses import dataclass
from functools import lru_cache

from .. import catalog


@dataclass(frozen=True)
class Matchup:
    target: int
    move: int
    outgoing: float
    incoming: float


@dataclass(frozen=True)
class Suggestion:
    uid: int
    name: str
    element: str
    score: float
    points: dict[str, float]
    appearance_rank: int | None
    ban_rank: int | None
    example: Matchup | None
    new_targets: tuple[int, ...]
    reasons: tuple[str, ...]


_WEIGHTS = {
    'ban': dict(appearance=12, ban=38, attack=28, guard=22),
    'lead': dict(appearance=18, ban=7, attack=30, guard=25, priority=20),
    'pick': dict(appearance=17, ban=8, attack=20, guard=20, gain=35),
}
_LABELS = dict(appearance='出场', ban='禁用', attack='进攻', guard='防守', gain='补缺', priority='先制')


@lru_cache(None)
def _attacks(uid, experimental):
    return tuple(m for m in catalog.loadout(uid, experimental=experimental)
                 if m.attack and m.power > 0)


@lru_cache(None)
def _best(uid, defense, experimental):
    # Never split a dual-element move into hypothetical single-element attacks.
    return max((catalog.effectiveness(m.element, defense), m.id)
               for m in _attacks(uid, experimental))


def _suggest(mode, uid, targets, covered, experimental):
    pool = catalog.data(experimental=experimental)
    pet = pool[uid]
    ranks = pet['ranks']['season']
    appearance, ban = ranks['appearance_rank'], ranks['ban_rank']
    priority = max(m.priority for m in _attacks(uid, experimental))
    pairs = []
    for target in targets:
        factor, move = _best(uid, pool[target]['element'], experimental)
        reverse, _ = _best(target, pet['element'], experimental)
        pairs.append(Matchup(target, move, factor, reverse))
    strong = [p.target for p in pairs if p.outgoing > 1]
    new = tuple(t for t in strong if t not in covered) if mode == 'pick' else ()
    n = len(pairs)
    # Cap at ×2 for scoring only. Raw, including zero, is retained for the explanation.
    attack = sum(min(p.outgoing, 2) / 2 for p in pairs) / n if n else 0
    guard = sum(1 - min(p.incoming, 2) / 2 for p in pairs) / n if n else 0
    values = dict(appearance=10/(9+appearance) if appearance is not None else 0,
                  ban=10/(9+ban) if ban is not None else 0, attack=attack, guard=guard,
                  gain=len(new)/n if n else 0, priority=min(3, max(0, priority))/3)
    points = {key: round(values[key] * weight, 2) for key, weight in _WEIGHTS[mode].items()}
    score = round(sum(points.values()), 2)
    summary = (f'出场第 {appearance}' if appearance is not None else '出场无总榜名次')
    summary += (f' · 禁用第 {ban}' if ban is not None else ' · 禁用无总榜名次')
    if pairs:
        summary += f' · 克制 {len(strong)}/{n}'
        if mode == 'pick':
            summary += f'（新增 {len(new)}）'
        example = max(pairs, key=lambda p: (p.target in new, p.outgoing, -p.incoming))
        move = catalog.skill(uid, example.move, experimental=experimental)
        detail = (f'{move.name}（{move.element}）对{pool[example.target]["name"]}'
                  f' ×{example.outgoing:g}，反向最高 ×{example.incoming:g}。'
                  f'受克 {sum(p.incoming > 1 for p in pairs)}/{n}。')
    else:
        example = None
        detail = '没有可比较的目标，克制相关项不加分。'
    if mode == 'lead':
        summary += f' · 攻击基础先制最高 {priority:+d}'
    breakdown = ' + '.join(f'{_LABELS[k]} {v:g}' for k, v in points.items())
    return Suggestion(uid, pet['name'], pet['element'], score, points, appearance, ban, example,
                      new, (summary, detail, breakdown))


def rank(mode, candidates, targets, team, *, experimental, allow_mirror, limit):
    pool = catalog.data(experimental=experimental)
    targets = sorted(targets)
    covered = set()
    if mode == 'pick':
        covered = {target for target in targets
                   if any(_best(ally, pool[target]['element'], experimental)[0] > 1 for ally in team)}
    mirror = allow_mirror and mode != 'ban'
    rows = [_suggest(mode, uid, (t for t in targets if mirror or t != uid),
                     covered, experimental) for uid in candidates]
    return tuple(sorted(rows, key=lambda row: (-row.score, row.uid))[:limit])
