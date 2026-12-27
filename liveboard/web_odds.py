"""Bounded HUD-only input and per-game inference for the local web board."""
from collections import OrderedDict
from importlib import import_module
import json
from pathlib import Path
import re
import sys
from threading import Lock


DEFAULT_MODEL = Path(__file__).resolve().parents[1] / '.cache' / 'prior' / 'bars.json'
MAX_BYTES = 64 * 1024
_POINT = ('turn', 'win', 'draw', 'loss', 'calibrated', 'source', 'message')
_MISSING = '未找到可用的本地胜率模型，仍可记录血条和回合。'
_DISABLED = '胜率估计已关闭，仍可记录血条和回合。'


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError
    return row


def _number(value, low, high):
    return type(value) is int and low <= value <= high


def _unit(unit, own):
    fields = {'name', 'source', 'hp', 'max'} if own else {'name', 'source', 'pct'}
    if type(unit) is not dict or unit.keys() not in (fields, fields | {'id'}):
        return False
    name = unit['name']
    if (not isinstance(name, str) or not re.fullmatch(r'[一-鿿A-Za-z0-9][一-鿿A-Za-z0-9·-]{0,31}', name)
            or unit['source'] not in ('ocr', 'manual')
            or 'id' in unit and not _number(unit['id'], 1, 99999)):
        return False
    if own:
        return _number(unit['max'], 1, 99999) and _number(unit['hp'], 0, unit['max'])
    return type(unit['pct']) in (int, float) and 0 <= unit['pct'] <= 100


def decode(raw):
    """Accept only complete pre-choice bars or an explicit turn-only break."""
    if len(raw) > MAX_BYTES:
        raise ValueError
    payload = json.loads(raw.decode('utf8'), object_pairs_hook=_unique)
    if type(payload) is not dict or payload.keys() != {'game', 'rows'}:
        raise ValueError
    game, rows = payload['game'], payload['rows']
    if (not isinstance(game, str) or not re.fullmatch('[0-9a-f]{32}', game)
            or type(rows) is not list or len(rows) > 50):
        raise ValueError
    previous = 0
    for row in rows:
        if type(row) is not dict or not _number(row.get('turn'), previous + 1, 50):
            raise ValueError
        previous = row['turn']
        if row.keys() == {'turn'}:
            continue
        if (row.keys() != {'turn', 'me', 'enemy'} or not _unit(row['me'], True)
                or not _unit(row['enemy'], False)):
            raise ValueError
    return game, rows


class WebOdds:
    """Only Timeline retains decisions. Limit the number of open tab histories."""
    def __init__(self, predictor=None, *, message=_MISSING):
        self._predictor = None
        self._standard = {}
        self._unsupported = set()
        self._message = message
        self._games = OrderedDict()
        self._lock = Lock()
        if getattr(sys, 'frozen', False):
            self._message = _DISABLED
        elif (predictor is not None and predictor.trained and predictor.view == 'bars'
              and predictor.purpose in ('training', 'baseline')):
            self._predictor = predictor
            self._message = ('模拟基线估计，仅依据双方名称和血条。' if predictor.purpose == 'baseline'
                             else '模型估计，仅依据双方名称和血条。')
            # A valid standard species may lack a build in the prior's train
            # split. Treat that decision as a gap before it can reject a suffix.
            eligible = getattr(predictor, '_train', None) if predictor.purpose == 'baseline' else None
            if eligible is not None:
                pool = import_module('pvp.catalog').data()
                self._standard = {pet['name']: uid for uid, pet in pool.items()}
                self._unsupported = pool.keys() - eligible

    def info(self):
        return dict(ready=self._predictor is not None, message=self._message)

    def _uncovered(self, row):
        if not self._unsupported or 'me' not in row or not row['me']['hp'] or not row['enemy']['pct']:
            return False
        uncovered = False
        for unit in (row['me'], row['enemy']):
            uid = self._standard.get(unit['name'])
            if uid is None or unit.get('id', uid) != uid:
                return False
            uncovered = uncovered or uid in self._unsupported
        return uncovered

    def sync(self, game, rows):
        if self._predictor is None:
            return dict(self.info(), points=[])
        with self._lock:
            timeline = self._games.pop(game, None)
            if not rows:
                return dict(self.info(), points=[])
            try:
                if timeline is None:
                    timeline = import_module('liveboard.odds').Timeline(self._predictor)
                gaps = {row['turn'] for row in rows if self._uncovered(row)}
                if gaps:
                    rows = [dict(turn=r['turn']) if r['turn'] in gaps else r for r in rows]
                results = timeline.sync(rows, mode='hud')
                points = [{k: row[k] for k in _POINT} for row in results]
                for point in points:
                    if point['turn'] in gaps:
                        point['message'] = '模拟基线未覆盖本回合的精灵，历史状态已重置。'
            except Exception:
                # Discard only the failing game's state, never expose backend errors.
                return dict(ready=False, message='本次胜率估计失败，请核对回合和血条。', points=[])
            self._games[game] = timeline
            if len(self._games) > 4:
                self._games.popitem(last=False)
            return dict(self.info(), points=points)


def load(path=None, *, enabled=True):
    """Keep the optional model and its dependencies out of frozen builds."""
    if not enabled or getattr(sys, 'frozen', False):
        return WebOdds(message=_DISABLED)
    try:
        model = DEFAULT_MODEL if path is None else Path(path)
        # Never follow a default file or parent-directory link into another
        # location. Only an explicit CLI argument may select a checkpoint.
        if path is None and (model.name != 'bars.json' or model.resolve() != model or not model.is_file()):
            return WebOdds()
        backend = import_module('liveboard.odds')
        return WebOdds(backend.load_predictor(model, view='bars'))
    except Exception:
        return WebOdds(message='本地胜率模型加载失败，请检查文件和运行依赖。')
