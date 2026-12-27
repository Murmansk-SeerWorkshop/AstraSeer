"""Contract tests for the local bar prior. Synthetic files stay in a temporary cache."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pvp.rl import prior, prior_io, prior_train
from pvp.rl.artifacts import canonical, digest
from pvp.rl.prior_features import FEATURES, Prefix, advance, read


def report(turn=1, own=4950, hp=800, enemy=4946, pct=63.4):
    return dict(turn=turn, me=dict(uid=own, hp=hp, max=1000),
                enemy=dict(uid=enemy, pct=pct))


def fixture():
    """Artificial scores and one slope for schema checks only. Never used in evaluation."""
    samples = {k: dict(seed=10000*i, pairs=128, games=256, reports=1024, left=[120, 16, 120])
               for i, k in enumerate(prior_io.PHASES)}
    metrics = {k: dict(brier=.34, nll=.55, win_ece=.04) for k in ('model', 'raw', 'opening')}
    metrics.update(constant=prior_io._constant(samples), upper95=dict(brier=-.01, nll=-.02))
    weights = [[0., 0., 0.] for _ in FEATURES]
    weights[FEATURES.index('health')] = [-1., 0., 1.]
    return dict(samples=samples, metrics=metrics, weights=weights, temperature=.5)


class Bars(unittest.TestCase):
    def test_only_the_six_public_leaves_matter(self):
        r = report()
        wide = dict(r, replacement=True, wait=True, mask=[False]*14, bench=[{'uid': 4903}],
                    inventory={'300701': 2}, own_loss=1., enemy_bench=[{'uid': 4903}])
        wide['me'] = dict(r['me'], last_used=123, shield=99, status=['沉默'])
        wide['enemy'] = dict(r['enemy'], hits=[[900, 600, 300]], revealed=[123])
        self.assertEqual(advance(read(r)), advance(read(wide)))
        for row in (dict(r, score=0), dict(r, winner=1), dict(r, action=0), dict(r, seed=2),
                    dict(r, enemy=dict(r['enemy'], hp=634)), dict(r, enemy=dict(r['enemy'], max=1000)),
                    dict(r, enemy=dict(r['enemy'], panel={})), dict(r, enemy=dict(r['enemy'], pp=1))):
            with self.subTest(row=row), self.assertRaises(ValueError):
                read(row)

    def test_bad_or_missing_values(self):
        r = report()
        for row in (None, {}, report(False), report(0), report(51), report(own=0), report(enemy=42),
                    report(hp=900.5), report(hp=-1), report(hp=1001), report(pct=None),
                    report(pct=True), report(pct=101), report(pct=-.01), report(pct=float('nan')),
                    report(pct=float('inf')), dict(r, me=dict(uid=4950, hp=0, max=0)),
                    dict(r, me=dict(uid=4950, max=1000)), dict(r, enemy=dict(uid=4946))):
            with self.subTest(row=row), self.assertRaises(ValueError):
                read(row)
        zero = read(dict(r, me=dict(uid=4643, hp=0, max=0)))
        self.assertEqual((zero.hp, zero.pct), (0, 634))

    def test_corrections_replace_current_turn_and_invalid_prefixes_fail(self):
        a, b, c = (read(report(i)) for i in range(1, 4))
        initial, p = advance(a)
        self.assertEqual(advance(a, p), (initial, p))
        _, suffix = advance(c, advance(b, p)[1])
        fixed = replace(b, hp=100)
        self.assertEqual(advance(fixed, suffix.before(2)), advance(fixed, p))
        self.assertEqual(suffix.frames, (a, b, c))
        with self.assertRaises(FrozenInstanceError):
            p.frames = ()
        for seq in ((c, a), (a, a), [a], (a, None), (a,)*51):
            with self.subTest(seq=seq), self.assertRaises(ValueError):
                Prefix(seq)
        with self.assertRaises(ValueError):
            Prefix(tuple(read(report(i, own=uid)) for i, uid in
                         enumerate((3311, 3432, 3586, 4500, 4676, 4766, 4797), 1)))
        for bad in (dict(hp=1001), dict(turn=True), dict(pct=float('nan')), dict(enemy=-1)):
            with self.assertRaises(ValueError):
                replace(a, **bad)
        with self.assertRaises(ValueError):
            advance(b, suffix)
        with self.assertRaises(ValueError):
            advance(c, (a, b))
        with self.assertRaises(ValueError):
            suffix.before(0)

    def test_only_consecutive_same_id_changes_affect_pressure(self):
        _, p = advance(read(report(1, hp=800, pct=95)))
        changed, _ = advance(read(report(2, hp=200, pct=80)), p)
        switched, _ = advance(read(report(2, own=3311, hp=200, pct=80)), p)
        gap, _ = advance(read(report(3, hp=200, pct=80)), p)
        recent = FEATURES.index('recent_change')
        self.assertAlmostEqual(changed[recent], -.45)
        self.assertAlmostEqual(switched[recent], .15)
        self.assertEqual(gap[recent], 0.)
        self.assertAlmostEqual(switched[FEATURES.index('seen')], -1/3)


class Cached(unittest.TestCase):
    def setUp(self):
        Path('.cache').mkdir(exist_ok=True)
        folder = TemporaryDirectory(dir='.cache')
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'fixture.json'


class Files(Cached):
    def setUp(self):
        super().setUp()
        self.spec = prior_io.specification()
        prior_io.publish(self.path, fixture(), self.spec)

    def test_predictor_and_coverage(self):
        predictor = prior.Prior.load(self.path)
        self.assertEqual((predictor.purpose, predictor.view, predictor.trained), ('baseline', 'bars', True))
        r = report()
        old = deepcopy(r)
        first = predictor.predict(r)
        self.assertEqual(r, old)
        self.assertTrue(first.calibrated)
        self.assertIsNone(first.probabilities)
        self.assertAlmostEqual(first.win + first.draw + first.loss, 1.)
        self.assertTrue(0 < first.loss < first.draw < first.win < 1)
        self.assertEqual(first, predictor.predict(r, first.state))
        next_reading = predictor.predict(report(2, hp=500), first.state)
        self.assertLess(next_reading.win, next_reading.loss)
        self.assertEqual(len(first.state.frames), 1)
        self.assertTrue(next_reading.calibrated)
        self.assertFalse(predictor.predict(report(2)).calibrated)
        train_only = predictor.predict(report(own=3056))
        self.assertFalse(train_only.calibrated)
        self.assertFalse(predictor.predict(report(2), train_only.state).calibrated)
        self.assertLess(train_only.win, first.win)
        with self.assertRaises(ValueError):
            predictor.predict(report(own=3414))
        with self.assertRaises(ValueError):
            predictor.predict(report(2), Prefix((read(report(enemy=3414)),)))

    def test_split_and_configuration_checks(self):
        with patch.object(prior_io, 'Sampler', wraps=prior_io.Sampler) as sampler:
            prior.Prior.load(self.path)
            self.assertEqual([c.kwargs for c in sampler.call_args_list],
                             [dict(standard_only=True, templates=False, split=k)
                              for k in ('train', 'validation')])
        with patch.object(prior_io, 'CURRENT_RULES', -1), self.assertRaises(ValueError):
            prior.Prior.load(self.path)
        with self.assertRaises(FileExistsError):
            prior_io.publish(self.path, fixture(), self.spec)
        with self.assertRaises(ValueError):
            prior_io.publish(self.path, fixture(), dict(self.spec, resolver='stale'), overwrite=True)

    def test_recomputed_checksum_cannot_bypass_schema(self):
        data = prior_io.load(self.path)
        for path, value in (
                (('spec', 'source'), 'live'), (('spec', 'season'), ''), (('spec', 'rules'), True),
                (('spec', 'pool'), 'other'), (('spec', 'builds'), ''), (('format',), 1),
                (('trained',), True), (('temperature',), True), (('temperature',), 11),
                (('weights',), []), (('weights', 2), [-1., 1.]), (('weights', 2), [-99., 0., 99.]),
                (('weights', 2), [True, 0., -1.]), (('weights', 2), [0., 0., 0.]),
                (('weights', FEATURES.index('active_3414')), [-.1, 0., .1]),
                (('samples', 'calibration', 'seed'), 1), (('samples', 'validation', 'games'), 4),
                (('samples', 'train', 'reports'), 1), (('samples', 'train', 'left'), [12, 3, 4]),
                (('metrics', 'constant', 'nll'), 0.), (('metrics', 'upper95', 'brier'), -1.)):
            edited = deepcopy(data)
            node = edited
            for key in path[:-1]:
                node = node[key]
            node[path[-1]] = value
            self.path.write_text(canonical(dict(edited, checksum=digest(edited))), encoding='utf8')
            with self.subTest(path=path, value=value), self.assertRaises(ValueError):
                prior.Prior.load(self.path)

    def test_untrusted_file_limits(self):
        valid = self.path.read_bytes()
        for content in (b'\xff', b'[]', b'1e999', b'['*3000, valid[:100], b' '*65537,
                        b'{"temperature":NaN}', b'{"checksum":1,"checksum":2}',
                        valid.replace(b'"temperature":0.5', b'"temperature":0.3')):
            self.path.write_bytes(content)
            with self.assertRaises(ValueError):
                prior.Prior.load(self.path)

    def test_gate_cannot_be_bypassed_with_a_valid_file(self):
        for failure in ('coverage', 'margin', 'error'):
            payload = fixture()
            if failure == 'coverage':
                payload['samples']['calibration']['left'] = [128, 0, 128]
            elif failure == 'margin':
                payload['metrics']['upper95']['brier'] = 0.
            else:
                payload['metrics']['model']['win_ece'] = .081
            prior_io.publish(self.path, payload, self.spec, overwrite=True)
            model = prior.Prior.load(self.path)
            self.assertFalse(model.trained)
            self.assertTrue(model.reason)
            with self.assertRaises(ValueError):
                model.predict(report())


@unittest.skipUnless(importlib.util.find_spec('numpy'), '离线模拟和拟合需要 NumPy')
class Pipeline(Cached):
    def test_interval_keeps_both_seats_and_variable_length_within_a_seed(self):
        import numpy as np

        # A good pair and a bad pair. The four games vary in length.
        pairs = []
        for n in (1, 3):
            pair = []
            for steps in (n, n+1):
                seq = tuple(report(i) for i in range(1, steps+1))
                pair.append(((seq, seq), 1))
            pairs.append(pair)
        with patch.object(prior_train, 'pairs', return_value=pairs):
            batch = prior_train._batch('validation', 1, 2)
        prob = np.full((len(batch.y), 3), .1)
        for i, (game, label) in enumerate(zip(batch.games, batch.y)):
            prob[i, label if game < 2 else 2-label] = .8
        scores = prior_train._compare(batch, np.log(prob), 1., np.log([.4, .2, .4]))
        good, bad, base = .06, 1.46, .56
        self.assertAlmostEqual(scores['model']['brier'], (good+bad)/2)
        self.assertAlmostEqual(scores['constant']['brier'], base)
        self.assertAlmostEqual(scores['upper95']['brier'], (good+bad)/2-base + 1.96*(bad-good)/2)

    def test_game_weight_label_symmetry_and_no_leakage(self):
        import numpy as np

        short = ((report(),), (report(),))
        long = tuple(tuple(report(i) for i in range(1, 8)) for _ in range(2))
        with patch.object(prior_train, 'pairs', return_value=[((short, 1), (long, -1))]):
            batch = prior_train._batch('train', 10, 1)
        np.testing.assert_allclose(np.bincount(batch.games, weights=batch.w), [1., 1.])
        self.assertEqual(batch.openings, [0, 1, 2, 9])
        self.assertEqual(batch.y.tolist(), [2, 0] + [0]*7 + [2]*7)
        for j in batch.openings:
            np.testing.assert_array_equal(batch.x[0], batch.x[j])
        for broken in ([], [((short, 1),)], [((short, 0), (short, True))],
                       [((short, 1), ((short[0], long[1]), -1))]):
            with patch.object(prior_train, 'pairs', return_value=broken), self.assertRaises(ValueError):
                prior_train._batch('train', 10, 1)

    def test_cli_smoke_keeps_calibration_and_holdout_separate(self):
        summary = io.StringIO()
        with patch.object(prior_train, 'pairs', wraps=prior_train.pairs) as pairs, \
                redirect_stdout(summary), redirect_stderr(io.StringIO()):
            prior.main(['--seed', '2100000', '--train-pairs', '4', '--calibration-pairs', '4',
                        '--validation-pairs', '4', '--output', str(self.path)])
        self.assertEqual([c.args for c in pairs.call_args_list],
                         [('train', 2100000, 4), ('validation', 2110000, 4), ('validation', 2120000, 4)])
        self.assertFalse(json.loads(summary.getvalue())['trained'])
        with patch.object(prior_train, 'train') as train, redirect_stdout(io.StringIO()):
            prior.main(['--check', str(self.path)])
            train.assert_not_called()
        self.assertIn('不足', prior.Prior.load(self.path).reason)
        for bad in ((False, 1, 1, 1), (0, 4097, 1, 1), (2**63-1, 1, 1, 1), (0, 1, 0, 1)):
            with self.assertRaises(ValueError):
                prior_train.train(*bad)
