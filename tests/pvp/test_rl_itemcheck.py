"""Diagnostic examples never create human labels or trainable weights outside these fixtures."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pvp.items import practice_inventory
from pvp.rl.actions import ACTION_COUNT, ITEM_IDS, ITEM_START
from pvp.rl.demonstrations import audit, validate_game
from pvp.rl.env import Arena
from pvp.session import Match
from tests.pvp.test_rl_pipeline import NUMPY, TORCH, synthetic_game, write_games


def item_fixture(split='train'):
    """Exercise each slot on the explicitly labeled right; the left uses a different order."""
    example = synthetic_game(split)
    match = Match(**example['setup'], inventory=practice_inventory())
    for left, right in zip(reversed(ITEM_IDS), ITEM_IDS):
        match.play(f'item:{left}', f'item:{right}')
    while not match.battle.done:
        match.play(*(match.battle.actions(side)[0] for side in (0, 1)))
    return dict(example, setup=match.setup, winner=match.battle.winner, sides=[1],
                steps=[dict(left=s['commands'][0], right=s['commands'][1]) for s in match.steps])


class ItemAccounting(unittest.TestCase):
    def test_all_supplies_roundtrip_through_human_game_without_numpy(self):
        source = item_fixture()
        episode, = validate_game(source).episodes
        self.assertEqual(episode.actions[:4], tuple(range(ITEM_START, ACTION_COUNT)))
        for offset, key in enumerate(ITEM_IDS):
            self.assertTrue(episode.reports[offset]['mask'][ITEM_START+offset])
            self.assertFalse(episode.reports[offset+1]['mask'][ITEM_START+offset])
            self.assertEqual(episode.reports[offset+1]['own_last_item'], key)
        with TemporaryDirectory() as tmp:
            file = Path(tmp)/'fixture.jsonl'
            write_games(file, [source])
            counts = audit(file)['groups']['train']
            self.assertEqual(counts['commands']['item'], 4)
            self.assertEqual(counts['item_selections'], {str(k): 1 for k in ITEM_IDS})


@unittest.skipUnless(NUMPY, '需要可选的 NumPy')
class SupplyInputs(unittest.TestCase):
    def test_natural_cases_use_only_training_games_and_visible_information(self):
        import numpy as np
        from pvp.rl.item_scenarios import coverage_distribution, discover, restore
        from training import Sampler
        init = Sampler.__init__

        def check(sampler, *args, **kwargs):
            self.assertEqual(kwargs['split'], 'train')
            return init(sampler, *args, **kwargs)

        with patch.object(Sampler, '__init__', check):
            plans = discover(47, 8, 6)
            self.assertEqual(set(plans), {'healthy', 'control', 'hp', 'pp', 'stages', 'ailment'})
            plan = plans['control']
            arena, history = restore(plan)
            row = arena.observe(plan.side)
            self.assertEqual(len(history), len(plan.prefix)+1)
            actor = coverage_distribution(row)
            self.assertGreater(actor[11], actor[12])
            self.assertGreater(actor[11], 0.)
            self.assertLess(actor[11], 1.)
            other = 1-plan.side
            arena.battle.party[other]['item:300749'] = 0
            for u in arena.battle.teams[other]:
                u.pp.clear()
                u.resist.clear()
            second = arena.observe(plan.side)
            np.testing.assert_array_equal(row, second)
            self.assertEqual(actor, coverage_distribution(second))
            disabled, _ = restore(plan, with_items=False)
            fallback = coverage_distribution(disabled.observe(plan.side))
            self.assertEqual(fallback[ITEM_START:], (0.,)*4)

    def test_zero_capacity_is_not_a_pp_deficit(self):
        from pvp.rl.trainability import Profile
        arena = Arena(49, inventory='practice')
        row, _ = arena.reset([3711], [4950])
        self.assertEqual(arena.battle.front(0).skills[38319].pp, 0)
        stats = Profile()
        stats.decision(row, 0)
        self.assertEqual(stats.effects['pp']['needed'], 0)
        arena.battle.front(0).pp[26358] -= 1
        stats.decision(arena.observe(0), 0)
        self.assertEqual(stats.effects['pp']['needed'], 1)

    def test_slot_counters_exclude_illegal_labels_and_padding(self):
        import numpy as np
        from pvp.rl.action_stats import ActionCounts
        tally = ActionCounts()
        indices = np.arange(ACTION_COUNT)
        masks = np.eye(ACTION_COUNT)
        tally.add(masks, indices)
        self.assertEqual(tally.report()['action_counts'], [1]*ACTION_COUNT)
        self.assertEqual(tally.report()['legal_counts'], [1]*ACTION_COUNT)
        self.assertEqual(tally.report()['item_selections'], {str(k): 1 for k in ITEM_IDS})
        for bad in (indices.astype(float), indices+1, indices[::-1]):
            with self.assertRaises(ValueError):
                tally.add(masks, bad)
        self.assertEqual(tally.report()['action_counts'], [1]*ACTION_COUNT)

    def test_interrupted_item_remains_a_decision_but_not_a_debit(self):
        import numpy as np
        from pvp.rl.action_stats import ActionCounts
        tally = ActionCounts()
        mask = np.ones((3, ACTION_COUNT), dtype=bool)
        tally.add(mask, [11, 11, 1], consumed=[True, False, False])
        counts = tally.report()
        self.assertEqual(counts['item_selections']['300749'], 2)
        self.assertEqual(counts['item_activations']['300749'], 1)
        self.assertEqual(counts['item_cancellations']['300749'], 1)
        with self.assertRaises(ValueError):
            tally.add(mask, [11, 11, 1], consumed=[True, False, True])
        self.assertEqual(tally.report(), counts)

    def test_checkpoint_metrics_reject_bad_slot_width_and_impossible_debits(self):
        import numpy as np
        from pvp.rl.action_stats import ActionCounts, check_counts
        tally = ActionCounts()
        tally.add(np.ones((2, ACTION_COUNT)), [0, 12], consumed=[False, True])
        row = dict(event='ppo', decisions=2, item_uses=1, **tally.report())
        check_counts(row)
        for fields in (dict(item_uses=0), dict(action_counts=[0]*10),
                       dict(legal_counts=[0]*14), dict(item_activations={}),
                       dict(item_cancellations=row['item_selections'])):
            with self.assertRaises(ValueError):
                check_counts(dict(row, **fields))


@unittest.skipUnless(TORCH, '需要可选的 PyTorch')
class SupplyPipeline(unittest.TestCase):
    def test_actor_signal_has_correct_direction_and_excludes_forced_steps(self):
        import torch
        from pvp.rl.preview import choice_signal
        from pvp.rl.optimize import PPOBatch
        env = Arena(47, inventory='practice')
        row, _ = env.reset()
        x = torch.from_numpy(row).expand(3, 1, -1).clone()
        x[2, 0, -ACTION_COUNT:] = 0
        x[2, 0, -ACTION_COUNT] = 1
        batch = PPOBatch(x, torch.tensor([[10], [11], [0]]), torch.log(torch.tensor([[.5], [.25], [1.]])),
                         torch.ones(3, 1, dtype=torch.bool), torch.tensor([1]),
                         torch.tensor([[True], [True], [False]]), torch.tensor([[2.], [-1.], [9.]]),
                         torch.zeros(3, 1))
        stats = choice_signal(batch)
        self.assertEqual(stats['slots'][0]['n'], 0)
        self.assertEqual(stats['slots'][10]['positive'], 1)
        self.assertAlmostEqual(stats['slots'][10]['mean_abs'], 1.)
        self.assertEqual(stats['slots'][11]['negative'], 1)
        self.assertAlmostEqual(stats['slots'][11]['mean_abs'], .75)
        self.assertEqual(stats['at_need']['control']['n'], 0)

    def test_interventions_and_frozen_rollout_do_not_train_or_create_weights(self):
        import torch
        from pvp.rl.itemcheck import main
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/'report.json'
            with patch.object(torch.optim.AdamW, 'step', side_effect=AssertionError), \
                    patch.object(torch.Tensor, 'backward', side_effect=AssertionError), \
                    patch.object(torch, 'save', side_effect=AssertionError), \
                    redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                code = main(['--output', str(dest)])
            self.assertEqual(code, 0, err.getvalue())
            result = json.loads(out.getvalue())
            self.assertEqual(json.loads(dest.read_text('utf8')), result)
            self.assertEqual(list(Path(tmp).iterdir()), [dest])
        self.assertEqual(result['optimizer_steps'], 0)
        self.assertEqual(result['weight_files_written'], 0)
        self.assertTrue(result['parameters_unchanged'])
        self.assertEqual(result['split'], 'train')
        self.assertTrue(result['coverage_complete'], result['warnings'])
        for name, case in result['cases'].items():
            self.assertTrue(case['unknown_inventory_outcome_only'])
            self.assertTrue(case['no_stock_masked'])
            self.assertLess(case['reference']['slot'], ITEM_START)
            self.assertEqual(len(case['policy_probabilities']), ACTION_COUNT)
            for key, branch in case['items'].items():
                self.assertEqual(branch['slot'], ITEM_START + ITEM_IDS.index(int(key)))
                self.assertTrue(branch['legal'])
                self.assertGreater(case['policy_probabilities'][branch['slot']], 0.)
                self.assertIn(branch['outcome_delta'], range(-2, 3))
                self.assertEqual(branch['outcome_delta'],
                                 branch['outcome'] - case['reference']['outcome'])
                if name == 'healthy':
                    self.assertTrue(branch['consumed'])
                    self.assertFalse(any(branch['gains'].values()))
        for effect, key in (('control', 300749), ('stages', 300750), ('hp', 300751), ('pp', 300701)):
            branch = result['cases'][effect]['items'][str(key)]
            self.assertTrue(branch['consumed'])
            self.assertGreater(branch['gains'][effect], 0)
        self.assertEqual(result['cases']['control']['items']['300750']['gains']['control'], 0)
        self.assertEqual(result['cases']['stages']['items']['300749']['gains']['stages'], 0)
        signal = result['simulation']['forward']['choice_signal']
        self.assertEqual(len(signal['slots']), ACTION_COUNT)
        self.assertEqual(sum(s['n'] for s in signal['slots']),
                         result['simulation']['forward']['actor_steps'])
        self.assertTrue(any(s['positive'] + s['negative'] for s in signal['slots'][ITEM_START:]))

    def test_known_zero_stock_batch_has_no_item_choices_but_keeps_the_interventions(self):
        from pvp.rl.itemcheck import main
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            code = main(['--inventory', 'none', '--search-openings', '1', '--search-steps', '1',
                         '--episodes', '1', '--batches', '2'])
        self.assertEqual(code, 0)
        result = json.loads(out.getvalue())
        self.assertFalse(result['coverage_complete'])
        self.assertEqual(set(result['cases']), {'healthy'})
        self.assertEqual(len(result['cases']['healthy']['items']), len(ITEM_IDS))
        batches = result['sample_summary']
        self.assertEqual(batches['games'], 2)
        self.assertEqual([b['seed'] for b in batches['batches']], [47, 48])
        for s in batches['items'].values():
            self.assertEqual(s['n'], 0)
        for entry in batches['at_need'].values():
            self.assertEqual(entry['available'], 0)

    def test_item_targets_reach_imitation_and_validation_for_only_the_selected_side(self):
        import torch
        from pvp.rl.eval import human_agreement
        from pvp.rl.model import Policy
        from pvp.rl.optimize import imitate_epoch
        torch.set_num_threads(1)
        net = Policy()
        model_counts = {str(k): 1 for k in ITEM_IDS}
        with patch('pvp.rl.optimize._update', return_value=torch.tensor(0.)), torch.no_grad():
            stats = imitate_epoch(net, None, [validate_game(item_fixture())], batch=1, device='cpu')
        self.assertEqual(stats['item_selections'], model_counts)
        self.assertEqual(sum(stats['action_counts']), stats['actor_steps'])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'fixture.jsonl'
            write_games(path, [item_fixture('validation')])
            report = human_agreement(path, net, 'validation', 'cpu')
            self.assertEqual(report['targets']['item_selections'], model_counts)
            self.assertEqual(sum(report['predictions']['action_counts']), report['decisions'])

    def test_rollout_evaluation_counts_actor_only_and_omits_finished_columns(self):
        import torch
        from pvp.rl.action_stats import ActionCounts
        from pvp.rl.model import Policy
        from pvp.rl.rollout import play
        from pvp.rl.vector import Vector
        torch.set_num_threads(1)
        net = Policy()
        with torch.no_grad():
            net.item_bias.fill_(100)
        counts = ActionCounts()
        with Vector(1) as group:
            _, records = play(group, net, [(1, 0), (2, 1)], 'balanced', split='validation',
                              inventory='practice', collect_predictions=True, action_stats=counts)
        summary = counts.report()
        self.assertEqual(sum(summary['action_counts']), sum(len(s) for s, _ in records['full']))
        self.assertEqual(summary['item_selections'], {str(k): 2 for k in ITEM_IDS})
        self.assertEqual(summary['item_activations'], {str(k): 2 for k in ITEM_IDS})
