"""Causal bar-only features shared by supervised fitting and stdlib inference."""
from dataclasses import dataclass
from functools import lru_cache
from math import isfinite

from ..catalog import DEFAULT, effectiveness, profile
from .reports import _REPORT, _RIVAL, _SELF


# A difference of visible IDs is a feature, never a lookup of a hidden build.
IDS = tuple(sorted(DEFAULT))
FEATURES = ('intercept', 'turn', 'health', 'low', 'fresh', 'element', 'seen',
            'late_seen', 'recent_change', 'pressure', *(f'active_{i}' for i in IDS))


@dataclass(frozen=True, slots=True)
class _Frame:
    turn: int
    own: int
    hp: int       # Both active health bars rounded to thousandths.
    enemy: int
    pct: int

    def __post_init__(self):
        _integer(self.turn, 1, 50)
        _integer(self.hp, 0, 1000)
        _integer(self.pct, 0, 1000)
        if any(type(uid) is not int or uid not in DEFAULT for uid in (self.own, self.enemy)):
            raise ValueError('血条估计只支持标准精灵编号')


@dataclass(frozen=True, slots=True)
class Prefix:
    """One latest pre-decision measurement per turn. Never contains an action."""
    frames: tuple[_Frame, ...] = ()

    def __post_init__(self):
        if (type(self.frames) is not tuple or len(self.frames) > 50
                or any(type(f) is not _Frame for f in self.frames)
                or any(a.turn >= b.turn for a, b in zip(self.frames, self.frames[1:]))):
            raise ValueError('前缀需要按回合严格递增的血条观察')
        if len({f.own for f in self.frames}) > 6 or len({f.enemy for f in self.frames}) > 6:
            raise ValueError('标准 6v6 每侧最多出现六只精灵')

    def before(self, turn):
        if type(turn) is not int or not 1 <= turn <= 50:
            raise ValueError('更正起始回合应为 1～50')
        return Prefix(tuple(f for f in self.frames if f.turn < turn))


def _fields(row, allowed):
    if type(row) is not dict or row.keys() - allowed:
        raise ValueError('战报含不支持的字段，不能提交隐藏配置、指令或结果')
    return row


def _integer(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError('回合、精灵编号或体力不是范围内的整数')
    return value


def read(report):
    """Read only the six public leaves. Do not infer missing values from a prefix."""
    r = _fields(report, _REPORT)
    turn = _integer(r.get('turn'), 1, 50)
    me = _fields(r.get('me'), _SELF)
    enemy = _fields(r.get('enemy'), _RIVAL)
    a, b = me.get('uid'), enemy.get('uid')
    # Vanishing 4643 can present 0/0 during replacement.
    cap = _integer(me.get('max'), 0 if a == 4643 else 1, 100000)
    hp = _integer(me.get('hp'), 0, cap)
    pct = enemy.get('pct')
    if type(pct) not in (int, float) or not 0 <= pct <= 100 or not isfinite(pct):
        raise ValueError('缺少有效的对方百分比血条')
    return _Frame(turn, a, (2000*hp + cap)//(2*cap) if cap else 0, b, int(pct*10+.5))


@lru_cache(maxsize=24*24)
def _edge(a, b):
    me, foe = profile(a)['element'], profile(b)['element']
    return (effectiveness(me, foe) - effectiveness(foe, me))/4


def advance(frame, state=None):
    """Same-turn corrections replace the previous reading. Branch from before(t) to rewind."""
    if state is not None and type(state) is not Prefix:
        raise ValueError('前缀必须来自同一局同一侧的血条估计')
    past = state.frames if state is not None else ()
    if past and past[-1].turn > frame.turn:
        raise ValueError('回合倒退，请先回退到更正回合之前的前缀')
    if past and past[-1].turn == frame.turn:
        past = past[:-1]
    frames = past + (frame,)
    seen = (len({f.enemy for f in frames}) - len({f.own for f in frames}))/3
    # Changes are measured only across consecutive readings of the same active
    # ID. A newly visible ID is not evidence of a knockout or a full bench.
    recent, pressure = 0., 0.
    for prev, now in zip(frames, frames[1:]):
        recent = 0.
        if prev.turn + 1 == now.turn:
            if prev.own == now.own:
                recent += (now.hp - prev.hp)/1000
            if prev.enemy == now.enemy:
                recent -= (now.pct - prev.pct)/1000
        pressure += recent
    t = frame.turn / 50
    hp, pct = frame.hp, frame.pct
    x = (1., t, (hp-pct)/1000, int(pct < 300)-int(hp < 300),
         int(hp == 1000)-int(pct == 1000), _edge(frame.own, frame.enemy),
         seen, t*seen, recent, max(-1., min(1., pressure/4)),
         *(int(frame.own == uid)-int(frame.enemy == uid) for uid in IDS))
    return x, Prefix(frames)
