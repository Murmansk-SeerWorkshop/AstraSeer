"""A real report adapter with a deterministic predictor, no training artifacts."""
from copy import deepcopy
from types import SimpleNamespace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from liveboard.odds import Timeline, field_reports, load_predictor


def row(turn, hp=857):
    return dict(turn=turn, me=dict(uid=4950, hp=hp, max=957), enemy=dict(uid=4422, pct=100.))


def hud(turn, hp=857):
    return dict(turn=turn, source='live', me=dict(name='帝皇之戎', source='ocr', hp=hp, max=957),
                enemy=dict(name='天奔流·东辉', source='ocr', pct=100., estimate={'hp': 1100}),
                skills=[dict(slot=2, name='瀚·星火灼夜', source='ocr', pp=4, max_pp=5)])


class Probe:
    purpose = 'training'
    trained = True
    view = 'full'

    def __init__(self):
        self.calls = []
        self.probs = None

    def predict(self, report, state=None):
        self.calls.append((deepcopy(report), state))
        n = (state or 0) + report['me']['hp']
        win = min(.95, n / 10000)
        return SimpleNamespace(win=win, draw=.05, loss=.95-win, state=n, calibrated=False,
                               probabilities=self.probs)


class Decisions(TestCase):
    def setUp(self):
        self.net = Probe()
        self.history = Timeline(self.net)

    def test_no_model_and_non_deployable_weights_have_no_odds(self):
        for purpose in (None, 'quick', 'smoke', 'untrained'):
            self.net.purpose = purpose
            result, = Timeline(self.net if purpose else None).sync([row(1)], mode='report')
            self.assertIsNone(result['win'])
            self.assertEqual((result['source'], result['choices']), ('none', []))
            self.assertTrue(result['message'])
        self.net.purpose = 'training'
        self.net.trained = False
        self.assertIsNone(Timeline(self.net).sync([row(1)], mode='report')[0]['win'])
        self.assertFalse(self.net.calls)

    def test_repeats_corrections_rollbacks_and_new_games(self):
        items = [row(1, 957), row(1, 957), row(2, 907), row(3, 749)]
        first = self.history.sync(items, mode='report')
        self.assertEqual(len(first), 3)
        self.assertEqual(self.history.sync(items, mode='report'), first)
        self.assertEqual(len(self.net.calls), 3)
        items[2]['me']['hp'] = 901
        fixed = self.history.sync(items, mode='report')
        self.assertEqual([v for r, v in self.net.calls], [None, 957, 1864, 957, 1858])
        self.assertEqual(fixed[0], first[0])
        self.assertNotEqual(fixed[2], first[2])
        fixed[0]['win'] = 1
        self.assertEqual(self.history.sync(items[:2], mode='report'), first[:1])
        self.assertEqual(self.history.sync([]), [])
        self.history.sync([row(1, 100)], mode='report')
        self.assertIsNone(self.net.calls[-1][1])

    def test_a_gap_or_unconfirmed_turn_never_advances_a_stale_state(self):
        partial = row(2)
        del partial['enemy']['pct']
        results = self.history.sync([row(1), partial, row(3), row(5)], mode='report')
        self.assertIsNone(results[1]['win'])
        self.assertTrue(results[1]['message'])
        self.assertEqual([n for _, n in self.net.calls], [None, None, None])
        self.assertIn('缺', results[-1]['message'])
        with self.assertRaises(ValueError):
            self.history.sync([row(6), row(1)], mode='report')

    def test_distinct_replacement_and_wait_do_not_merge_into_the_action(self):
        rows = [row(1), dict(row(1, 0), replacement=True),
                dict(row(2), wait=True, replacement=True), row(2)]
        out = self.history.sync(rows, mode='report')
        self.assertEqual([x['phase'] for x in out], ['出招', '补位', '等待', '出招'])
        self.assertEqual(len(self.net.calls), 4)

    def test_no_private_fields_or_outcome_and_no_trial_id(self):
        for patcher in (lambda r: r['enemy'].update(hp=1000),
                        lambda r: r['enemy'].update(skills=[]), lambda r: r.update(winner=1),
                        lambda r: r.update(seed=888), lambda r: r['me'].update(uid=2724),
                        lambda r: r['enemy'].update(pct=float('nan'))):
            data = row(1)
            patcher(data)
            with self.subTest(data=data):
                with self.assertRaises(ValueError):
                    self.history.sync([data], mode='report')
        self.assertFalse(self.net.calls)

    def test_hud_uses_first_complete_pre_action_row_per_turn(self):
        observed = hud(1)
        observed['me'].update(condition='controlled', condition_source='manual')
        later = hud(1, 654)
        later['skill_events'] = [dict(owner='天奔流·东辉', side='enemy', name='静默', source='ocr')]
        out = self.history.sync([observed, later, hud(1, 300), hud(2, 300)])
        self.assertEqual([r['hp'] for r in out], [857, 300])
        self.assertEqual(len(self.net.calls), 2)
        reading = self.net.calls[0][0]
        self.assertEqual(reading['me']['condition'], 'controlled')
        self.assertEqual(reading['me']['skills'], [dict(slot=2, id=29466, pp=4, max_pp=5)])
        self.assertNotIn('revealed', reading['enemy'])
        self.assertNotIn('hp', reading['enemy'])
        self.assertNotIn('mask', reading)
        self.assertEqual(out[0]['choices'], [])

    def test_unknown_condition_is_not_normal_and_estimates_are_not_hp(self):
        r = hud(1)
        r['me']['condition'] = 'controlled'
        r['enemy']['condition'] = 'immune'
        self.history.sync([r])
        reading = self.history.reports[0]
        self.assertNotIn('condition', reading['me'])
        self.assertEqual(reading['enemy'], {'uid': 4422, 'pct': 100.})

    def test_no_hud_inference_on_unconfirmed_or_already_resolved_turn(self):
        pending = hud(1)
        pending['me']['source'] = 'matched'
        late = dict(hud(2), damage_events=[dict(kind='red', side='me', amount=204)])
        out = self.history.sync([pending, late, hud(2, 653), dict(hud(3), source='demo')])
        self.assertEqual([r['win'] for r in out], [None, None, None])
        self.assertFalse(self.net.calls)

    def test_text_is_a_pre_action_reading_not_an_action_or_damage_log(self):
        line = '第4回合 我方帝皇之戎 857/957 对方天奔流·东辉 100.0%'
        result, = self.history.sync([line], mode='text')
        self.assertEqual((result['turn'], result['hp'], result['pct']), (4, 857, 100.))
        self.assertEqual(result['me'], '帝皇之戎')
        for bad in ('第4回合 对方释放静默', line+'；对方释放静默', line.replace('857', '1857')):
            with self.assertRaises(ValueError):
                self.history.sync([bad], mode='text')

    def test_valid_actions_are_disjoint_from_win_estimate_and_hidden_on_uncertain_mask(self):
        data = row(1)
        data.update(skills=[dict(slot=2, id=29466, pp=4, max_pp=5)],
                    bench=[dict(uid=3432, hp=1, max=1000)], inventory={'300749': 1},
                    mask=[int(i in (1, 5, 11)) for i in range(14)])
        self.net.probs = [0.] * 14
        self.net.probs[1], self.net.probs[5], self.net.probs[11] = .6, .15, .25
        r, = self.history.sync([data], mode='report')
        self.assertEqual([c['slot'] for c in r['choices']], [1, 11, 5])
        for choice, text in zip(r['choices'], ['星火', '修的神奇药水', '柯尔霍德']):
            self.assertIn(text, choice['label'])
        self.assertNotEqual(r['win'], r['choices'][0]['probability'])
        del data['inventory']
        self.assertEqual(self.history.sync([data], mode='report')[0]['choices'], [])

    def test_bad_output_does_not_poison_display_or_future_prefix(self):
        self.history.sync([row(1)], mode='report')
        invalid = SimpleNamespace(win=.7, loss=.5, draw=.5, state=0, calibrated=True, probabilities=None)
        with patch.object(self.net, 'predict', return_value=invalid):
            with self.assertRaises(ValueError):
                self.history.sync([row(1), row(2)], mode='report')
        self.history.sync([row(1), row(2)], mode='report')
        self.assertEqual(self.net.calls[-1][1], 857)

    def test_baseline_is_identified_and_never_receives_more_than_bars(self):
        self.net.purpose, self.net.view = 'baseline', 'bars'
        data = dict(row(1), own_last_item=300749, bench=[dict(uid=3432)])
        out, = self.history.sync([data], mode='report')
        self.assertEqual(self.net.calls[0][0], row(1))
        self.assertEqual(out['source'], 'baseline')
        self.assertIn('模拟', out['message'])

    def test_field_is_pre_decision_and_never_fills_a_hidden_fifth_or_future(self):
        rows = field_reports()
        self.assertEqual([r['turn'] for r in rows], list(range(1, 9)))
        self.assertEqual([r['me']['hp'] for r in rows], [957, 907, 749, 857, 957, 699, 749, 762])
        self.assertNotIn('last_used', rows[0]['enemy'])
        self.assertNotIn('skills', rows[0]['me'])
        self.assertEqual(rows[4]['enemy']['last_used'], 36141)
        self.assertNotIn('mask', rows[0])
        with self.subTest('no model'):
            self.assertTrue(all(r['win'] is None for r in Timeline().sync(rows, mode='report')))
        self.assertEqual(len(self.history.sync(rows, mode='report')), 8)

    def test_loader_refuses_arbitrary_extensions_or_wrong_calibration(self):
        with self.assertRaises(ValueError):
            load_predictor('untrusted.pkl')
        with self.assertRaises(ValueError):
            load_predictor('prior.json', calibration='data.json')

    def test_cli_exports_only_validated_visible_reports(self):
        from tools.live_odds import main
        from io import StringIO
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'verified.jsonl'
            dest = StringIO()
            main(['--mode', 'field', '--reports', str(path)], stdout=dest)
            self.assertEqual([json.loads(s) for s in path.read_text('utf8').splitlines()], field_reports())
            self.assertEqual(len(dest.getvalue().splitlines()), 8)
            self.assertTrue(all(json.loads(s)['win'] is None for s in dest.getvalue().splitlines()))
            with self.assertRaises(FileExistsError):
                main(['--mode', 'field', '--reports', str(path)], stdout=StringIO())
