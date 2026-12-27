"""Offline snapshot of peak_pool. Reload at a match boundary, never mid-game."""
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
from pathlib import Path

TABLE = Path(__file__).resolve().parents[2] / 'data/rules/draft/peak_pool.json'


def _unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError('赛季限制表存在重复的 JSON 键')
    return data


@dataclass(frozen=True)
class Season:
    groups: tuple
    fingerprint: str
    start: datetime
    end: datetime

    @classmethod
    def load(cls, path=TABLE):
        raw = Path(path).read_text(encoding='utf8')
        data = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(data, dict) or not {'groups', 'start_time', 'end_time'} <= data.keys():
            raise ValueError('赛季限制表缺少起止日期或限制分组')
        start, end = (datetime.fromisoformat(data[k]) for k in ('start_time', 'end_time'))
        if start.tzinfo is None or end.tzinfo is None or not start < end:
            raise ValueError('限制表需要包含时区的起止日期')
        groups, used = [], set()
        if not isinstance(data['groups'], dict) or not data['groups']:
            raise ValueError('限制表需要分组')
        for key, ids in data['groups'].items():
            if (key not in ('0', '1', '2', '3') or not isinstance(ids, list)
                    or any(type(i) is not int or i <= 0 for i in ids)
                    or len(ids) != len(set(ids)) or used.intersection(ids)):
                raise ValueError('限制分组或精灵编号重复、无效')
            groups.append((int(key), frozenset(ids)))
            used.update(ids)
        canonical = json.dumps(data, sort_keys=True, separators=(',', ':'))
        return cls(tuple(groups), hashlib.sha256(canonical.encode()).hexdigest(), start, end)

    def allows(self, ids):
        return (len(ids) <= 12 and all(type(x) is int and x > 0 for x in ids)
                and len(set(ids)) == len(ids)
                and all(len(group.intersection(ids)) <= cap for cap, group in self.groups))

    def mask(self, picked, candidates):
        return tuple(self.allows((*picked, uid)) for uid in candidates)

    def draw(self, rng, pool, size=6):
        # Disjoint groups make this shuffle + greedy draw complete even at capacity.
        if type(size) is not int or not 1 <= size <= 12:
            raise ValueError('需要抽取 1 至 12 个位置')
        rows, picked = list(pool), []
        rng.shuffle(rows)
        for uid in rows:
            if self.allows((*picked, uid)):
                picked.append(uid)
                if len(picked) == size:
                    return picked
        raise ValueError(f'当前名单无法在限制下凑齐 {size} 只精灵')
