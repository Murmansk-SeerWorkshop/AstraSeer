"""Source-only policy, deployment boundary and reproducibility tests."""
import importlib.util
from random import Random
import tempfile
import unittest
from pathlib import Path

from pvp.rl.actions import ACTION_COUNT
from pvp.rl.env import Arena


NUMPY = importlib.util.find_spec('numpy')
TORCH = NUMPY and importlib.util.find_spec('torch')


@unittest.skipUnless(TORCH, '可选的 PyTorch 训练环境')
class Network(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import torch
        from pvp.rl.model import Policy
        torch.set_num_threads(1)
        torch.manual_seed(14)
        cls.net = Policy()
        cls.torch = torch

    def test_masked_recurrent_batches_reproduce_step_predictions(self):
        import numpy as np
        torch, net = self.torch, self.net
        e = Arena(seed=7)
        a = e.reset([4950, 3711], [3056, 3788])
        b = e.step(5, 5)
        x = torch.from_numpy(np.array([a, b]))
        logits, values, h = net(x)
        self.assertEqual(tuple(logits.shape), (2, 2, ACTION_COUNT))
        self.assertEqual(tuple(values.shape), (2, 2))
        self.assertEqual(tuple(h.shape), (1, 2, 256))
        self.assertTrue((logits.softmax(-1)[~x[..., -ACTION_COUNT:].bool()] == 0).all())
        _, _, before = net(x[:1])
        one, val, last = net(x[1:], before)
        for actual, expected in ((one[0], logits[1]), (val[0], values[1]), (last, h)):
            torch.testing.assert_close(actual, expected)
        self.assertTrue(torch.isfinite(logits).all())
        self.assertGreater(len(net.species.weight), 1024)
        self.assertGreater(len(net.skills.weight), 4096)
        self.assertLess(sum(p.numel() for p in net.parameters()), 800000)

    def test_value_and_policy_cannot_depend_on_other_player_or_future_rows(self):
        import numpy as np
        torch = self.torch
        x = torch.from_numpy(np.asarray(Arena(17).reset())).unsqueeze(0)
        noisy = torch.cat([x, x.flip(1)])
        noisy[0, 1] = self.torch.from_numpy(Arena(18).reset()[1])
        a, v, _ = self.net(x)
        b, w, _ = self.net(noisy)
        torch.testing.assert_close(a[0, 0], b[0, 0])
        torch.testing.assert_close(v[0, 0], w[0, 0])
        x[:, :, -ACTION_COUNT:] = 0
        with self.assertRaises(ValueError):
            self.net(x)

    def test_action_mapping_tracks_the_current_slot_and_padding(self):
        from pvp.rl.model import bench_indices
        active = self.torch.tensor([0, 2, 5])
        self.assertEqual(bench_indices(active).tolist(),
                         [[1, 2, 3, 4, 5], [0, 1, 3, 4, 5], [0, 1, 2, 3, 4]])

    def test_export_rejects_other_pool_and_input_revision(self):
        from pvp.rl.model import load_policy, export
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / 'policy.pt'
            export(p, self.net, updates=0)
            loaded = load_policy(p)
            for a, b in zip(loaded.parameters(), self.net.parameters()):
                self.torch.testing.assert_close(a, b)
            with self.assertRaises(FileExistsError):
                export(p, self.net, updates=1)
            data = self.torch.load(p, map_location='cpu', weights_only=True)
            data['split'] = 'test'
            self.torch.save(data, p)
            with self.assertRaises(ValueError):
                load_policy(p)
            data['split'] = 'train'

            data['fingerprint'] = 'obsolete'
            self.torch.save(data, p)
            with self.assertRaises(ValueError):
                load_policy(p)


    def test_incremental_prediction_is_causal_and_separate_from_value(self):
        import numpy as np
        from pvp.rl.inference import Predictor
        torch = self.torch
        env = Arena(seed=17)
        a = env.reset()
        b = env.step(*(int(x[-ACTION_COUNT:].argmax()) for x in a))
        x = torch.from_numpy(np.asarray([a, b]))
        with torch.inference_mode():
            logits, values, wdl, _ = self.net.predict_all(x)
        predictor = Predictor(self.net)
        previous = predictor.predict(a[0])
        other = predictor.predict(a[1])
        now = predictor.predict(b[0], previous.state)
        for frame, t, i in ((previous, 0, 0), (other, 0, 1), (now, 1, 0)):
            torch.testing.assert_close(torch.tensor(frame.probabilities), logits[t, i].softmax(-1))
            torch.testing.assert_close(torch.tensor(frame.outcome_logits), wdl[t, i])
            torch.testing.assert_close(torch.tensor(frame.value), values[t, i])
            self.assertAlmostEqual(frame.win + frame.draw + frame.loss, 1., places=6)
            self.assertFalse(frame.calibrated)
        repeat = predictor.predict(a[0])
        self.assertEqual(previous, repeat)
        with self.assertRaises(ValueError):
            predictor.predict(a[0], state=torch.zeros(1, 2, 256))

    def test_missing_mask_only_suppresses_action_distribution(self):
        from pvp.rl.inference import Predictor
        env = Arena(seed=1)
        env.reset()
        report = env.report(0)
        predictor = Predictor(self.net)
        full = predictor.predict(report)
        del report['mask']
        sparse = predictor.predict(report)
        self.assertIsNone(sparse.probabilities)
        self.assertEqual(sparse.outcome_logits, full.outcome_logits)
        self.assertEqual(sparse.value, full.value)
        self.assertIsNone(predictor.predict(dict(turn=3, me=dict(uid=4950),
                                                 enemy=dict(uid=4422))).probabilities)

    def test_invalid_or_privileged_vectors_are_refused(self):
        from pvp.rl.inference import Predictor
        from pvp.rl.observation import unpack, ENTITY
        predictor = Predictor(self.net)
        battle = Arena(seed=1, inventory='none')
        row = battle.reset()[0]
        for replacement in (row[:-1], row * float('nan')):
            with self.assertRaises(ValueError):
                predictor.predict(replacement)
        unpack(row)[1][6, ENTITY.index('base_spe')] = .5
        with self.assertRaises(ValueError):
            predictor.predict(row)
        corrupt = battle.observe(0)
        corrupt[-1] = 1
        with self.assertRaises(ValueError):
            predictor.predict(corrupt)

    def test_calibration_binds_to_one_exact_policy_and_validation_only(self):
        from pvp.rl.artifacts import write_json
        from pvp.rl.calibration import calibration_record
        from pvp.rl.inference import Predictor
        from pvp.rl.model import export, Policy
        examples = [([[1., 0., 2.]], -1), ([[0., 1., 2.]], 1)]
        with tempfile.TemporaryDirectory() as tmp:
            checkpoint, other, params = [Path(tmp)/s for s in ('one.pt', 'two.pt', 'cal.json')]
            export(checkpoint, self.net, updates=0)
            export(other, Policy(), updates=0)
            for split in ('train', 'test'):
                with self.assertRaises(ValueError):
                    calibration_record(checkpoint, examples, split=split, seed=1,
                                       against='damage', inventory='none')
            data = calibration_record(checkpoint, examples, split='validation', seed=1,
                                      against='damage', inventory='none')
            write_json(params, data)
            loaded = Predictor.from_checkpoint(checkpoint, calibration=params)
            row = Arena(1).reset()[0]
            raw, calibrated = Predictor(self.net).predict(row), loaded.predict(row)
            self.assertTrue(calibrated.calibrated)
            self.assertEqual(raw.outcome_logits, calibrated.outcome_logits)
            self.assertEqual(raw.probabilities, calibrated.probabilities)
            with self.assertRaises(ValueError):
                Predictor.from_checkpoint(other, calibration=params)


@unittest.skipUnless(NUMPY, '可选的 NumPy 观测环境')
class Calibration(unittest.TestCase):
    def test_each_episode_counts_once_despite_different_lengths(self):
        from pvp.rl.calibration import summarize_episodes
        result = summarize_episodes([([[0, 0, 0]]*10, -1), ([[0, 0, 0]], 1)])
        self.assertEqual(result['games'], 2)
        self.assertEqual(result['observations'], 11)
        self.assertAlmostEqual(result['before']['win_bins'][0]['observed'], .5)
        self.assertAlmostEqual(result['before']['brier'], 2/3)

    def test_nll_improves_for_an_overconfident_model(self):
        from pvp.rl.calibration import summarize_episodes
        examples = [([[0, 1, 8]], 1), ([[0, 1, 8]], 0), ([[0, 1, 8]], -1)]
        out = summarize_episodes(examples, fit=True)
        self.assertGreater(out['temperature'], 1.)
        self.assertLess(out['after']['nll'], out['before']['nll'])
        with self.assertRaises(ValueError):
            summarize_episodes(examples[:1], fit=True)
