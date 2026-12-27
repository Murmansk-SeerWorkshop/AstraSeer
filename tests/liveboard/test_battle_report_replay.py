"""Backtest the input adapters against the repository's public transcriptions.

These records have no pixels. Looking up the transcribed IDs supplies labels
for the parser, never PP caps, unobserved loadouts, hidden status or estimates.
"""
import json
from pathlib import Path
import unittest

from liveboard.battle_report import BattleReport
from liveboard.reader import roster


REPLAYS = Path(__file__).resolve().parents[2] / 'replays'


def move_name(pet, uid):
    return next(s['name'] for s in pet['skills'] if s['id'] == uid)


class PublicReadings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pets = {pet['id']: pet for pet in roster().values()}

    def test_eight_turn_opening(self):
        opening = json.loads((REPLAYS / 'field/alpha_opening.json').read_text(encoding='utf8'))
        tail = json.loads((REPLAYS / '逐回合实战.json').read_text(encoding='utf8'))
        turns = opening['turns'] + [r for r in tail if r['bvid'] == opening['bvid'] and 6 <= r['turn'] <= 8]
        self.assertEqual([r['turn'] for r in turns], list(range(1, 9)))
        me, enemy = self.pets[opening['actor']], self.pets[opening['foe']]
        report = BattleReport()
        expected, bars, counters = [], [], []
        for r in turns:
            turn = r['turn']
            # Timestamps here refer to separate visible banners, not the
            # order of two members in a single HUD array.
            timeline = []
            for actor in ('actor', 'foe'):
                side, pet, uid = (('me', me, r['skill']) if actor == 'actor'
                                  else ('enemy', enemy, r['foe_skill']))
                skill = dict(side=side, owner=pet['name'], name=move_name(pet, uid), source='field')
                timeline.append((r['banners'][actor], dict(skill_events=[skill])))
            for key, side in (('hit', 'enemy'), ('foe_hit', 'me')):
                if key in r:
                    hit = r[key]
                    damage = dict(side=side, kind='red', amount=hit['damage'])
                    timeline.append((hit['time'], dict(damage_events=[damage])))
            for _, fields in sorted(timeline, key=lambda pair: pair[0]):
                row = dict(turn=turn, source='field', **fields)
                report.push_row(row)
                self.assertEqual(report.push_row(row), [])
            order = [('me', r['skill']), ('enemy', r['foe_skill'])]
            expected.extend(order if r['first'] == 'actor' else reversed(order))
            after = r['after']
            hud = dict(turn=turn, source='field', me=dict(hp=after['active'], max=opening['max']),
                       enemy=dict(pct=after['foe_pct']))
            bars.append([e.get('hp', e.get('pct')) for e in report.push_row(hud) if e['kind'] == 'hp'])
            # These PP readings have skill IDs but no slot positions or caps.
            names = {move_name(me, int(k)): pp for k, pp in after['pp'].items()}
            text = '\n'.join(f'我方{name} PP {pp}' for name, pp in names.items())
            updates = report.push_text(text, turn=turn, source='field')
            actual = {e['name']: e['pp'] for e in updates if e['kind'] == 'pp'}
            self.assertEqual(actual, names)
            self.assertFalse(any('max_pp' in e or 'slot' in e for e in updates))
            counters.append(actual)
        self.assertEqual([pair[0] for pair in bars], [907, 749, 857, 957, 699, 749, 762, 879])
        self.assertEqual([pair[1] for pair in bars], [100.0] * 6 + [87.2, 56.8])
        self.assertEqual([c['瀚·星火灼夜'] for c in counters[3:6]], [4, 4, 0])
        self.assertEqual([c['宇·列卿如阳'] for c in counters[3:6]], [2, 4, 0])
        events = report.events
        self.assertTrue(all(e['confidence'] == 'observed' and e['source'] == 'field' for e in events))
        self.assertFalse(any(e['kind'] in ('item', 'condition', 'switch') for e in events))
        self.assertEqual([(e['side'], e['skill_id']) for e in events if e['kind'] == 'skill'], expected)
        self.assertEqual([(e['turn'], e['side'], e['amount']) for e in events if e.get('color') == 'red'],
                         [(4, 'me', 204), (6, 'enemy', 520), (7, 'enemy', 141),
                          (8, 'me', 0), (8, 'enemy', 423)])

    def test_preview_candidates_cannot_become_observed(self):
        reports = {}
        unknown = 0
        for line in (REPLAYS / 'banners.jsonl').read_text(encoding='utf8').splitlines():
            b = json.loads(line)
            report = reports.setdefault(b['game'], BattleReport())
            pet = self.pets[b['actor_candidate']]
            side = 'me' if b['side'] == 'L' else 'enemy'
            banner = dict(side=side, owner=pet['name'], name=move_name(pet, b['skill_candidate']),
                          source='matched', owner_pending=True)
            row = dict(turn=b['turn_hint'], source='preview', skill_events=[banner])
            updates = report.push_row(row)
            if b['turn_hint'] is None:
                unknown += 1
                self.assertEqual(updates, [])
            else:
                event, = updates
                self.assertEqual((event['side'], event['confidence']), (side, 'candidate'))
                self.assertNotIn('skill_id', event)
            self.assertEqual(report.push_row(row), [])
        self.assertEqual((len(reports), unknown, sum(len(r.events) for r in reports.values())), (84, 10, 271))
