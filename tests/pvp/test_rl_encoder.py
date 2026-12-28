"""Internal training accelerators must preserve every single-player observation."""
import importlib.util
import os
import random
import unittest
from unittest.mock import patch

from pvp.rl.env import Arena
from pvp.rl.reports import encode_report


@unittest.skipUnless(importlib.util.find_spec('numpy'), '需要 NumPy')
class TrainingEncoder(unittest.TestCase):
    def modes(self):
        from pvp.rl.accelerator import select
        return ('python', 'cpp') if select('auto') is not None else ('python',)

    def compare(self, env, views=None):
        before = env.battle.snapshot(), env.battle.rng.getstate()
        if views is None:
            views = env.views()
        for side in (0, 1):
            expected = encode_report(env.report(side))
            self.assertEqual(views[side].dtype, expected.dtype)
            self.assertEqual(views[side].shape, expected.shape)
            self.assertTrue(views[side].flags.writeable)
            self.assertIsNone(views[side].base)
            self.assertEqual(views[side].tobytes(), expected.tobytes(), (env.backend, side, env.battle.turn))
            self.assertEqual(env.observe(side).tobytes(), expected.tobytes())
        self.assertEqual(before, (env.battle.snapshot(), env.battle.rng.getstate()))

    def test_all_views_through_switches_items_wait_and_terminal(self):
        for mode in self.modes():
            for split, inventory, size in (('train', 'practice', 6), ('validation', 'mixed', 3),
                                           ('test', 'none', 1)):
                env = Arena(370, backend=mode, split=split, inventory=inventory)
                v = env.reset(size=size, swap=True)
                rng = random.Random(1222)
                for _ in range(128):
                    self.compare(env, v)
                    if env.battle.done:
                        break
                    choices = [rng.choice([i for i, c in enumerate(env.commands(s)) if c is not None])
                               for s in (0, 1)]
                    v = env.step(*choices)
                self.assertTrue(env.battle.done)

    def test_mutable_unit_inputs_and_previous_arrays_cannot_stale_the_cache(self):
        for mode in self.modes():
            env = Arena(1, backend=mode, inventory='practice')
            rows = env.reset([4950, 3711, 4946], [3056, 4500, 3586])
            rows[0][:] = -1
            self.compare(env)
            u = env.battle.teams[0][1]
            u.hp -= 123
            u.shield, u.cover = 11, 19
            u.status['沉默'] = 3
            u.status['冰封'] = 2
            u.stages.update(atk=3, spa=-2, acc=1)
            u.resist['固定'] = 71
            u.base['atk'] += 50
            u.pp[next(iter(u.pp))] = 0
            self.compare(env)
            env.battle.public.seen[1][3056].hits = [(1000, 700, 300), (700, 510, 190)]
            self.compare(env)
            self.compare(env, env.step(5, 6))
            self.compare(env, env.reset(size=1))

    def test_lead_target_move_order_and_stage_extremes(self):
        for mode in self.modes():
            env = Arena(20, backend=mode)
            env.reset([4950], [3311])
            u, v = env.battle.front(0), env.battle.front(1)
            public = env.battle.public
            first, second, *rest = u.skills
            u.skills = {mid: u.skills[mid] for mid in (second, first, *rest)}
            public.seen[0][u.uid].moves = dict.fromkeys([first, second])
            public.last[0, u.uid] = second
            public.last[1, v.uid] = next(iter(v.skills))
            public.casts = [(s, env.battle.front(s).skills[mid].priority)
                            for (s, _), mid in public.last.items()]
            original = v.element
            for n in range(-6, 7):
                u.stages.update(atk=n, spa=-n, spe=-n)
                v.stages.update({'def': -n, 'spd': n, 'acc': n})
                u.body, u.reserve = u.reserve, u.body
                u.pp[second] = 0
                u.reserve.hp = 11
                v.element = '神灵' if n % 2 else original
                env.battle.refresh()
                self.compare(env)

    def test_no_hidden_state_in_opponent_view(self):
        for mode in self.modes():
            env = Arena(1, backend=mode)
            env.reset([4950, 3711], [3056, 4500])
            before = env.observe(0).tobytes()
            foe = env.battle.front(1)
            foe.base['atk'] += 300
            foe.pp.clear()
            foe.skills.clear()
            foe.resist['中毒'] = 100
            foe.hp = 1
            env.battle.teams[1][1].hp = 0
            env.battle.party[1]['item:300750'] = 0
            self.assertEqual(before, env.observe(0).tobytes())
            self.assertEqual(before, encode_report(env.report(0)).tobytes())
            report = env.report(0)
            report['enemy']['skills'] = []
            with self.assertRaises(ValueError):
                encode_report(report)

    def test_explicit_and_missing_backend(self):
        from pvp.rl import accelerator
        with patch.dict(os.environ, SEER_ENCODER='reference'):
            env = Arena(1)
            self.assertEqual(env.backend, 'reference')
            self.compare(env, env.reset())
            self.assertEqual(Arena(1, backend='python').backend, 'python')
        with self.assertRaises(ValueError):
            Arena(backend='gpu')
        with patch.object(accelerator, '_load', side_effect=ImportError('missing')):
            self.assertEqual(Arena(backend='auto').backend, 'python')
            with self.assertRaisesRegex(RuntimeError, 'build_native'):
                Arena(backend='cpp')

    def test_shared_transport_matches_pipe_with_reused_and_oversized_batches(self):
        import numpy as np
        from pvp.rl import vector
        from pvp.rl.actions import ACTION_COUNT

        # Capacity of one match per worker forces fallback for the uneven first batch.
        with patch.object(vector, 'SHARED_GAMES', 1), \
             vector.Vector(2, transport='shared') as fast, \
             vector.Vector(2, transport='pipe') as pipe:
            for n in (3, 2, 1):
                plan = [(12+i, i % 2) for i in range(n)]
                kwargs = dict(opponent='network', split='train', inventory='practice')
                x = fast.start(plan, **kwargs)
                y = pipe.start(plan, **kwargs)
                self.assertEqual(fast.transport, 'mixed' if n == 3 else 'shared')
                self.assertEqual(x.tobytes(), y.tobytes())
                original = x.copy()
                for _ in range(4):
                    choices = y[..., -ACTION_COUNT:].argmax(-1)
                    a, b = fast.step(choices), pipe.step(choices)
                    for lhs, rhs in zip(a, b, strict=True):
                        np.testing.assert_array_equal(lhs, rhs)
                    np.testing.assert_array_equal(fast.last_consumed, pipe.last_consumed)
                    y = b[0]
                    self.assertFalse(np.shares_memory(x, a[0]))
                    self.assertEqual(x.tobytes(), original.tobytes())
                    if b[2].all():
                        break
        self.assertFalse(fast.buffers)

    def test_auto_transport_falls_back_only_for_allocation_failures(self):
        from pvp.rl import vector
        with self.assertRaises(ValueError):
            vector.Vector(2, transport='invalid')
        with patch.object(vector, '_allocate', side_effect=OSError('unsupported')):
            with vector.Vector(2, transport='auto') as workers:
                obs = workers.start([(10, 0)], opponent='random', split='train')
                self.assertEqual(obs.shape[:2], (1, 2))
                self.assertEqual(workers.transport, 'pipe')
            with self.assertRaises(OSError), vector.Vector(2, transport='shared'):
                pass

    def test_native_rejects_invalid_layout_and_short_payloads(self):
        from pvp.rl.accelerator import select
        extension = select('auto')
        if extension is None:
            self.skipTest('未构建可选 C++ 模块')
        from pvp.rl.arena_encoder import _view
        from pvp.rl.observation import RESIST

        env = Arena(1)
        env.reset(size=1)
        units, context, mask = _view(env.battle, 0, env.commands(0))
        a, b = units
        bad = [(), 1, ((),), (((), (), ()),), (((1,), (), ()),), (None,),
               ((units, context[:-1], mask),), ((units, context, mask[:-1]),)]
        for records in ((a, a), (a, b, a), (a, (*b[:-1], a[-1])),
                        ((-1, *a[1:]), b), ((12, *a[1:]), b),
                        ((a[0], a[1][:-1], *a[2:]), b), ((*a[:-1], None), b),
                        ((*a[:-2], (), a[-1]), b), ((*a[:-1], ((),) * 6), b)):
            bad.append(((records, context, mask),))
        for x in bad:
            with self.assertRaises((ValueError, TypeError)):
                extension.pack(x, RESIST)
        self.compare(env)

    @unittest.skipUnless(importlib.util.find_spec('torch'), '需要 PyTorch')
    def test_rollout_comparison_checks_both_seats_without_optimization(self):
        from pvp.rl.compare_rollout import compare
        with patch('torch.optim.AdamW', side_effect=AssertionError('optimizer')):
            result = compare(pairs=1, batch=1, workers=1, repeats=1)
        self.assertEqual(result['games'], 2)
        self.assertTrue(result['matches_reference'])
        self.assertEqual(result['optimizer_steps'], 0)
        self.assertGreater(sum(result['voluntary_by_seat']), 0)
        self.assertEqual([r['encoder'] for r in result['results']], ['reference', *self.modes()])
        with patch('pvp.rl.accelerator._load', return_value=None):
            with self.assertRaisesRegex(RuntimeError, 'build_native'):
                compare(pairs=1, workers=1, repeats=1, require_cpp=True)
