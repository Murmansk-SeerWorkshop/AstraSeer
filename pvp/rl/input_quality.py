"""Streaming, de-identified input coverage for a single observation source at a time."""
from collections import Counter
import json
from pathlib import Path

from .actions import ACTION_COUNT, ITEM_IDS, ITEM_START, SKILL_SLOTS
from .artifacts import unique_fields
from .demonstrations import human_assignments, identifier, read_corpus
from .inference import _validate
from .observation import ENTITY, GLOBAL, MOVE, unpack
from .reports import encode_report


def _kind(index, waiting):
    if waiting:
        return 'wait'
    if index < SKILL_SLOTS:
        return 'skill'
    if index < ITEM_START:
        return 'switch'
    return 'item:' + str(ITEM_IDS[index-ITEM_START])


class Inputs:
    """Count only real pre-decision rows. Never infer eligibility from a missing field."""
    def __init__(self, *, labeled=False):
        self.size = self.forced = self.voluntary = 0
        self.missing = Counter()
        self.histograms = {}
        self.actions = Counter() if labeled else None

    def add(self, row, action=None):
        _validate(row)
        names, entities, skills, moves, context, mask = unpack(row)
        own = int(entities[:6, 0].argmax())
        foe = 6 + int(entities[6:, 0].argmax())
        legal = int(mask.sum())
        if self.actions is not None:
            if type(action) is not int or not 0 <= action < ACTION_COUNT or not mask[action]:
                raise ValueError('诊断发现缺失或非法的动作标签')
            self.actions[_kind(action, context[GLOBAL.index('wait')])] += 1
        elif action is not None:
            raise ValueError('无标签的观测不能带有动作')
        self.size += 1
        self.forced += int(legal == 1)
        self.voluntary += int(legal > 1)
        counts = dict(legal_actions=legal, own_team=int((names[:6] > 0).sum()),
                      foes_seen=int((names[6:] > 0).sum()),
                      own_skills=int((skills[own] > 0).sum()),
                      own_pp=int(moves[own, :, MOVE.index('pp_known')].sum()),
                      foe_revealed=int((skills[foe] > 0).sum()),
                      inventory=sum(int(context[GLOBAL.index(f'known_{i}')]) for i in ITEM_IDS))
        for key, count in counts.items():
            self.histograms.setdefault(key, Counter())[str(count)] += 1
        for side, idx in (('own', own), ('foe', foe)):
            for label in ('hp', 'control', 'stages'):
                self.missing[side+'_'+label] += int(not entities[idx, ENTITY.index(label+'_known')])
        for label in ('panel', 'resist'):
            self.missing['own_'+label] += int(not entities[own, ENTITY.index(label+'_known')])
        self.missing['own_max'] += int(not entities[own, ENTITY.index('hp_upper')])
        # A partial skill bar or inventory is incomplete even if one slot is known.
        self.missing['own_skills'] += int(counts['own_skills'] < SKILL_SLOTS)
        self.missing['own_pp'] += int(counts['own_pp'] < SKILL_SLOTS)
        self.missing['inventory'] += int(counts['inventory'] < len(ITEM_IDS))
        self.missing['mask'] += int(not legal)

    def report(self):
        if not self.size:
            raise ValueError('没有可诊断的单侧观测')
        missing = {k: dict(count=n, fraction=round(n/self.size, 6)) for k, n in self.missing.items()}
        result = dict(observations=self.size, forced=self.forced, voluntary=self.voluntary,
                      missing=missing, histograms={k: dict(v) for k, v in self.histograms.items()})
        if self.actions is not None:
            result['actions'] = dict(self.actions)
        return result


def visible_inputs(path):
    """Read stand-alone, player-visible dictionaries. Do not run a policy or label these."""
    inputs = Inputs()
    with Path(path).open(encoding='utf-8-sig') as stream:
        for i, line in enumerate(stream, 1):
            if line.strip():
                try:
                    inputs.add(encode_report(json.loads(line, object_pairs_hook=unique_fields)))
                except (TypeError, ValueError, KeyError, OverflowError) as error:
                    raise ValueError(f'可见战报第 {i} 行，{error}') from error
    return inputs.report()


def source_counts(selected):
    sources = Counter(identifier(g.source_id) for g in selected)
    return dict(games=len(selected), sources=len(sources),
                largest_source_fraction=round(max(sources.values())/len(selected), 6),
                two_human_games=sum(len(g.sides) == 2 for g in selected))


def human_inputs(path, metadata=None):
    """The corpus must pass as a whole. Analyze only confirmed train perspectives."""
    games, checksum = read_corpus(path)
    if metadata is not None:
        human_assignments(metadata, games, checksum)
    selected = [g for g in games if g.split == 'train']
    if not selected:
        raise ValueError('示范没有已确认的 train 整局')
    inputs = Inputs(labeled=True)
    sides = [0, 0]
    for game in selected:
        for episode in game.episodes:
            sides[episode.side] += 1
            for report, action in zip(episode.reports, episode.actions, strict=True):
                inputs.add(encode_report(report), action)
    return dict(source_counts(selected), perspectives_by_side=sides, inputs=inputs.report())
