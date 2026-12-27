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


    def test_replaced_file_cannot_relabel_a_loaded_model_or_temperature(self):
        from unittest.mock import patch
        from pvp.rl.artifacts import file_hash, write_json
        from pvp.rl.calibration import calibration_record
        from pvp.rl.inference import Predictor
        from pvp.rl.model import export, load_policy
        examples = [([[1., 0., 2.]], -1), ([[0., 1., 2.]], 1)]
        with tempfile.TemporaryDirectory() as tmp:
            a, b, ca, cb = [Path(tmp)/f for f in ('a.pt', 'b.pt', 'a.json', 'b.json')]
            for model, params, idx in ((a, ca, 0), (b, cb, 1)):
                export(model, self.net, updates=idx)
                write_json(params, calibration_record(model, examples, split='validation', seed=1,
                                                      against='damage', inventory='none'))
            original, expected = a.read_bytes(), file_hash(a)

            def swap(path, *, device):
                net = load_policy(path, device=device)
                a.write_bytes(b.read_bytes())
                return net

            with patch('pvp.rl.model.load_policy', side_effect=swap):
                with self.assertRaisesRegex(ValueError, '校准'):
                    Predictor.from_checkpoint(a, calibration=cb)
                a.write_bytes(original)
                predictor = Predictor.from_checkpoint(a, calibration=ca)
            self.assertNotEqual(expected, file_hash(a))
            self.assertEqual(expected, predictor.checkpoint_sha256)
            self.assertEqual(file_hash(ca), predictor.calibration_sha256)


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


@unittest.skipUnless(NUMPY, '可选的 NumPy 观测环境')
class Opponents(unittest.TestCase):
    def test_damage_and_balanced_play_legal_actions_and_can_manage_items(self):
        import numpy as np
        from pvp.rl.baselines import damage, balanced, choose
        env = Arena(4, inventory='practice')
        row, _ = env.reset([4950, 4946, 3524], [3711, 4500])
        self.assertIn(damage(row), range(5))
        self.assertTrue(env.battle.front(0).skills[env.commands(0)[damage(row)]].attack)
        active = env.battle.front(0)
        active.status['石化'] = 5
        self.assertEqual(balanced(env.observe(0)), 11)
        active.status.clear()
        active.stages['atk'] = -4
        self.assertEqual(balanced(env.observe(0)), 12)
        active.stages['atk'] = 0
        active.hp = 5
        self.assertEqual(balanced(env.observe(0)), 13)
        active.hp = 0
        active.reserve = None
        env.battle.resolve_ko()
        for view in env.views():
            for opponent in ('damage', 'random', 'balanced'):
                i = choose(opponent, view, Random(1))
                self.assertIn(i, np.flatnonzero(view[-ACTION_COUNT:]))
        self.assertEqual(damage(env.observe(1)), 0)

    def test_vector_validation_disallows_state_oracle_and_non_integer_actions(self):
        import numpy as np
        from pvp.rl.vector import Vector
        with Vector(1) as vector:
            for label, split in (('advice', 'train'), ('random', 'all'), ('damage', 'holdout')):
                with self.assertRaises(ValueError):
                    vector.start([(1, 0)], opponent=label, split=split)
            x = vector.start([(1, 0)], opponent='network', split='validation', inventory='none')
            legal = x[..., -ACTION_COUNT:].argmax(-1)
            for bad in ([[True, 0]], legal + .25, legal - ACTION_COUNT, np.full((1, 2), 13),
                        legal.astype(bool), legal.reshape(-1)):
                with self.assertRaises(ValueError):
                    vector.step(bad)
            after = vector.step(legal)
            self.assertEqual(len(after[0]), 1)


@unittest.skipUnless(NUMPY, '可选的 NumPy 观测环境')
class Workers(unittest.TestCase):
    def test_local_matches_spawned_workers_including_stopped_columns(self):
        import numpy as np
        from pvp.rl.vector import Vector
        plan = [(90100, 0), (90100, 1), (90101, 0)]
        with Vector(1) as local, Vector(2) as workers:
            x = local.start(plan, opponent='damage', split='validation')
            y = workers.start(plan, opponent='damage', split='validation')
            self.assertTrue(np.array_equal(x, y))
            self.assertTrue(np.array_equal(x[0], x[1, ::-1]))
            ended = np.zeros(len(plan), dtype=bool)
            for _ in range(128):
                actions = x[..., -ACTION_COUNT:].argmax(-1)
                results = local.step(actions)
                for left, right in zip(results, workers.step(actions), strict=True):
                    self.assertTrue(np.array_equal(left, right))
                x, reward, done, score = results
                self.assertTrue((reward[ended] == 0).all())
                self.assertTrue(done[ended].all())
                ended = done
                if ended.all():
                    break
            self.assertTrue(ended.all())
            self.assertTrue(set(score).issubset({-1, 0, 1}))
            with self.assertRaises(RuntimeError):
                local.step(actions)
            # A smaller following batch must never pick up a previous worker's history.
            for obj in (local, workers):
                obs = obj.start([(1, 0)], opponent='random', split='train')
                self.assertEqual(obs.shape[:2], (1, 2))
        self.assertFalse(workers.processes)
        self.assertFalse(workers.pipes)


@unittest.skipUnless(TORCH, '可选的 PyTorch 训练环境')
class Rollout(unittest.TestCase):
    def test_swapped_same_policy_matches_independent_seats(self):
        import numpy as np
        import torch
        from pvp.rl.vector import Vector
        from pvp.rl.model import Policy
        from pvp.rl.rollout import play
        torch.set_num_threads(1)
        torch.manual_seed(147)
        net = Policy()
        plan = [(77, 0), (77, 1)]
        options = dict(split='validation', inventory='practice', collect_predictions=True)
        with Vector(1) as group:
            scores, records = play(group, net, plan, net, **options)
            self.assertEqual(scores[0], -scores[1])
            for seat in (0, 1):
                alone, single = play(group, net, [plan[seat]], net, **options)
                self.assertEqual(alone[0], scores[seat])
                for view in ('bars', 'full'):
                    batch, solo = records[view][seat], single[view][0]
                    self.assertEqual(batch[1], solo[1])
                    np.testing.assert_allclose(batch[0], solo[0], atol=1e-5, rtol=1e-5)

    def test_recurrent_rollout_reconstructs_frozen_probabilities_and_outcomes(self):
        import torch
        from pvp.rl.vector import Vector
        from pvp.rl.model import Policy
        from pvp.rl.rollout import play
        torch.set_num_threads(1)
        torch.manual_seed(14)
        net = Policy()
        with Vector(1) as group:
            stats, data = play(group, net, [(530, 0), (531, 1)], net, split='train', sample=True)
            with self.assertRaises(ValueError):
                play(group, net, [(530, 0)], net, split='validation', sample=True)
        self.assertEqual(len(stats), 2)
        self.assertTrue(all(abs(int(x)) <= 1 for x in stats))
        self.assertEqual(data['outcome'].tolist(), stats.tolist())
        keep = torch.from_numpy(data['valid'])
        self.assertTrue((keep.sum(0) > 1).all())
        self.assertFalse((keep[1:] & ~keep[:-1]).any())
        with torch.no_grad():
            logits, values, _ = net(torch.from_numpy(data['rows']))
            act = torch.from_numpy(data['action'])
            logp = logits.log_softmax(-1).gather(2, act[..., None])[..., 0]
            torch.testing.assert_close(logp[keep], torch.from_numpy(data['logp'])[keep],
                                       atol=1e-5, rtol=1e-5)
            torch.testing.assert_close(values[keep], torch.from_numpy(data['value'])[keep],
                                       atol=1e-5, rtol=1e-5)


@unittest.skipUnless(TORCH, '可选的 PyTorch 训练环境')
class Optimization(unittest.TestCase):
    def test_returns_stop_at_each_real_terminal(self):
        import torch
        from pvp.rl.optimize import advantages
        rewards = torch.tensor([[0., 1.], [1., 0.], [0., 0.]])
        valid = torch.tensor([[True, True], [True, False], [False, False]])
        values = torch.tensor([[.2, .3], [.1, 99.], [33., 55.]])
        adv, ret = advantages(rewards, values, valid, gamma=.9, lam=1.)
        torch.testing.assert_close(ret, torch.tensor([[.9, 1.], [1., 0.], [0., 0.]]))
        torch.testing.assert_close(adv, torch.tensor([[.7, .7], [.9, 0.], [0., 0.]]))
        valid[-1, 1] = True
        with self.assertRaises(ValueError):
            advantages(rewards, values, valid)

    def test_history_bias_capacity_and_frozen_snapshots(self):
        import torch
        from pvp.rl.optimize import History
        pool = History(capacity=2)
        net = torch.nn.Linear(2, 1)
        pool.add(net, 0)
        before = net.weight.detach().clone()
        with torch.no_grad():
            net.weight.add_(1)
        pool.add(net, 1)
        torch.testing.assert_close(pool.entries[0]['weights']['weight'], before)
        pool.record(0, [1, 1, 0, 1])
        pool.record(1, [-1, -1, 0, -1])
        rng = Random(1)
        self.assertGreater(sum(pool.choose(rng) == 1 for _ in range(100)), 70)
        pool.add(net, 2)
        self.assertEqual([s['update'] for s in pool.entries], [1, 2])
        with self.assertRaises(ValueError):
            pool.record(0, [2])

    def test_sparse_outcome_input_matches_public_bars_only(self):
        import torch
        from pvp.rl.optimize import bar_only
        from pvp.rl.reports import encode_report
        env = Arena(14, inventory='practice')
        x = env.reset([4950, 4946], [4500, 3056])[0]
        report = env.report(0)
        me = report['me']
        enemy = report['enemy']
        minimal = dict(turn=1, me={k: me[k] for k in ('uid', 'hp', 'max')},
                       enemy={k: enemy[k] for k in ('uid', 'pct')})
        y = bar_only(torch.from_numpy(x)[None, None])
        torch.testing.assert_close(y[0, 0], torch.from_numpy(encode_report(minimal)))

    def test_sparse_reports_drop_positions_and_unreported_form_changes(self):
        import torch
        from pvp.rl.model import bar_only
        from pvp.rl.reports import encode_report
        minimal = dict(turn=7, me=dict(uid=4950, hp=447, max=946),
                       enemy=dict(uid=3311, pct=62.5))
        target = torch.from_numpy(encode_report(minimal))
        for own_slot, their_slot, change in ((0, 0, True), (1, 1, False), (1, 0, True)):
            report = dict(minimal, me=dict(minimal['me'], position=own_slot),
                          enemy=dict(minimal['enemy'], position=their_slot),
                          bench=[dict(uid=4946)], enemy_bench=[dict(uid=4500)])
            if change:
                report['enemy']['element'] = '神灵'
            with self.subTest(own=own_slot, their=their_slot, change=change):
                x = torch.from_numpy(encode_report(report))
                rows = torch.stack((x, target, x * 0)).view(1, 3, -1)
                out = bar_only(rows)
                torch.testing.assert_close(out[0, 0], target)
                torch.testing.assert_close(out[0, 1], target)
                self.assertFalse(out[0, 2].any())

    def test_dry_loss_excludes_forced_moves_and_masks_out_padding(self):
        from unittest.mock import patch
        import numpy as np
        import torch
        from pvp.rl.optimize import ppo
        from pvp.rl.model import Policy
        torch.set_num_threads(1)
        model = Policy()
        x = np.stack([Arena(7).reset(), Arena(8).reset()])
        x[0, 1, -ACTION_COUNT:] = [1] + [0]*(ACTION_COUNT-1)
        with torch.no_grad():
            logits, values, _ = model(torch.from_numpy(x))
            act = logits.argmax(-1)
            logp = logits.log_softmax(-1).gather(2, act[..., None]).squeeze(-1)
        samples = dict(rows=x, action=act.numpy(), logp=logp.numpy(), value=values.numpy(),
                       split='train', outcome=np.array([1, -1], dtype=np.int8),
                       valid=np.array([[1, 1], [1, 0]], dtype=bool),
                       reward=np.array([[.1, -1.], [1., 0.]], dtype=np.float32))
        with patch('pvp.rl.optimize._update', return_value=torch.tensor(0.)) as step:
            out = ppo(model, None, samples, epochs=1, batch=2, device='cpu')
            self.assertEqual(step.call_count, 1)
            self.assertEqual(out['actor_steps'], 2)
            self.assertEqual(out['forced_steps'], 1)
            self.assertLess(abs(out['kl']), 1e-5)
            self.assertTrue(np.isfinite(out['loss']))
            for split in ('validation', 'test'):
                with self.assertRaises(ValueError):
                    ppo(model, None, {**samples, 'split': split}, epochs=1, batch=2, device='cpu')
            samples['action'][0, 1] = 13
            with self.assertRaises(ValueError):
                ppo(model, None, samples, epochs=1, batch=2, device='cpu')
            self.assertEqual(step.call_count, 1)
