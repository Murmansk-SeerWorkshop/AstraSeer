"""One causal decision stream for one game and one observing side.

The screen adapter never fabricates a skill mask. A complete legal action list
can only come from a trusted, pre-decision report such as Arena.report(side).
This module is source-only. Importing it does not import NumPy or PyTorch.
"""
from copy import deepcopy
from dataclasses import dataclass
from itertools import groupby
from math import isfinite
from pathlib import Path
import re
import unicodedata

from pvp.catalog import DEFAULT, data, profile, skill
from pvp.items import ITEMS
from pvp.rl import reports as schema
from pvp.rl.actions import ACTION_COUNT, ITEM_IDS, ITEM_START, SKILL_SLOTS
from .battle_report import parse_row


def load_predictor(path, *, calibration=None, view='bars'):
    """Load an explicitly chosen local artifact, never a pickled predictor object."""
    path = Path(path)
    if path.suffix.lower() == '.json':
        if calibration is not None or view != 'bars':
            raise ValueError('模拟基线只支持血条视角，不能附加其他校准表。')
        from pvp.rl.prior import Prior
        predictor = Prior.load(path)
    elif path.suffix.lower() == '.pt':
        from pvp.rl.inference import Predictor
        predictor = Predictor.from_checkpoint(path, calibration=calibration, view=view, device='cpu')
    else:
        raise ValueError('请选择本地模拟基线 .json 或可信的正式策略 .pt。')
    if not _ready(predictor):
        raise ValueError('尚无可展示的权重。初始、快速实验和自检权重不能用于胜率显示。')
    return predictor


def _ready(net):
    return bool(net is not None and net.trained and net.purpose in ('training', 'baseline')
                and (net.purpose != 'baseline' or net.view == 'bars'))


def field_reports():
    """Pre-decision portion of the eight manually transcribed, consecutive turns."""
    from tools.audit_field import observations
    op, turns = observations()
    revealed = []
    result = []
    for i, row in enumerate(turns):
        before = row['before']
        me = dict(uid=op['actor'], hp=before['active'], max=op['max'])
        enemy = dict(uid=op['foe'], pct=before['foe_pct'])
        reading = dict(turn=row['turn'], me=me, enemy=enemy)
        if i:
            prev = turns[i-1]
            me['last_used'] = prev['skill']
            enemy['last_used'] = prev['foe_skill']
            if prev['foe_skill'] not in revealed:
                revealed.append(prev['foe_skill'])
            enemy['revealed'] = revealed.copy()
            reading['first'] = 'me' if prev['first'] == 'actor' else 'enemy'
        # PP keys in the transcription give IDs, not display positions, caps
        # or proof of legality. Do not invent a mapping for the policy head.
        result.append(reading)
    return result


_TEXT = re.compile(
    r'第?\s*(\d{1,2})\s*回合\s*[,|;]?\s*(?:我|己)方\s*:?\s*(\S+?)\s+'
    r'(\d{1,5})\s*/\s*(\d{1,5})\s*[,|;]?\s*(?:对|敌)方\s*:?\s*(\S+?)\s+'
    r'(\d{1,3}(?:\.\d{1,2})?)\s*%\s*。?')
_SIDES = ('me', 'enemy')


def _text(text):
    if not isinstance(text, str):
        raise ValueError('每个决策需一行文本。')
    m = _TEXT.fullmatch(unicodedata.normalize('NFKC', text.strip()))
    if not m:
        raise ValueError('请仅填写出招前读数，例如「第4回合 我方帝皇之戎 857/957 对方天奔流·东辉 100.0%」。')
    turn, me, hp, cap, enemy, bar = m.groups()
    names = {key: uid for uid, pet in data().items() for key in (str(uid), pet['name'])}
    if me not in names or enemy not in names:
        raise ValueError('请使用标准名单的精灵全名或编号。')
    return dict(turn=int(turn), me=dict(uid=names[me], hp=int(hp), max=int(cap)),
                enemy=dict(uid=names[enemy], pct=float(bar)))


def _validate(report):
    """Pure-Python report boundary, also when a lightweight baseline is in use."""
    r = schema._fields(report, schema._REPORT)
    schema._number(r.get('turn'), 1, 50)
    if any(type(r.get(key, False)) is not bool for key in ('replacement', 'wait')):
        raise ValueError('补位和等待标记须为布尔值。')
    if 'skills' in r:
        if not isinstance(r.get('me'), dict) or 'skills' in r['me']:
            raise ValueError('请仅填写一组己方技能。')
        r['me'] = dict(r['me'], skills=r.pop('skills'))
    slots = [None] * SKILL_SLOTS
    for side, bench in zip(_SIDES, ('bench', 'enemy_bench')):
        own = side == 'me'
        team, active = schema._team(r.get(side), r.get(bench, ()), own)
        for i, unit in enumerate(team):
            schema._health(unit, own)
            if own:
                if 'max' in unit:
                    schema._number(unit['max'], 1)
                if 'hp' in unit:
                    schema._number(unit['hp'], 0, unit.get('max', 100000))
            if 'last_used' in unit:
                skill(unit['uid'], schema._number(unit['last_used'], 1))
            for j, move, _ in schema._moves(unit, own):
                if own and i == active:
                    slots[j] = move.id
    mask = schema._mask(r, slots, r.get('bench', ()), schema._inventory(r))
    if 'mask' in r:
        r['mask'] = list(mask)
    return r


def _complete(r):
    return (all(r['me'].get(key) is not None for key in ('hp', 'max'))
            and r['enemy'].get('pct') is not None
            and (r.get('replacement') or r.get('wait') or r['me']['hp'] > 0 and r['enemy']['pct'] > 0))


def _bars(r):
    return dict(turn=r['turn'], me={k: r['me'][k] for k in ('uid', 'hp', 'max')},
                enemy={k: r['enemy'][k] for k in ('uid', 'pct')})


def _hud_turn(turn, rows):
    """Freeze at the first complete choice snapshot, never backfill from a cast."""
    names = {pet['name']: uid for uid, pet in data().items()}
    reason = '等待双方在场精灵和血条确认'
    for raw in rows:
        for key in ('skill_events', 'damage_events', 'heal_events', 'item_events', 'switch_events'):
            if raw.get(key):
                return None, '已出现出招或结算，缺少决策前读数'
        if raw.get('phase') not in (None, '出招', '选招', 'choice', 'decision'):
            return None, '未确认出招时点'
        events = [e for e in parse_row(raw) if e['confidence'] == 'observed']
        report = dict(turn=turn, me={}, enemy={})
        for e in events:
            unit = report[e['side']]
            if e['kind'] == 'active':
                uid = names.get(e['name'])
                if uid is None or e.get('pet_id', uid) != uid:
                    reason = '精灵未在标准池或编号冲突'
                    continue
                unit['uid'] = uid
            elif e['kind'] == 'hp':
                if e['side'] == 'me':
                    unit.update(hp=e['hp'], max=e['max_hp'])
                else:
                    unit.update(pct=e['pct'])
            elif e['kind'] == 'condition':
                unit['condition'] = e['condition']
        if not all(report[k].get('uid') in DEFAULT for k in _SIDES) or not _complete(report):
            continue
        # OCR can confirm a counter without confirming its title. Do not pair
        # an uncertain name or a different species' move with these numbers.
        me = report['me']
        available = profile(me['uid'])['skills']
        used, slots = set(), set()
        for e in events:
            if e['kind'] != 'pp' or e['side'] != 'me' or not e.get('name'):
                continue
            mids = {m['id'] for m in available if m['name'] == e['name']}
            if len(mids) != 1 or e['slot'] in slots:
                continue
            mid = mids.pop()
            if mid in used or skill(me['uid'], mid).fifth != (e['slot'] == 5):
                continue
            me.setdefault('skills', []).append(dict(slot=e['slot'], id=mid, pp=e['pp'], max_pp=e['max_pp']))
            used.add(mid)
            slots.add(e['slot'])
        return _validate(report), ''
    return None, reason


def _phase(r):
    return '等待' if r.get('wait') else '补位' if r.get('replacement') else '出招'


@dataclass(frozen=True)
class _Input:
    turn: int
    phase: str
    report: dict | None
    issue: str = ''


def _decisions(rows, mode):
    if mode == 'hud':
        def turn_of(row):
            if not isinstance(row, dict):
                raise ValueError('看板行需要 JSON 对象。')
            return schema._number(row.get('turn'), 1, 50)
        for turn, same in groupby(rows, turn_of):
            report, issue = _hud_turn(turn, same)
            yield _Input(turn, '出招', report, issue)
    elif mode in ('report', 'text'):
        for row in rows:
            r = _validate(_text(row) if mode == 'text' else deepcopy(row))
            yield _Input(r['turn'], _phase(r), r, '' if _complete(r) else '双方血条不完整，暂停估计')
    else:
        raise ValueError('仅支持 hud、report、text 三种输入。')


def _choices(report, probs):
    mask = report.get('mask')
    if probs is None or report.get('wait') or not mask or not any(mask):
        return []
    if (len(probs) != ACTION_COUNT or not all(0 <= x <= 1 for x in probs)
            or abs(sum(probs)-1) > 1e-5 or any(p > 1e-6 and not ok for p, ok in zip(probs, mask))):
        raise ValueError('模型动作概率和合法动作不一致。')
    me = report['me']
    slots = {m.get('slot', i+1)-1: m['id'] for i, m in enumerate(me.get('skills') or ())
             if m and m.get('id')}
    results = []
    for i in sorted(range(len(probs)), key=lambda j: -probs[j]):
        if not mask[i]:
            continue
        if i < SKILL_SLOTS:
            label = skill(me['uid'], slots[i]).name
        elif i < ITEM_START:
            unit = report['bench'][i-SKILL_SLOTS]
            label = '切换 · ' + profile(unit['uid'])['name']
        else:
            label = '道具 · ' + ITEMS[ITEM_IDS[i-ITEM_START]].name
        results.append(dict(label=label, slot=i, probability=float(probs[i])))
    return results[:3]


def _predict(net, item, state, gap):
    r = item.report
    me, enemy = (r or {}).get('me', {}), (r or {}).get('enemy', {})
    out = dict(turn=item.turn, phase=item.phase, me=profile(me['uid'])['name'] if me else '',
               enemy=profile(enemy['uid'])['name'] if enemy else '',
               hp=me.get('hp'), max=me.get('max'), pct=enemy.get('pct'),
               win=None, loss=None, draw=None, calibrated=False, source='none', choices=[], message='')
    notes = ['回合缺失，历史状态已重置'] if gap else []
    if item.issue:
        notes.append(item.issue)
    elif not _ready(net):
        notes.append('等待可用模型' if net is None else '测试或未训练权重不显示胜率')
    else:
        pred = net.predict(_bars(r) if net.view == 'bars' else deepcopy(r), state)
        scores = [float(v) for v in (pred.win, pred.draw, pred.loss)]
        if not all(isfinite(v) and 0 <= v <= 1 for v in scores) or abs(sum(scores)-1) > 1e-5:
            raise ValueError('模型胜平负概率无效。')
        out['win'], out['draw'], out['loss'] = scores
        out['calibrated'] = bool(pred.calibrated)
        out['source'] = 'baseline' if net.purpose == 'baseline' else 'model'
        notes.append('模拟基线估计' if out['source'] == 'baseline' else '模型估计')
        notes.append('仅离线校准' if out['calibrated'] else '未校准')
        if net.view == 'full':
            out['choices'] = _choices(r, pred.probabilities)
            if not out['choices'] and not r.get('wait'):
                notes.append('可用动作未确认')
        else:
            notes.append('仅依据双方名称和血条')
        out['message'] = ' · '.join(notes)
        return out, pred.state
    out['message'] = ' · '.join(notes)
    return out, None


class Timeline:
    """One player's history. Edits invalidate only the changed suffix.

    Call sync with all rows after an edit. Reset or create a new instance
    whenever the game, observer, or predictor changes. No history is saved.
    """
    def __init__(self, predictor=None):
        self.predictor = predictor
        self._cache = []
        self._mode = None

    @property
    def reports(self):
        return [deepcopy(item.report) for item, _, _ in self._cache if not item.issue]

    def sync(self, rows, *, mode='hud'):
        inputs = []
        for item in _decisions(rows, mode):
            if inputs and item.turn < inputs[-1].turn:
                raise ValueError('回合倒退。请先分局，校对时替换原行。')
            if inputs and (inputs[-1].turn, inputs[-1].phase) == (item.turn, item.phase):
                inputs[-1] = item
            else:
                inputs.append(item)
        cache = self._cache if mode == self._mode else []
        offset = 0
        while offset < min(len(cache), len(inputs)) and cache[offset][0] == inputs[offset]:
            offset += 1
        new = cache[:offset]
        for item in inputs[offset:]:
            gap = item.turn > (new[-1][0].turn if new else 0) + 1
            previous = new[-1][2] if new and not gap else None
            result, state = _predict(self.predictor, item, previous, gap)
            new.append((item, result, state))
        self._cache, self._mode = new, mode
        return [deepcopy(result) for _, result, _ in new]
