"""Pick complete per-species builds at episode setup, before battle effects."""

from collections.abc import Iterable
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from random import Random


DATA = Path(__file__).with_name('data')
SPLITS = ('train', 'validation', 'test')


class MissingBuild(ValueError):
    """A known species has no eligible observation in the requested pool."""


@lru_cache(maxsize=3)
def _catalog(pools):
    roster = {row['sprite_id']: dict(row, tier=None) for row in
              json.loads((DATA / 'roster.json').read_text(encoding='utf-8'))}
    builds = {}
    groups = set()
    # Cache immutable rows. Decoding just the selected row gives each draw
    # fresh nested objects, including the two teams in a mirror match.
    for pool in pools:
        synthetic = pool == 'templates'
        source = 'training_template' if synthetic else 'game_bag_share'
        for line in (DATA / f'{pool}.jsonl').read_text(encoding='utf-8').splitlines():
            row = json.loads(line)
            uid = row['sprite_id']
            entry = roster[uid]
            tier = row.get('tier', 'core')
            # A recorded build always takes priority over a provisional preset.
            if synthetic and entry['tier'] not in (None, 'template_review'):
                continue
            expected_pool = 'core' if 'gap' not in entry else 'review'
            if synthetic and not entry['standard'] and 'gap' in entry:
                expected_pool = 'templates'
            if (row['group_id'] in groups or entry['sprite_name'] != row['sprite_name']
                    or pool != expected_pool or row['source'] != source
                    or (tier == 'core') != (pool == 'core')
                    or (tier == 'template_review') != synthetic
                    or entry['tier'] not in (None, tier)):
                raise ValueError(f'训练配置重复或分池错误 {uid} / {row["group_id"]}')
            groups.add(row['group_id'])
            entry['tier'] = tier
            builds.setdefault(uid, []).append(line)
    return roster, {uid: tuple(lines) for uid, lines in builds.items()}


@lru_cache(maxsize=3)
def _partition(split):
    """Keep every alias of a standard build together across all players and seeds."""
    roster, builds = _catalog(('core',))
    chosen = {}
    seen_shares = set()
    for uid, rows in builds.items():
        if not roster[uid]['standard']:
            continue
        groups = {}
        for line in rows:
            row = json.loads(line)
            shares = set(row['linked_share_ids'])
            if row['reference_share_id'] not in shares or seen_shares.intersection(shares):
                raise ValueError('配置分享号缺失或重复，不能安全切分')
            seen_shares.update(shares)
            groups[row['group_id']] = line
        # Singletons stay in train. With only two builds, put the second
        # deterministically into one of the two held-out pools, never both.
        keys = sorted(groups)
        if len(keys) == 2:
            bit = hashlib.sha256(keys[1].encode()).digest()[0] & 1
            labels = ('train', SPLITS[1 + bit])
        elif len(keys) > 2:
            labels = ('train',) * (len(keys) - 2) + ('validation', 'test')
        else:
            labels = ('train',)
        selected = tuple(groups[k] for k, s in zip(keys, labels, strict=True) if s == split)
        if selected:
            chosen[uid] = selected
    return chosen


@lru_cache(maxsize=1)
def _effect_names():
    effects = json.loads((DATA / 'abnormal.json').read_text(encoding='utf-8'))
    return tuple(v['name'] for v in effects.values())


def resistance_percentages(build: dict) -> dict[str, int]:
    """Estimated percentage points. Bound slots already include the global bonus."""
    if not build.get('resistance_applicable', True):
        return {}
    values = dict.fromkeys(_effect_names(), build['included_global_bonus_pp'])
    values.update((r['name'], r['estimated_percent']) for r in build['resistance'])
    return values


class Sampler:
    """One independent RNG per worker. Select the species before its build."""

    def __init__(self, seed: int | None = None, *, review: bool = False,
                 standard_only: bool = False, templates: bool = True, split: str = 'all'):
        if any(type(flag) is not bool for flag in (review, standard_only, templates)):
            raise TypeError('review、standard_only 和 templates 只接受布尔值')
        if split != 'all' and (split not in SPLITS or review or not standard_only):
            raise ValueError('train、validation、test 仅适用于标准名单的首选配置')
        self._rng = Random(seed)
        self._review = review
        pools = ('core',)
        if review:
            pools += ('review',)
            if templates and not standard_only:
                pools += ('templates',)
        roster, self._builds = _catalog(pools)
        if split != 'all':
            self._builds = _partition(split)
        self.split = split
        self._roster = {uid: row for uid, row in roster.items() if not standard_only or row['standard']}

    def coverage(self) -> list[dict]:
        """List the selected roster, including unsupported IDs and their reasons."""
        return [dict(row, groups=len(self._builds.get(uid, ())))
                for uid, row in self._roster.items()]

    def _entry(self, uid: int) -> dict:
        if type(uid) is not int or uid not in self._roster:
            raise ValueError(f'当前名单不含精灵编号 {uid!r}')
        return self._roster[uid]

    def evidence(self, sprite_ids: Iterable[int] = ()) -> list[dict]:
        """Look up observations separately. They can never become draw options."""
        if not self._review:
            raise ValueError('待核证据仅在 review=True 时开放')
        # Lookups are infrequent. Read fresh objects without touching the draw cache.
        records = json.loads((DATA / 'review_evidence.json').read_text(encoding='utf-8'))
        by_id = {r['sprite_id']: r for r in records if r['sprite_id'] in self._roster}
        result = []
        for uid in list(sprite_ids) or by_id:
            entry = self._entry(uid)
            if uid not in by_id:
                raise ValueError(f"{uid} {entry['sprite_name']} 没有本批补充证据")
            result.append(dict(by_id[uid], tier=entry['tier'], groups=len(self._builds.get(uid, ()))))
        return result

    def _options(self, uid: int) -> tuple[str, ...]:
        row = self._entry(uid)
        if uid not in self._builds:
            reason = row.get('gap', f'{self.split} 无配置')
            raise MissingBuild(f"{uid} {row['sprite_name']} 暂不可抽取，{reason}")
        return self._builds[uid]

    def group_ids(self, sprite_id: int) -> tuple[str, ...]:
        """Eligible group IDs for auditing a split without consuming randomness."""
        self._entry(sprite_id)
        return tuple(json.loads(line)['group_id'] for line in self._builds.get(sprite_id, ()))

    def build(self, sprite_id: int, group_id: str) -> dict:
        """Require an exact observed build in this pool. Never substitute a sample."""
        for line in self._options(sprite_id):
            row = json.loads(line)
            if row['group_id'] == group_id:
                row.setdefault('tier', 'core')
                return row
        raise MissingBuild(f'{sprite_id} 配置 {group_id!r} 不在 {self.split} 中')

    def _draw(self, rows: tuple[str, ...]) -> dict:
        build = json.loads(self._rng.choice(rows))
        build.setdefault('tier', 'core')
        return build

    def sample(self, sprite_id: int) -> dict:
        """Return a fresh whole build, uniformly by group within this species."""
        return self._draw(self._options(sprite_id))

    def sample_team(self, sprite_ids: Iterable[int]) -> list[dict]:
        """Validate the whole team before advancing the RNG."""
        options = [self._options(uid) for uid in sprite_ids]
        if not 1 <= len(options) <= 6:
            raise ValueError('一队需要 1 到 6 只精灵')
        return [self._draw(rows) for rows in options]
