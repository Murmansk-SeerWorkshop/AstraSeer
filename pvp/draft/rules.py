"""Local lineup constraints. No inferred turn order, ban count or active season."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import json
from pathlib import Path
import re

from .. import catalog

SEASON = '2026-12-11'
_TABLE = Path(__file__).resolve().parents[2] / 'data/rules/draft/peak_pool.json'


def _pool(experimental):
    if type(experimental) is not bool:
        raise ValueError('试验模式必须显式使用布尔值。')
    return catalog.data(experimental=experimental)


def _check_ids(label, values, pool):
    if not isinstance(values, (list, tuple)):
        raise ValueError(f'{label}需要编号列表。')
    seen = set()
    for uid in values:
        if type(uid) is not int or uid not in pool:
            raise ValueError(f'{label}的编号 {uid} 不在当前 {len(pool)} 只精灵池中。')
        if uid in seen:
            raise ValueError(f'{label}重复选择了 {uid}。')
        seen.add(uid)
    return tuple(values)


def parse_ids(text, *, experimental=False):
    """Accept exact names or IDs only, with common Chinese/ASCII separators."""
    pool = _pool(experimental)
    if not isinstance(text, str):
        raise ValueError('请输入编号或精灵全名。')
    lookup = {key: uid for uid, pet in pool.items() for key in (str(uid), pet['name'])}
    try:
        ids = [lookup[token] for token in re.split(r'[\s,，、]+', text) if token]
    except KeyError as exc:
        raise ValueError(f'当前 {len(pool)} 只精灵池未收录「{exc.args[0]}」，请核对编号或全名。') from exc
    return _check_ids('输入', ids, pool)


@dataclass(frozen=True, kw_only=True)
class DraftState:
    """Only locks, global bans and user-supplied candidate lists. None means unrestricted."""
    ours: tuple[int, ...] = ()
    theirs: tuple[int, ...] = ()
    banned: tuple[int, ...] = ()
    available: tuple[int, ...] | None = None
    revealed: tuple[int, ...] | None = None
    team_size: int = 6
    experimental: bool = False
    season: str | None = None
    allow_mirror: bool = False

    def __post_init__(self):
        pool = _pool(self.experimental)
        if type(self.allow_mirror) is not bool:
            raise ValueError('镜像开关必须是布尔值。')
        if type(self.team_size) is not int or not 1 <= self.team_size <= 6:
            raise ValueError('每方阵容需要 1 至 6 只。')
        if self.season is not None and not isinstance(self.season, str):
            raise ValueError('赛季快照请使用日期字符串。')
        for key, label in (('ours', '我方已选'), ('theirs', '对方已选'), ('banned', '已禁'),
                           ('available', '我方候选'), ('revealed', '对方展示')):
            values = getattr(self, key)
            if values is None and key in ('available', 'revealed'):
                continue
            object.__setattr__(self, key, _check_ids(label, values, pool))
        if max(len(self.ours), len(self.theirs)) > self.team_size:
            raise ValueError('已选数量超过阵容人数。')
        conflict = set(self.banned).intersection(self.ours + self.theirs)
        if conflict:
            raise ValueError(f'已禁与已选冲突 {sorted(conflict)}。')
        overlap = set(self.ours).intersection(self.theirs)
        if overlap and not self.allow_mirror:
            raise ValueError(f'双方已选重复 {sorted(overlap)}。如需允许双方同名，请启用镜像。')


@dataclass(frozen=True)
class Restrictions:
    groups: tuple[tuple[int, frozenset[int]], ...] = ()
    description: str = ''

    def eligible(self, locked, candidates):
        free = set(candidates).difference(locked)
        for cap, group in self.groups:
            count = len(group.intersection(locked))
            if count > cap:
                raise ValueError(f'已选 {sorted(group.intersection(locked))} 超过赛季同组上限 {cap}。')
            if count == cap:
                free.difference_update(group)
        return free

    def capacity(self, locked, candidates):
        """Maximum additional slots given disjoint groups and already eligible candidates."""
        slots = len(candidates)
        for cap, group in self.groups:
            room = cap - len(group.intersection(locked))
            slots -= max(0, len(group.intersection(candidates)) - room)
        return slots


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('赛季表键名重复。')
    return result


def _snapshot(*, simulation):
    try:
        table = json.loads(_TABLE.read_text(encoding='utf8'), object_pairs_hook=_unique)
        start, end = (datetime.fromisoformat(table[key]) for key in ('start_time', 'end_time'))
        if (start.date().isoformat() != SEASON or start >= end or not table['groups']
                or not isinstance(table['groups'], dict)
                or not start.utcoffset() == end.utcoffset() == timedelta(hours=8)):
            raise ValueError
        groups, seen = {}, set()
        for key, ids in table['groups'].items():
            if (not key.isdecimal() or str(int(key)) != key or not isinstance(ids, list) or not ids
                    or any(type(uid) is not int or uid <= 0 for uid in ids)
                    or len(set(ids)) != len(ids) or seen.intersection(ids)):
                raise ValueError
            seen.update(ids)
            groups[int(key)] = frozenset(ids)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise ValueError('赛季快照缺失或格式异常，请核对 data/rules/draft/peak_pool.json。') from exc
    note = ''
    if simulation and 0 in groups:
        groups[2] = groups.get(2, frozenset()) | groups.pop(0)
        note = '模拟组队将限 0 并入限 2，'
    limits = '、'.join(f'{len(group)} 只限 {cap}' for cap, group in groups.items())
    return Restrictions(tuple(groups.items()), f'赛季快照 {start:%Y-%m-%d %H:%M} 至 {end:%Y-%m-%d %H:%M}'
                        f'（北京时间），{note}按每方分组上限筛选（{limits}）。')


def restrictions(season, *, simulation=False):
    """Keep the published snapshot intact for roster reports and historical BP."""
    if season == SEASON:
        return _snapshot(simulation=simulation)
    message = '未指定赛季' if season is None else f'未知赛季「{season}」'
    return Restrictions(description=f'{message}，未套用赛季分组，请自行核实禁选规则。')


def validate_peak_teams(teams):
    """Count the selected slots on each side before any battle effects run."""
    rules = restrictions(SEASON, simulation=True)
    errors = []
    for side, team in zip(('我方', '对方'), teams):
        for cap, group in rules.groups:
            names = [u.name for u in team if u.uid in group]
            if len(names) > cap:
                errors.append(f'{side}限 {cap} 组已选 {len(names)} 只（{"、".join(names)}），'
                              f'请换掉其中 {len(names) - cap} 只。')
    if errors:
        raise ValueError('巅峰模式下，限 0 与限 2 共用名额。\n' + '\n'.join(errors))
