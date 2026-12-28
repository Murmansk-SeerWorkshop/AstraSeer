"""Incremental observations for a single match, independent of engine versions."""
from collections import Counter
from datetime import datetime
from itertools import groupby
from math import isfinite
from operator import itemgetter

from ..reader import spelling
from ..session import Session
from .hud import parse_row
from .text import parse_report


def _action_key(event):
    """Compare like observations across text and HUD, ignoring presentation."""
    kind = event['kind']
    if kind in ('skill', 'switch'):
        value = spelling(event['name'])
    elif kind == 'item':
        value = event['item_id']
    elif kind in ('damage', 'heal'):
        value = event.get('color'), event['amount']
    else:
        return None
    return event['side'], kind, value


def _timestamp(at):
    if isinstance(at, str):
        try:
            stamp = datetime.fromisoformat(at.replace('Z', '+00:00'))
            if stamp.tzinfo is not None:
                return stamp
        except ValueError:
            pass
    return None


def _valid_frame(data):
    """Only pass the decoded montage shape to Session, never partial OCR tokens."""
    if not isinstance(data, dict) or not isinstance(data.get('skills'), list):
        return False
    # Session replaces the frame's source on commit. Never let that turn
    # demo/preview data into a live reading or use it for confirmation.
    if (data.get('source') not in (None, 'ocr', 'live', 'image', 'video')
            or data.get('confidence', 'observed') != 'observed'):
        return False
    if any(not isinstance(s, dict) or type(s.get('slot')) is not int or not 1 <= s['slot'] <= 5
           for s in data['skills']):
        return False
    for side in ('me', 'enemy'):
        pet = data.get(side)
        if not isinstance(pet, dict) or any(pet.get(k) is not None and not isinstance(pet[k], str)
                                            for k in ('name', 'raw_name', 'original_name')):
            return False
        if any(type(pet.get(k)) not in (type(None), int, float) for k in ('hp', 'max', 'pct', 'digits')):
            return False
        if pet.get('condition') not in (None, 'unknown', 'normal', 'controlled', 'immune'):
            return False
    raw = data.get('raw', {})
    return (isinstance(raw, dict) and isinstance(raw.get('banners', {}), dict)
            and all(isinstance(lines, (tuple, list)) for lines in raw.get('banners', {}).values()))


def _overlap(previous, current):
    """Number of leading lines retained from the preceding report window."""
    for size in range(min(len(previous), len(current)), 0, -1):
        if previous[-size:] == current[:size]:
            return size
    return 0


class BattleReport:
    """Consume one ordered battle. Merge returned updates by event_id.

    Text is a rolling log, whereas each Session row owns its own arrays of
    confirmed occurrences. A late confirmation can extend the *same* row.
    The current input is exposed separately from the historical observations.
    """

    def __init__(self):
        self.reset()

    def reset(self):
        self._seq = self._row_id = self._at = self._media_time = None
        self._events = []
        self._visible = []
        self._session = Session()
        self._start_turn(None)

    def _start_turn(self, turn):
        self.turn = turn
        self._values = {'me': {}, 'enemy': {}}
        self._actions = {}
        self._text = []
        self._row_base = Counter()
        self._row_counts = Counter()

    @property
    def events(self):
        """All accepted observations so far, including labelled candidates."""
        return [event.copy() for event in self._events]

    @property
    def visible(self):
        """Only the latest accepted input. Missing fields are unknown."""
        return [event.copy() for event in self._visible]

    def _accept_seq(self, seq):
        if seq is None:
            return True
        if type(seq) is not int or seq < 0 or self._seq is not None and seq <= self._seq:
            return False
        self._seq = seq
        return True

    def _append(self, event):
        update = dict(event, event_id=len(self._events) + 1)
        self._events.append(update)
        return update.copy()

    def _record(self, batch, *, row, overlap=0):
        changes = []
        counts = Counter()
        for position, event in enumerate(batch):
            key = _action_key(event)
            values = self._values[event['side']]
            if key is None:
                # PP, HP, identity and condition can all change back within
                # a turn. Deduplicating against the entire history loses that.
                field = event['kind']
                if field == 'pp':
                    field = ('pp', event.get('slot', event.get('name')))
                if position < overlap or event == values.get(field):
                    continue
                if field == 'active' and event['name'] != values.get(field, {}).get('name'):
                    values.clear()
                values[field] = event
                changes.append(self._append(event))
                continue

            counts[key] += 1
            occurrence = counts[key]
            if row:
                occurrence += self._row_base[key]
                self._row_counts[key] = max(occurrence, self._row_counts[key])
            index = self._actions.get((key, occurrence))
            if index is None:
                self._actions[key, occurrence] = len(self._events)
                if event['kind'] == 'switch' and event['confidence'] == 'observed':
                    values.clear()
                changes.append(self._append(event))
            elif event['confidence'] == 'observed':
                previous = self._events[index]
                if previous['confidence'] == 'candidate' or 'skill_id' in event and 'skill_id' not in previous:
                    # Do not promote fields only present in the weaker reading.
                    self._events[index] = dict(event, event_id=index + 1)
                    changes.append(self._events[index].copy())
        return changes

    def push_text(self, text, *, turn=None, seq=None, source='text'):
        """Parse a report window. No implicit turn is borrowed from the HUD."""
        batch = parse_report(text, turn=turn, source=source)
        if batch and self.turn and max(e['turn'] for e in batch) < self.turn:
            return []
        if not self._accept_seq(seq):
            return []
        self._visible = []
        changes = []
        for number, events in groupby(batch, key=itemgetter('turn')):
            if self.turn and number < self.turn:
                continue
            if number != self.turn:
                self._start_turn(number)
            self._visible = list(events)
            overlap = _overlap(self._text, self._visible)
            changes.extend(self._record(self._visible, row=False, overlap=overlap))
            self._text = self._visible
        return changes

    def push_row(self, row, *, row_id=None, seq=None):
        """Read a stable Session/JSONL row. Reuse its index for in-place updates."""
        row = row if isinstance(row, dict) else {}
        turn = row.get('turn')
        if self.turn and type(turn) is int and 1 <= turn < self.turn:
            return []
        # Video scrubbing can move backwards within a turn even though the
        # capture timestamp and the journal index both increased.
        media = row.get('media_time') if row.get('source') == 'video' else None
        if media is not None:
            if type(media) not in (int, float) or media < 0 or type(media) is float and not isfinite(media):
                return []
            if self._media_time is not None and media < self._media_time:
                return []
        at = _timestamp(row.get('at'))
        if row_id is not None:
            if type(row_id) is not int or row_id < 0 or self._row_id is not None and row_id < self._row_id:
                return []
            new_row = row_id != self._row_id
        else:
            if at and self._at and at < self._at:
                return []
            new_row = bool(at and at != self._at)
        if not self._accept_seq(seq):
            return []
        self._visible = parse_row(row)
        if not self._visible:
            return []
        if media is not None:
            self._media_time = media
        if row_id is not None:
            self._row_id = row_id
        elif at:
            self._at = at
        if turn != self.turn:
            self._start_turn(turn)
        elif new_row:
            self._row_base = self._row_counts.copy()
        return self._record(self._visible, row=True)

    def push_frame(self, data, *, seq=None, source='live'):
        """Pass a decoded HUD frame through Session's existing confirmation."""
        if source not in ('live', 'video', 'image'):
            raise ValueError('source must be live, video or image')
        turn = data.get('turn') if isinstance(data, dict) else None
        if self.turn and type(turn) is int and 1 <= turn < self.turn:
            return []
        if not self._accept_seq(seq):
            return []
        if not _valid_frame(data):
            data = None
        state = self._session.push(data, (None, None), source)
        if state in ('invalid', 'pending', 'restart'):
            self._visible = []
            return []
        return self.push_row(self._session.last, row_id=len(self._session.rows) - 1)
