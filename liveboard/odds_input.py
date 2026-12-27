"""Bounded local file input. Timeline owns interpretation and deduplication."""
from datetime import datetime
import json
from math import isfinite
from pathlib import Path
import re


_MAX_BYTES = 4 * 1024 * 1024
_MAX_ROWS = 4096
_TURN = re.compile(r'(?:^|[;；,，。!！|]|\s(?=第))\s*[\[【]?'
                   r'(?:第?\s*(\d{1,3})\s*回合|回合\s*[:：]?\s*(\d{1,3})(?!\d))')
_HUD_LISTS = ('skills', 'skill_events', 'damage_events', 'heal_events')


class InputError(ValueError):
    """Safe to display. Never include a path, original text or parser exception."""


def text_rows(text):
    """Keep nonempty lines including repeats. Do not infer missing headings."""
    if not isinstance(text, str) or '\x00' in text:
        raise InputError('请输入纯文字战报。')
    if len(text) > _MAX_BYTES or len(text.encode('utf8', 'surrogatepass')) > _MAX_BYTES:
        raise InputError('战报超过 4 MiB，请只导入一局。')
    result = []
    turn = 0
    for i, line in enumerate(text.removeprefix('\ufeff').splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if len(line) > 4096 or len(result) >= _MAX_ROWS:
            raise InputError('文字战报最多 4096 行，每行最多 4096 字符。')
        for heading in _TURN.finditer(line):
            number = int(heading[1] or heading[2])
            if number < turn:
                raise InputError(f'第 {i} 行回合倒退，请分局导入。')
            turn = number
        result.append(line)
    return result


def _object(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError
    return row


def _finite(value):
    number = float(value)
    if not isfinite(number):
        raise ValueError
    return number


def _decode(source, line):
    try:
        return json.loads(source, object_pairs_hook=_object, parse_constant=_finite, parse_float=_finite)
    except json.JSONDecodeError as exc:
        raise InputError(f'第 {line + exc.lineno - 1} 行 JSON 格式错误。') from None
    except (ValueError, RecursionError):
        raise InputError(f'第 {line} 行存在重复字段、无效数字或嵌套过深。') from None


def _records(text, suffix):
    if suffix == '.json' or text.lstrip().startswith('['):
        data = _decode(text, 1)
        yield from enumerate(data if isinstance(data, list) else [data], 1)
    else:
        for i, line in enumerate(text.split('\n'), 1):
            if line.strip():
                yield i, _decode(line, i)


def _report_order(row, i):
    # Reuse the one-sided field allowlists without loading NumPy or encoding
    # features. Full numerical validation belongs to the predictor.
    from pvp.rl import reports
    try:
        data = reports._fields(row, reports._REPORT)
        own, _ = reports._team(data.get('me'), data.get('bench', ()), True)
        rival, _ = reports._team(data.get('enemy'), data.get('enemy_bench', ()), False)
        for team, private in ((own, True), (rival, False)):
            for unit in team:
                reports._health(unit, private)
        if data['turn'] > 50:
            raise ValueError
    except (TypeError, ValueError):
        raise InputError(f'第 {i} 行不符合标准单侧战报格式，请核对精灵编号、回合或私有字段。') from None
    # Complete report_view snapshots preserve original roster order on switches.
    if 'position' in data['me'] and 'bench' in data:
        return tuple(unit['uid'] for unit in own)


def _opening(row):
    summary, events = row.get('summary'), row.get('events')
    return (isinstance(summary, str) and summary.startswith('首次记录')
            or isinstance(events, list) and any(isinstance(e, dict) and e.get('text') == '首次记录'
                                               for e in events))


def _is_hud(row, sides):
    if (row.get('schema') not in (None, 'battle-screen-v1')
            or any(k in row for k in ('winner', 'outcome', 'enemy_bench', 'mask'))):
        return False
    for key in _HUD_LISTS:
        if key in row and (not isinstance(row[key], list) or not all(isinstance(x, dict) for x in row[key])):
            return False
    observed = {'name', 'id', 'hp', 'max', 'pct', 'condition'}
    return (any(observed.intersection(pet) for pet in sides) or any(row.get(key) for key in _HUD_LISTS)
            or row.get('status') in ('normal', 'controlled', 'immune'))


def _structured(text, suffix):
    rows, identifiers = [], {}
    mode = order = stamp = media = None
    for i, row in _records(text, suffix):
        if len(rows) >= _MAX_ROWS:
            raise InputError('战报最多 4096 条记录，请只导入一局。')
        if not isinstance(row, dict):
            raise InputError(f'第 {i} 行应为一条看板或单侧战报记录。')
        turn = row.get('turn')
        if type(turn) is not int or not 1 <= turn <= 999:
            raise InputError(f'第 {i} 行缺少有效回合号。')
        sides = (row.get('me', {}), row.get('enemy', {}))
        if not all(isinstance(side, dict) for side in sides):
            raise InputError(f'第 {i} 行双方精灵信息格式错误。')
        kind = 'report' if any('uid' in side for side in sides) else 'hud'
        if mode and kind != mode:
            raise InputError(f'第 {i} 行输入类型改变，请分开导入看板记录和单侧战报。')
        mode = kind
        if rows and (turn < rows[-1]['turn'] or _opening(row)):
            raise InputError(f'第 {i} 行回合倒退或出现新局，请分局导入。')
        if mode == 'report':
            current = _report_order(row, i)
            if current and order and current != order:
                raise InputError(f'第 {i} 行我方阵容或观测视角改变，请分局导入。')
            order = current or order
        else:
            if not _is_hud(row, sides):
                raise InputError(f'第 {i} 行不符合看板记录格式。')
            for key in ('game', 'game_id', 'match_id', 'session_id'):
                if key in row and identifiers.setdefault(key, row[key]) != row[key]:
                    raise InputError(f'第 {i} 行对局编号改变，请分局导入。')
            if row.get('at') is not None:
                try:
                    at = datetime.fromisoformat(row['at'])
                    if at.tzinfo is None or stamp and at < stamp:
                        raise ValueError
                except (TypeError, ValueError):
                    raise InputError(f'第 {i} 行记录时间无效或倒退，请检查记录顺序。') from None
                stamp = at
            if row.get('source') == 'video' and row.get('media_time') is not None:
                seconds = row['media_time']
                if type(seconds) not in (int, float) or seconds < 0 or media is not None and seconds < media:
                    raise InputError(f'第 {i} 行视频时间无效或倒退，请检查记录顺序。')
                media = seconds
        rows.append(row)
    return mode, rows


def load_rows(path):
    """Read a single local UTF-8 export without silently dropping invalid rows."""
    try:
        file = Path(path)
        if not file.is_file():
            raise OSError
        with file.open('rb') as source:
            raw = source.read(_MAX_BYTES + 1)
    except (OSError, ValueError, TypeError):
        raise InputError('无法读取战报，请检查文件和读取权限。') from None
    if len(raw) > _MAX_BYTES:
        raise InputError('战报超过 4 MiB，请只导入一局。')
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise InputError('战报须为 UTF-8 编码的 JSON、JSONL 或 TXT 文件。') from None
    suffix = file.suffix.lower()
    mode, rows = ('text', text_rows(text)) if suffix == '.txt' else _structured(text, suffix)
    if not rows:
        raise InputError('文件中没有战报记录。')
    return mode, rows
