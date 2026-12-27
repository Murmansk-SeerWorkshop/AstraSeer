"""End-to-end contract tests with tiny synthetic fixtures retained only in memory."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pvp.rl.actions import ACTION_COUNT
from pvp.rl.demonstrations import audit, read_games, validate_game
from pvp.rl.env import member
from pvp.session import Match
from pvp.state import CURRENT_RULES
from training import Sampler

NUMPY = importlib.util.find_spec('numpy')
TORCH = NUMPY and importlib.util.find_spec('torch')


def synthetic_game(split='train', seed=2):
    """Exercise the exact human file contract, never a file shipped as human data."""
    sampler = Sampler(1, standard_only=True, split=split)
    left, right = sampler.sample(4950), sampler.sample(4500)
    match = Match([member(left)], [member(right)], seed=seed)
    while not match.battle.done:
        match.play(*(match.battle.actions(side)[0] for side in (0, 1)))
    return dict(game_id=f'test-game-{split}-{seed}', source_id='test-source-'+split,
                pool='standard', confirmed=True, rules_version=CURRENT_RULES, split=split,
                setup=match.setup, group_ids=[[left['group_id']], [right['group_id']]],
                sides=[0, 1], winner=match.battle.winner,
                steps=[dict(left=t['commands'][0], right=t['commands'][1],
                            turn=t['turn'], decision=t['decision']) for t in match.steps])


def write_games(path, games):
    path.write_text(''.join(json.dumps(g) + '\n' for g in games), encoding='utf8')


class Demonstrations(unittest.TestCase):
    def test_roundtrip_both_views_and_use_only_confirmed_sides(self):
        row = synthetic_game()
        checked = validate_game(row)
        self.assertEqual(checked.game_id, row['game_id'])
        self.assertEqual(len(checked.episodes), 2)
        a, b = checked.episodes
        self.assertEqual(a.score, -b.score)
        self.assertEqual(len(a.reports), len(checked.steps))
        for episode in (a, b):
            frame = episode.reports[0]
            self.assertNotIn('skills', frame['enemy'])
            self.assertFalse(frame['enemy']['revealed'])
            self.assertNotIn('winner', frame)
            for report, action in zip(episode.reports, episode.actions, strict=True):
                self.assertTrue(report['mask'][action])
        row['sides'] = [1]
        self.assertEqual([e.side for e in validate_game(row).episodes], [1])
        row['steps'][0]['left'] = -999
        self.assertNotEqual(checked.steps[0]['left'], -999)

    def test_incomplete_trial_unconfirmed_or_fabricated_games_are_refused(self):
        valid = synthetic_game()
        bad = [dict(confirmed=False), dict(confirmed=1), dict(pool='trial'),
               dict(rules_version=CURRENT_RULES-1), dict(split='all'), dict(split='test'),
               dict(sides=[0, 0]), dict(sides=[False]), dict(sides=[]),
               dict(game_id=''), dict(source_id=' '), dict(group_ids=[]),
               dict(steps=valid['steps'][:-1]), dict(winner=1 if valid['winner'] != 1 else 0),
               dict(setup={**valid['setup'], 'experimental': True}),
               dict(setup={**valid['setup'], 'limit': 3}),
               dict(traces={'unknown': 1})]
        for fields in bad:
            with self.subTest(keys=tuple(fields)), self.assertRaises(ValueError):
                validate_game({**valid, **fields})
        for change in (dict(left=True), dict(right='switch:6'), dict(left='item:300749'),
                       dict(left=None), dict(turn=5), dict(decision='补位')):
            bad_row = deepcopy(valid)
            bad_row['steps'][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_game(bad_row)
        altered = deepcopy(valid)
        altered['setup']['right'][0]['panel']['hp'] += 1
        with self.assertRaisesRegex(ValueError, '原始配置'):
            validate_game(altered)

    def test_audit_rejects_duplicate_games_and_source_leakage(self):
        train, validation = synthetic_game(), synthetic_game('validation')
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'games.jsonl'
            write_games(path, [train, validation])
            self.assertEqual(len(read_games(path)), 2)
            summary = audit(path)
            self.assertEqual(summary['groups']['train']['games'], 1)
            self.assertEqual(summary['groups']['test']['games'], 0)
            self.assertNotIn(train['game_id'], json.dumps(summary))
            for other in (train, {**train, 'game_id': 'renamed'},
                          {**validation, 'source_id': train['source_id']}):
                write_games(path, [train, other])
                with self.assertRaisesRegex(ValueError, '第 2 行'):
                    read_games(path)
            for raw in ('', '{}', '{"a":1,"a":1}', '{"steps":', 'null'):
                path.write_text(raw, encoding='utf8')
                with self.assertRaises(ValueError):
                    read_games(path)

    @unittest.skipUnless(NUMPY, '可选的 NumPy 观测环境')
    def test_encoded_labels_are_only_from_a_complete_episode(self):
        import numpy as np
        game = validate_game(synthetic_game())
        rows, actions, score = game.episodes[0].arrays()
        self.assertEqual(len(rows), len(game.steps))
        self.assertTrue(rows[np.arange(len(rows)), actions - ACTION_COUNT].all())
        self.assertTrue(np.isfinite(rows).all())
        self.assertIn(score, (-1, 0, 1))

    def test_integer_inventory_keys_and_item_commands_roundtrip(self):
        from pvp.items import practice_inventory
        row = synthetic_game()
        match = Match(**row['setup'], inventory=practice_inventory())
        match.play('item:300749', 'item:300750')
        while not match.battle.done:
            match.play(*(match.battle.actions(side)[0] for side in (0, 1)))
        row['setup'] = match.setup
        row['setup']['inventory'] = practice_inventory()
        row['steps'] = [dict(left=s['commands'][0], right=s['commands'][1]) for s in match.steps]
        row['winner'] = match.battle.winner
        game = validate_game(row)
        a, b = game.episodes
        self.assertEqual((a.actions[0], b.actions[0]), (11, 12))
        self.assertFalse(a.reports[1]['mask'][11])
        self.assertEqual(a.reports[1]['foe_last_item'], 300750)
        self.assertEqual(game.setup['inventory'][0]['300749'], 1)
        row['setup']['inventory'][0][300749] = 0
        with self.assertRaises(ValueError):
            validate_game(row)
