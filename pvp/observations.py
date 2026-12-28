"""Validate human-readable video observations and browse them in timestamp order."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path

from .catalog import ADDITIONS

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / 'replays' / '圣皇出招.json'
SOURCE = dict(schema=1, bvid='BV12BS3zSEg2', mid=293465771, cid=44774065572, part=1,
              published='2026-12-25T23:13:17+08:00', frames=2216, holdout_from=24,
              index_sha256='09e54a8a73a6475fef5cc38787ad1b779c8a289929999c15cb64fcc6a8c7ff9d')


@lru_cache(None)
def _index():
    # Identity-only index. Include observed species outside the current rules roster.
    rows = json.loads((ROOT/'data/roster'/'ranked120'/'facts.json').read_text(encoding='utf8'))
    moves = {r['id']: {m['id']:m['name'] for m in r['skills']} for r in rows}
    for actor, extra in ADDITIONS.items():
        moves[actor].update({sid:title for sid, title, *_ in extra})
    return {r['id']:r['name'] for r in rows}, moves


def name(actor):
    # Display new opponents without admitting extra actors to the evidence set.
    if actor in _index()[0]:
        return _index()[0][actor]
    from .terms import expansion
    return expansion()['pets'].get(str(actor), {}).get('name', '对手未辨明')


def move(actor, skill):
    return _index()[1][actor][skill]


def _int(value, lo, hi):
    return type(value) is int and lo <= value <= hi


@dataclass(frozen=True)
class Scene:
    actor: int
    turn: int
    hp: int
    foe: int | None
    foe_hp: int

    def __post_init__(self):
        if (not _int(self.hp, 1, 100) or not _int(self.foe_hp, 1, 100) or
                not _int(self.turn, 1, 999) or not _int(self.actor, 1, 99999) or
                (self.foe is not None and not _int(self.foe, 1, 99999))):
            raise ValueError('需要有效回合、我方编号及双方存活时的体力百分比。')


@dataclass(frozen=True)
class Sample:
    segment: int
    frame: int
    before: int
    sec: int
    scene: Scene
    skill: int

    @property
    def url(self):
        return f'https://www.bilibili.com/video/{SOURCE["bvid"]}/?t={self.before}'


@dataclass(frozen=True)
class Corpus:
    observations: tuple
    pairs: tuple
    excluded: Counter


def _reject(row):
    if not row['skill']:
        return '横幅不清'
    p = row.get('before')
    if not p or not p['clock']:
        return '缺出招前画面'
    if p['turn'] != row['turn'] or p['segment'] != row['segment'] or not 0 < row['sec']-p['sec'] <= 9:
        return '时间或回合不符'
    if not p['actor'] or p['actor'] != row['actor']:
        return '我方身份变化'
    if min(row['alignment'], p.get('alignment', 1)) < .8:
        return '回合对齐不稳'
    if not (p['hp'] and p['foe_hp']):
        return '血条不清或归零'
    return None


def _check(info, pre=False):
    required = {'actor','turn','segment','sec'}
    if pre:
        required.update(('kind','clock','hp','foe','foe_hp'))
        if info.get('kind') == 'preview':
            required.add('alignment')
        elif info.get('kind') != 'player':
            raise ValueError('无法确认出招前读数来源。')
    else:
        required.update(('frame','skill','alignment'))
    if set(info)-required-({'before'} if not pre else set()) or not required.issubset(info):
        raise ValueError('实战读数字段不全或混入了额外数据。')
    if not (_int(info['turn'], 1, 999) and _int(info['segment'], 0, 33) and _int(info['sec'], 0, 13292)):
        raise ValueError('时间轴超出录像范围。')
    q = info.get('alignment', 1)
    if type(q) not in (float, int) or not 0 <= q <= 1:
        raise ValueError('回合对齐数据无效。')
    for key in ('actor','foe'):
        uid = info.get(key)
        if uid is not None and (type(uid) is not int or uid not in _index()[0]):
            raise ValueError('观察到的精灵编号不在资料库内。')
    if pre:
        if not _int(info['clock'], 0, 11) or any(
                info[k] is not None and not _int(info[k], 0, 100) for k in ('hp','foe_hp')):
            raise ValueError('血条或倒计时超出范围。')
    else:
        uid, sid = info['actor'], info['skill']
        if (uid is None) != (sid is None) or (sid is not None and (
                type(sid) is not int or sid not in _index()[1][uid])):
            raise ValueError('横幅技能和精灵不匹配。')


def read(doc):
    """Keep rejected candidates auditable without treating them as negative actions."""
    if any(doc.get(k) != v or type(doc.get(k)) is not type(v) for k,v in SOURCE.items()):
        raise ValueError('实战样本来源、日期或切分信息不匹配。')
    starts = doc.get('segment_start', [])
    if (len(starts) != 33 or not all(_int(x,0,SOURCE['frames']-1) for x in starts)
            or starts != sorted(set(starts))):
        raise ValueError('录像分段异常。')
    pairs, skipped, seen = [], Counter(), set()
    observations = tuple(doc['observations'])
    last_frame = last_sec = -1
    for row in observations:
        _check(row)
        f, g = row['frame'], row['segment']
        if (not _int(f, last_frame+1, SOURCE['frames']-1) or row['sec'] <= last_sec or
                g != sum(t <= f for t in starts) or g == 0 or (g, row['turn']) in seen):
            raise ValueError('重复、乱序或跨段的出招记录。')
        last_frame, last_sec = f, row['sec']
        seen.add((g,row['turn']))
        p = row.get('before')
        if p is not None:
            _check(p, True)
            if p['kind'] == 'player' and f != 12:
                raise ValueError('缺少对应的播放器复核记录。')
        reason = _reject(row)
        if reason:
            skipped[reason] += 1
            continue
        state = Scene(p['actor'], p['turn'], p['hp'], p['foe'], p['foe_hp'])
        pairs.append(Sample(g, f, p['sec'], row['sec'], state, row['skill']))
    return Corpus(observations, tuple(pairs), skipped)


@lru_cache(None)
def corpus():
    return read(json.loads(FILE.read_text(encoding='utf8')))


class History:
    """Keep banners visible even when their pre-action scene was unreadable."""
    def __init__(self, dataset):
        self.actions = {}
        for row in dataset.observations:
            if row['skill']:
                self.actions.setdefault(row['actor'], []).append(row)
        self.pairs = dataset.pairs

    def observed(self, actor):
        return Counter(row['skill'] for row in self.actions.get(actor, ()))


@lru_cache(None)
def history():
    return History(corpus())
