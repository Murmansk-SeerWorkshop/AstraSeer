"""Preflight must exercise training inputs without training, writing weights or sampling test."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pvp.rl.actions import ACTION_COUNT, ITEM_IDS, ITEM_START
from tests.pvp.test_rl_pipeline import NUMPY, TORCH, synthetic_game, write_games


def preview(*args):
    from pvp.rl.preflight import main
    with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
        code = main(list(map(str, args)))
    result = json.loads(out.getvalue())
    assert code == int(bool(result['blockers']))
    assert ('阻塞' if code else '通过') in err.getvalue()
    return result


class Preflight(unittest.TestCase):
    def test_changed_catalog_during_one_read_cannot_publish_a_mixed_version(self):
        from pvp.rl import artifacts
        with patch.object(artifacts, '_catalog_revision', side_effect=[('old',), ('new',)]):
            with self.assertRaisesRegex(ValueError, '版本核对期间'):
                artifacts.manifest(training_only=True)

    def test_changed_core_panel_is_seen_before_export_in_an_already_running_process(self):
        from pvp.rl.artifacts import fingerprint
        from pvp.rl.selfcheck import audit_data
        from training import sampler as source
        original = fingerprint()
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('roster.json', 'core.jsonl', 'abnormal.json'):
                shutil.copyfile(source.DATA/name, root/name)
            try:
                with patch.object(source, 'DATA', root):
                    self.assertEqual(fingerprint(), original)
                    training = audit_data(47, training_only=True)['training_fingerprint']
                    path = root/'core.jsonl'
                    rows = [json.loads(line) for line in path.read_text('utf8').splitlines()]
                    for row in rows:
                        if row['sprite_id'] == 4500:
                            row['base_snapshot']['hp'] += 1
                    write_games(path, rows)
                    self.assertNotEqual(original, fingerprint())
                    self.assertNotEqual(training, audit_data(47, training_only=True)['training_fingerprint'])
            finally:
                source._catalog.cache_clear()
                source._partition.cache_clear()
                source._effect_names.cache_clear()
        self.assertEqual(fingerprint(), original)

    def test_plan_matches_trainer_and_cannot_request_optimization(self):
        from pvp.rl import preflight, train
        for extra in ([], ['--batch', '7', '--workers', '2', '--inventory', 'none'],
                      ['--demonstrations', 'demo.jsonl', '--updates', '0']):
            argv = ['run', '--updates', '2', *extra]
            given, expected = preflight.arguments(argv), train.arguments(argv)
            self.assertTrue(given.dry_run)
            self.assertEqual(train._resolve(given, None), train._resolve(expected, None))
            for k in set(vars(expected)) - {'dry_run'}:
                self.assertEqual(getattr(given, k), getattr(expected, k))
        self.assertEqual(train._resolve(preflight.arguments([]), None), train.DEFAULTS)

    def test_default_audit_never_expands_a_heldout_build(self):
        from pvp.rl.selfcheck import audit_data
        from training import Sampler
        builds = []
        original = Sampler.build

        def checked(sampler, *args):
            builds.append(sampler.split)
            return original(sampler, *args)

        with patch.object(Sampler, 'build', checked):
            report = audit_data(47, training_only=True)
        self.assertEqual(set(builds), {'train'})
        self.assertEqual(report['groups'], {'train': {'species': 21, 'groups': 29}})
        self.assertEqual(report['manifest']['pool'], 'standard-core')
        self.assertNotIn('fingerprint', report)
        self.assertEqual(len(report['training_fingerprint']), 64)

    def test_combined_file_checks_identity_but_never_replays_holdout(self):
        from pvp.rl.demonstrations import read_corpus
        train = synthetic_game()
        hidden = dict(synthetic_game('test'), steps='不可展开', winner='不可解读')
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'records.jsonl'
            write_games(path, [hidden, train])
            records, _ = read_corpus(path, training_only=True)
            self.assertFalse(hasattr(records[0], 'steps'))
            self.assertEqual(records[0].split, 'test')
            self.assertEqual(records[1].split, 'train')
            with self.assertRaises(ValueError):
                read_corpus(path)
            write_games(path, [train, dict(hidden, source_id=train['source_id'].upper())])
            with self.assertRaisesRegex(ValueError, '来源'):
                read_corpus(path, training_only=True)

    def test_invalid_parameters_block_without_creating_training_directory(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'run'
            report = preview(path, '--batch', 0)
            self.assertTrue(report['blockers'])
            self.assertFalse(path.exists())
            self.assertTrue(preview(path, '--output', path/'summary.json')['blockers'])
            self.assertFalse(path.exists())
            self.assertTrue(preview(path, '--resume')['blockers'])
            self.assertFalse(path.exists())

    def test_existing_summary_weights_and_nonempty_run_are_protected(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            summary = folder/'old.json'
            summary.write_text('keep', encoding='utf8')
            for args in (['--output', summary], ['--output', folder/'model.pt'], [folder],
                         ['--reports', folder/'raw.jsonl', '--output', folder/'raw.jsonl']):
                self.assertTrue(preview(*args)['blockers'])
            self.assertEqual(summary.read_text(encoding='utf8'), 'keep')
            self.assertEqual(list(folder.iterdir()), [summary])


@unittest.skipUnless(NUMPY, '需要可选的 NumPy')
class Supplies(unittest.TestCase):
    def test_wait_is_never_counted_as_a_skill_and_replacement_is_not_a_switch(self):
        from pvp.rl.reports import encode_report
        from pvp.rl.trainability import Profile
        base = dict(turn=2, me=dict(uid=4500), enemy=dict(uid=4950), replacement=True)
        profile = Profile()
        mask = [0]*ACTION_COUNT
        mask[0] = 1
        profile.decision(encode_report(dict(base, wait=True, mask=mask)), 0)
        mask[0], mask[5] = 0, 1
        profile.decision(encode_report(dict(base, bench=[dict(uid=4946)], mask=mask)), 5)
        report = profile.report()
        self.assertEqual(report['actions']['wait']['forced'], 1)
        self.assertEqual(report['actions']['replacement']['forced'], 1)
        self.assertEqual(report['actions']['skill']['selected'], 0)
        self.assertEqual(report['actions']['switch']['selected'], 0)
        self.assertEqual(report['slots'][0]['selected'], 1)
        self.assertIsNone(report['slots'][0]['voluntary_selected_when_legal'])
        self.assertIsNone(report['slots'][1]['selected_when_legal'])

    def test_item_phase_observes_real_hp_pp_control_and_stage_changes(self):
        from pvp.items import practice_inventory
        from pvp.rl.actions import commands
        from pvp.rl.env import _ObservedBattle
        from pvp.rl.observation import report_view
        from pvp.rl.reports import encode_report
        from pvp.rl.trainability import Profile
        expected = {300701: {'hp', 'pp'}, 300749: {'hp', 'ailment', 'control'},
                    300750: {'stages', 'pp'}, 300751: {'hp'}}
        for key in ITEM_IDS:
            with self.subTest(item=key):
                b = _ObservedBattle(left=[4500], right=[4950], audit=True,
                                    inventory=practice_inventory())
                user = b.front(0)
                user.hp -= 240
                user.pp[next(iter(user.pp))] -= 1
                user.status['害怕'] = 3
                user.stages['atk'] = -2
                slots = commands(b, 0)
                action = slots.index(f'item:{key}')
                profile = Profile()
                profile.decision(encode_report(report_view(b, 0, slots)), action)
                with profile.item_phase(b, {0: action}):
                    b.step(slots[action], 'item:300701')
                self.assertIsNone(b.phase_observer)
                summary = profile.report()
                self.assertEqual(summary['items'][str(key)]['used'], 1)
                self.assertEqual(sum(r['used'] for r in summary['items'].values()), 1)
                effects = summary['effects']
                self.assertEqual({k for k, v in effects.items() if v['effective']}, expected[key])
                self.assertEqual({k for k, v in effects.items() if v['chosen_at_need']}, expected[key])
                self.assertEqual(effects['hp']['amount'], {300701: 150, 300749: 170,
                                                          300750: 0, 300751: 240}[key])
                self.assertEqual(effects['pp']['amount'], int('pp' in expected[key]))


@unittest.skipUnless(TORCH, '需要可选的 PyTorch')
class PreflightRuntime(unittest.TestCase):
    def test_invalid_device_and_quick_initial_policy_are_blockers(self):
        from pvp.rl.model import Policy
        with patch('torch.cuda.is_available', return_value=False):
            report = preview('--device', 'cuda')
        self.assertIn('CUDA', report['blockers'][0])
        net = Policy()
        net.metadata = dict(provenance=dict(purpose='quick'), updates=9)
        net.checkpoint_sha256 = '1'*64
        with patch('pvp.rl.model.load_policy', return_value=net):
            report = preview('--initial', 'test-fixture')
        self.assertIn('正式训练', report['blockers'][0])

    def test_resume_keeps_torn_metrics_and_two_workers_reproduce_local_batch(self):
        import torch
        from pvp.rl import preflight, runtime, train
        hp = dict(train.DEFAULTS, episodes=2, seed=3, inventory='none', batch=1)
        local = preview('--episodes', 2, '--batch', 1, '--seed', 3, '--inventory', 'none',
                        '--iterations', 1)
        self.assertFalse(local['blockers'], local['blockers'])
        self.assertEqual(local['simulation']['opponent'], 'balanced')
        runtime.configure(hp['device'], hp['threads'], hp['seed'])
        settings = runtime.config(hp, dict(purpose='training'))
        learner = runtime.Learner(settings)
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            run = Path(tmp)
            (run/'state.pt').write_bytes(b'placeholder for mocked read_state')
            logs = runtime.Metrics(run)
            logs.emit(event='init', config=settings)
            state = dict(config=settings, updates=0, steps=0, imitation_epochs=0,
                         model=learner.policy.state_dict(), optimizer=learner.optim.state_dict(),
                         history=learner.history.entries, metrics=logs.prefix(),
                         rng=learner.rng.getstate(), torch_rng=torch.get_rng_state())
            logs.path.write_bytes(logs.path.read_bytes()+b'torn')
            before = {p: p.read_bytes() for p in run.iterdir()}
            with patch.object(preflight, 'read_state', return_value=state), \
                    patch.object(torch, 'save', side_effect=AssertionError):
                report = preview(run, '--resume', '--workers', 2, '--iterations', 1)
                self.assertTrue(preview(run, '--resume', '--seed', 7)['blockers'])
            self.assertFalse(report['blockers'], report['blockers'])
            self.assertEqual(report['uncommitted_metrics_bytes'], 4)
            self.assertEqual(report['simulation'], local['simulation'])
            self.assertEqual(list(report['simulation']['by_starting_inventory']), ['none'])
            self.assertEqual(report['sampling'], local['sampling'])
            self.assertEqual(before, {p: p.read_bytes() for p in run.iterdir()})

    def test_corrupt_reward_is_blocked_even_if_all_labels_are_valid(self):
        from pvp.rl import preview as module
        original = module.sample_iteration

        def corrupt(*args, **kwargs):
            result = original(*args, **kwargs)
            result[3]['reward'][0, 0] += .1
            return result

        with patch.object(module, 'sample_iteration', side_effect=corrupt):
            result = preview('--episodes', 1, '--iterations', 1)
        self.assertIn('公开势能', result['blockers'][0])
        self.assertTrue(result['parameters_unchanged'])

    def test_default_ppo_flow_no_training_or_heldout_games(self):
        import torch
        from training import Sampler
        original = Sampler.__init__

        def verify_split(sampler, *args, **kwargs):
            self.assertEqual(kwargs.get('split'), 'train')
            return original(sampler, *args, **kwargs)

        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'run'
            summary = Path(tmp)/'summary.json'
            with patch.object(Sampler, '__init__', verify_split), \
                    patch.object(torch.optim.AdamW, 'step', side_effect=AssertionError), \
                    patch.object(torch.Tensor, 'backward', side_effect=AssertionError), \
                    patch.object(torch, 'save', side_effect=AssertionError):
                result = preview(path, '--episodes', 3, '--batch', 2, '--updates', 100,
                                 '--iterations', 1, '--output', summary)
            self.assertFalse(result['blockers'], result['blockers'])
            self.assertTrue(result['warnings'])
            self.assertEqual(json.loads(summary.read_text('utf8')), result)
            self.assertEqual(list(Path(tmp).iterdir()), [summary])
            self.assertEqual(result['optimizer_steps'], 0)
            self.assertTrue(result['parameters_unchanged'])
            simulation = result['simulation']
            self.assertEqual(simulation['perspectives_by_side'], [2, 1])
            self.assertEqual(sum(simulation['outcomes'].values()), 3)
            self.assertEqual(len(simulation['slots']), ACTION_COUNT)
            n = simulation['inputs']['observations']
            buckets = list(simulation['by_starting_inventory'].values())
            self.assertEqual(n, sum(entry['decisions'] for entry in buckets))
            self.assertEqual(sum(entry['perspectives'] for entry in buckets), 3)
            self.assertEqual(sum(entry['selected_items'] for entry in buckets),
                             simulation['actions']['item']['selected'])
            self.assertEqual(n, sum(slot['selected'] for slot in simulation['slots']))
            self.assertEqual(n, simulation['replayed_steps'])
            self.assertEqual(simulation['inputs']['voluntary'], simulation['forward']['actor_steps'])
            self.assertGreater(result['throughput']['steps_per_second'], 0)
            self.assertGreater(result['latency_ms']['bars']['p95'], 0)
            self.assertEqual(len(simulation['items']), len(ITEM_IDS))
            for i, slot in enumerate(simulation['slots']):
                self.assertEqual(i, slot['index'])
                self.assertGreaterEqual(slot['legal'], slot['selected'])
                self.assertAlmostEqual(slot['selected_fraction'], slot['selected']/n, places=5)
                if i >= ITEM_START:
                    entry = simulation['items'][str(ITEM_IDS[i-ITEM_START])]
                    self.assertEqual(entry['used'] + entry['cancelled'], slot['selected'])

    def test_bc_only_honors_sides_and_reports_never_become_targets(self):
        with TemporaryDirectory() as tmp:
            path, visible = Path(tmp)/'games.jsonl', Path(tmp)/'visible.jsonl'
            game = dict(synthetic_game(), sides=[1])
            write_games(path, [game, dict(synthetic_game('validation'), steps=None)])
            write_games(visible, [dict(turn=1, me=dict(uid=4950), enemy=dict(uid=4422))])
            options = ['--demonstrations', path, '--updates', 0, '--reports', visible,
                       '--iterations', 1]
            report = preview(*options)
            self.assertFalse(report['blockers'], report['blockers'])
            self.assertIsNone(report['simulation'])
            self.assertEqual(report['human']['perspectives_by_side'], [0, 1])
            self.assertEqual(report['human']['inputs']['observations'], len(game['steps']))
            self.assertNotIn(game['source_id'], json.dumps(report))
            self.assertEqual(report['input_gaps']['human']['mask'], 1)
            self.assertNotIn('actions', report['reports'])
            write_games(visible, [dict(winner=1)])
            invalid = preview(*options)
            self.assertFalse(invalid['blockers'])
            self.assertIsNone(invalid['reports'])
            self.assertTrue(any('战报' in w for w in invalid['warnings']))
            write_games(path, [dict(game, confirmed=False)])
            self.assertTrue(preview(*options)['blockers'])
