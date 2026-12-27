"""The prior sees only causal front bars from matched, complete standard games."""
import importlib.util
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pvp.catalog import DEFAULT
from pvp.rl import baselines, prior_games
from pvp.rl.env import Arena


class PriorInputs(unittest.TestCase):
    def test_invalid_inputs_cannot_open_an_arena(self):
        with patch.object(prior_games, 'Arena') as arena:
            for split in ('all', 'test', 'review', None):
                with self.subTest(split=split), self.assertRaises(ValueError):
                    list(prior_games.pairs(split, 10, 1))
            for seed, count in ((-1, 1), (2**63, 1), (2**63-1, 2), (1.5, 2), (True, 1),
                                (1, True), (1, 0), (1, -2), (1, 1.0)):
                with self.subTest(seed=seed, count=count), self.assertRaises(ValueError):
                    list(prior_games.pairs('train', seed, count))
            arena.assert_not_called()

    def test_scores_require_a_valid_winner_and_two_matching_integer_labels(self):
        b = SimpleNamespace(done=True, phase='终局', pending=(), turn=50, limit=50,
                            finish_reason='存活数', winner=None)
        arena = SimpleNamespace(battle=b, result=lambda: (0, 0))
        self.assertEqual(prior_games._score(arena), 0)
        for field, value in (('winner', True), ('winner', 2), ('turn', 49), ('limit', 49),
                             ('done', False), ('phase', '行动结束'), ('pending', (1,))):
            with self.subTest(field=field), patch.object(b, field, value), self.assertRaises(ValueError):
                prior_games._score(arena)
        b.winner = 0
        for score in (None, (1, 1), (True, -1), (2, -2), (0,), (0, 0)):
            arena.result = lambda value=score: value
            with self.subTest(score=score), self.assertRaises(ValueError):
                prior_games._score(arena)

    def test_vanished_front_keeps_zero_cap_without_private_fields(self):
        raw = dict(turn=9, me=dict(uid=4643, hp=0, max=0, skills=[]),
                   enemy=dict(uid=4903, pct=100., revealed=[1]), replacement=True, mask=[False])
        report = prior_games._bars(raw)
        raw['me']['hp'] = 999
        self.assertEqual(report, dict(turn=9, me=dict(uid=4643, hp=0, max=0),
                                     enemy=dict(uid=4903, pct=100.)))


@unittest.skipUnless(importlib.util.find_spec('numpy'), '单侧基线需要 NumPy')
class PriorGames(unittest.TestCase):
    def test_public_reports_match_both_decisions_and_terminal_label(self):
        pair, = prior_games.pairs('validation', 1041, 1)
        first, second = pair
        policies = (baselines.balanced, baselines.damage)
        for swap, (histories, score) in enumerate((first, second)):
            arena = Arena(1041, split='validation', inventory='mixed')
            views = arena.reset(size=6, swap=bool(swap))
            self.assertIsInstance(histories, tuple)
            self.assertEqual(len(histories), 2)
            left, right = histories
            self.assertTrue(left and len(left) == len(right))
            self.assertTrue(all(isinstance(history, tuple) for history in histories))
            self.assertLess(len({r['turn'] for r in left}), len(left))  # Includes replacement steps.
            for reports in zip(left, right, strict=True):
                self.assertIsNone(arena.result())
                for side, report in enumerate(reports):
                    raw = arena.report(side)
                    self.assertEqual(report, {
                        'turn': raw['turn'],
                        'me': {k: raw['me'][k] for k in ('uid', 'hp', 'max')},
                        'enemy': {k: raw['enemy'][k] for k in ('uid', 'pct')},
                    })
                views = arena.step(policies[swap](views[0]), policies[1-swap](views[1]))
            self.assertIs(type(score), int)
            self.assertIn(score, (-1, 0, 1))
            self.assertEqual(arena.result(), (score, -score))
            self.assertIn(arena.battle.finish_reason, ('阵亡', '存活数'))

    def test_six_per_team_inventory_host_seed_and_group_separation(self):
        seen = []

        class Observed(Arena):
            def reset(self, *args, **kwargs):
                views = super().reset(*args, **kwargs)
                seen.append(self)
                return views

        groups = {}
        with patch.object(prior_games, 'Arena', Observed):
            for split, seed in (('train', 41), ('validation', 1041)):
                seen.clear()
                pair, = prior_games.pairs(split, seed, 1)
                self.assertEqual(len(pair), 2)
                a, b = seen
                for env in (a, b):
                    self.assertEqual((env.split, env.inventory), (split, 'mixed'))
                    self.assertFalse(env.battle.experimental)
                    for team in env.battle.teams:
                        self.assertEqual(len(team), 6)
                        self.assertTrue(all(unit.uid in DEFAULT for unit in team))
                self.assertEqual(a.setup['host'], b.setup['host'])
                self.assertEqual(a.setup['seed'], b.setup['seed'])
                self.assertEqual(a.setup['left'], b.setup['right'])
                self.assertEqual(a.setup['right'], b.setup['left'])
                self.assertEqual(a.group_ids, b.group_ids[::-1])
                self.assertEqual(a.setup['inventory'], b.setup['inventory'][::-1])
                if split == 'validation':
                    self.assertNotEqual(*a.setup['inventory'])
                groups[split] = {gid for team in a.group_ids for gid in team}
        self.assertTrue(groups['train'].isdisjoint(groups['validation']))

    def test_four_balanced_assignments_and_independent_restart_by_seed(self):
        batch = tuple(prior_games.pairs('train', 40, 4))
        self.assertEqual(len(batch), 4)
        for seed, pair in enumerate(batch, 40):
            self.assertEqual(tuple(prior_games.pairs('train', seed, 1)), (pair,))
        combos = {(baselines.balanced, baselines.balanced), (baselines.damage, baselines.damage),
                  (baselines.balanced, baselines.damage), (baselines.damage, baselines.balanced)}
        self.assertEqual({prior_games._policies(i) for i in range(40, 44)}, combos)

    def test_rejects_a_misaligned_reverse_game(self):
        class WrongHost(Arena):
            def reset(self, *args, **kwargs):
                views = super().reset(*args, **kwargs)
                if kwargs.get('swap'):
                    self.setup['host'] ^= 1
                return views

        with patch.object(prior_games, 'Arena', WrongHost), self.assertRaises(ValueError):
            next(prior_games.pairs('train', 40, 1))

    def test_rejects_incomplete_game(self):
        class Truncated(Arena):
            def step(self, *actions):
                views = super().step(*actions)
                self.battle.done = True
                self.battle.finish_reason = '练习上限'
                return views

        with patch.object(prior_games, 'Arena', Truncated), self.assertRaises(ValueError):
            next(prior_games.pairs('train', 12, 1))

    def test_refuses_to_yield_partial_pair_when_second_game_stalls(self):
        class Stuck(Arena):
            def reset(self, *args, **kwargs):
                self.stuck = kwargs.get('swap')
                self.views_at_reset = super().reset(*args, **kwargs)
                return self.views_at_reset

            def step(self, *actions):
                if self.stuck:
                    return self.views_at_reset
                return super().step(*actions)

        with patch.object(prior_games, 'Arena', Stuck), self.assertRaises(ValueError):
            next(prior_games.pairs('train', 43, 1))
