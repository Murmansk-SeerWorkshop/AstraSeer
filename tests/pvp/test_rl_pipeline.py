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


def _read_assignments(path):
    from pvp.rl.demonstrations import human_assignments, read_corpus
    games, checksum = read_corpus(path)
    return human_assignments({}, games, checksum)


class Demonstrations(unittest.TestCase):
    def test_anonymous_codes_fold_case_and_unicode_but_allow_same_source_same_split(self):
        left = dict(synthetic_game(), source_id='Anon-1', game_id='Match_A')
        same = dict(synthetic_game(seed=3), source_id='ANON-1')
        heldout = synthetic_game('validation')
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'ids.jsonl'
            write_games(path, [left, same])
            self.assertEqual(audit(path)['groups']['train']['sources'], 1)
            for conflicting in (dict(heldout, source_id='Ａｎｏｎ-1'),
                                dict(heldout, game_id='match_a')):
                write_games(path, [left, conflicting])
                with self.assertRaisesRegex(ValueError, '第 2 行'):
                    read_games(path)

    def test_human_assignment_digest_is_process_independent_and_has_no_cleartext_ids(self):
        from concurrent.futures import ProcessPoolExecutor
        import multiprocessing
        sample = synthetic_game()
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'ids.jsonl'
            write_games(path, [sample, synthetic_game('test')])
            expected = _read_assignments(path)
            with ProcessPoolExecutor(2, mp_context=multiprocessing.get_context('spawn')) as pool:
                jobs = [pool.submit(_read_assignments, path) for _ in range(2)]
                for job in jobs:
                    self.assertEqual(expected, job.result(timeout=60))
            for code in (sample['source_id'], sample['game_id']):
                self.assertNotIn(code, json.dumps(expected))

    def test_damaged_assignments_cannot_authorize_a_new_corpus(self):
        from pvp.rl.demonstrations import human_assignments
        sample = validate_game(synthetic_game())
        original = human_assignments({}, [sample], '1' * 64)
        for bad in (None, {}, dict(original, salt='bad'),
                    dict(original, groups=dict(original['groups'], train=[])),
                    dict(original, groups=dict(original['groups'], test=original['groups']['train']))):
            metadata = dict(imitation_epochs=1, provenance=dict(human_assignments=bad))
            with self.assertRaises(ValueError):
                human_assignments(metadata, [sample], '1' * 64)

    def test_known_holdout_source_cannot_move_to_training_or_final_test(self):
        from pvp.rl.demonstrations import human_assignments
        known = validate_game(dict(synthetic_game('validation'), source_id='group-Z'))
        prior = human_assignments({}, [known], '1' * 64)
        metadata = dict(provenance=dict(human_assignments=prior))
        for split in ('train', 'test'):
            other = validate_game(dict(synthetic_game(split), source_id='Group-z'))
            with self.assertRaisesRegex(ValueError, '跨分组'):
                human_assignments(metadata, [other], '2' * 64)
        self.assertEqual(prior, human_assignments(metadata))

    def test_legacy_games_replay_but_stamped_versions_must_match(self):
        from pvp.rl.artifacts import fingerprint
        row = synthetic_game()
        stamp = fingerprint()
        self.assertEqual(validate_game(dict(row, fingerprint=stamp)), validate_game(row))
        for version in ('0'*64, None, True):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, '指纹'):
                validate_game(dict(row, fingerprint=version))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'games.jsonl'
            write_games(path, [dict(row, fingerprint=stamp)])
            self.assertEqual(read_games(path)[0], validate_game(row))
            write_games(path, [dict(row, fingerprint='0'*64)])
            with self.assertRaisesRegex(ValueError, '指纹'):
                read_games(path)

    def test_negative_seed_cannot_repackage_a_duplicate_game(self):
        # Python's Random(-n) uses the same stream as Random(n).
        row = synthetic_game(seed=2)
        duplicate = deepcopy(row)
        duplicate['game_id'] = 'renamed'
        duplicate['setup']['seed'] = -2
        with self.assertRaises(ValueError):
            validate_game(duplicate)

    def test_corpus_digest_is_of_original_bytes_including_bom_and_crlf(self):
        from pvp.rl.artifacts import file_hash
        from pvp.rl.demonstrations import read_corpus
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'games.jsonl'
            text = json.dumps(synthetic_game(), ensure_ascii=False) + '\r\n\r\n'
            path.write_bytes(text.encode('utf-8-sig'))
            games, checksum = read_corpus(path)
            self.assertEqual(len(games), 1)
            self.assertEqual(checksum, file_hash(path))
            self.assertEqual(checksum, audit(path)['corpus_sha256'])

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


@unittest.skipUnless(TORCH, '可选的 PyTorch 训练环境')
class Imitation(unittest.TestCase):
    def test_imitation_and_ppo_value_targets_use_same_public_reward(self):
        from unittest.mock import patch
        import torch
        from pvp.rl.env import _ObservedBattle
        from pvp.rl.model import Policy
        from pvp.rl.optimize import imitate_epoch
        from pvp.rl.vector import GAMMA
        torch.set_num_threads(1)
        game = validate_game(synthetic_game())
        battle = _ObservedBattle(**game.setup)
        values = []
        for idx, step in enumerate(game.steps):
            # Each fixture team has one visible front so these are all public bars.
            left, right = (next(iter(team.values())).hp for team in battle.public.seen)
            before = .15 * (left - right)/1000
            score = 0 if game.winner is None else 1 if game.winner == 0 else -1
            values.append(score * GAMMA ** (len(game.steps) - 1 - idx) - before)
            battle.public.begin()
            battle.step(step['left'], step['right'])
            battle.refresh()
        net = Policy()
        with torch.no_grad():
            for parameter in net.value.parameters():
                parameter.zero_()
        with patch('pvp.rl.optimize._update', return_value=torch.tensor(0.)):
            report = imitate_epoch(net, None, [game], batch=1, device='cpu')
        self.assertAlmostEqual(report['value_mse'], sum(v*v for v in values)/len(values), places=5)

    def test_supervised_dry_loss_uses_all_chosen_human_sides_and_rejects_other_splits(self):
        from unittest.mock import patch
        import torch
        from pvp.rl.model import Policy
        from pvp.rl.optimize import imitate_epoch
        torch.set_num_threads(1)
        net = Policy()
        train = validate_game(synthetic_game())
        with patch('pvp.rl.optimize._update', return_value=torch.tensor(0.)) as step:
            stats = imitate_epoch(net, None, [train], batch=1, device='cpu')
            self.assertEqual(stats['actor_steps'], len(train.steps)*2)
            self.assertGreater(stats['cross_entropy'], 0.)
            for split in ('validation', 'test'):
                other = validate_game(synthetic_game(split))
                with self.assertRaises(ValueError):
                    imitate_epoch(net, None, [train, other], batch=1, device='cpu')
            self.assertEqual(step.call_count, 1)


class Runtime(unittest.TestCase):
    def test_training_opponent_mixture_matches_the_diagnostic_contract(self):
        from collections import Counter
        from pvp.rl.train import OPPONENT_PERCENT, opponent_kind
        observed = Counter(opponent_kind(i/100) for i in range(100))
        self.assertEqual(dict(observed), OPPONENT_PERCENT)
        self.assertEqual(observed, dict(random=5, damage=10, balanced=20, latest=20, history=45))
        for invalid in (-.01, 1., float('nan')):
            with self.assertRaises(ValueError):
                opponent_kind(invalid)

    def test_two_sources_cannot_share_a_playable_holdout_build(self):
        from unittest.mock import patch
        from pvp.rl.artifacts import manifest
        with patch('pvp.rl.env.member', return_value=dict(uid=4950, panel={})):
            with self.assertRaisesRegex(ValueError, '两个分组'):
                manifest()

    def test_standard_manifest_ignores_only_trial_resolvers(self):
        from unittest.mock import patch
        from pvp.rl.artifacts import PACKAGE, fingerprint
        files = list(PACKAGE.parent.glob('*.py'))
        original = fingerprint()
        with TemporaryDirectory() as tmp:
            additions = [Path(tmp)/name for name in ('trial_extra_h.py', 'soul_group_z.py',
                                                     'new_shared_mechanic.py')]
            for path in additions:
                path.write_text('temporary fixture', encoding='utf8')
            with patch.object(Path, 'glob', return_value=[*files, *additions[:2]]):
                self.assertEqual(original, fingerprint())
            with patch.object(Path, 'glob', return_value=[*files, *additions]):
                self.assertNotEqual(original, fingerprint())

    def test_committed_metrics_are_verified_and_uncommitted_tail_is_preserved(self):
        from contextlib import redirect_stdout
        import io
        from pvp.rl.runtime import Metrics, run_lock
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            path = Path(folder)
            with run_lock(path, False):
                log = Metrics(path)
                log.emit(event='init', value=1)
                prefix = log.prefix()
                log.emit(event='pending', value=2)
                original = log.path.read_bytes()
            Metrics(path, prefix, dry_run=True)
            self.assertEqual(log.path.read_bytes(), original)
            restored = Metrics(path, prefix)
            tail, = path.glob('metrics.uncommitted-*.jsonl')
            self.assertEqual(restored.path.read_bytes() + tail.read_bytes(), original)
            with self.assertRaises(ValueError):
                with run_lock(path, False):
                    self.fail('非空目录不允许覆盖')
            log.path.write_bytes(b'X' + log.path.read_bytes()[1:])
            with self.assertRaisesRegex(ValueError, '指标记录'):
                Metrics(path, prefix)

    def test_plain_data_selfcheck_does_not_require_torch(self):
        from pvp.rl.selfcheck import audit_data
        data = audit_data(47)
        self.assertTrue(data['ready'])
        self.assertEqual(data['manifest']['actions'], ACTION_COUNT)
        self.assertEqual(data['manifest']['rules'], CURRENT_RULES)
        self.assertEqual(sum(v['groups'] for v in data['groups'].values()), 53)


@unittest.skipUnless(TORCH, '可选的 PyTorch 训练环境')
class Checkpoints(unittest.TestCase):
    def test_readonly_export_recovers_interrupted_publication_and_keeps_source_bytes(self):
        from contextlib import redirect_stdout
        import io
        from unittest.mock import patch
        import torch
        from pvp.rl.artifacts import file_hash, write_json
        from pvp.rl.checkpoint import main
        from pvp.rl.inference import Predictor
        from pvp.rl.runtime import Learner, Metrics, config, configure
        from pvp.rl.train import DEFAULTS
        configure('cpu', 1, DEFAULTS['seed'])
        settings = config(DEFAULTS, dict(purpose='quick'))
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            folder = Path(tmp)/'run'
            target = Path(tmp)/'recovered.pt'
            write_json(folder/'config.json', settings)
            log = Metrics(folder)
            log.emit(event='init', config=settings)
            original = Learner(settings)
            original.save(folder, log)
            self.assertEqual(main([str(folder)])['policy_status'], 'current')
            (folder/'policy.pt').rename(Path(tmp)/'archived.pt')
            with (folder/'metrics.jsonl').open('ab') as out:
                out.write(b'torn')
            before = {p.name: file_hash(p) for p in folder.iterdir()}
            with patch('torch.optim.AdamW.step', side_effect=AssertionError('optimizer')), \
                    patch('torch.Tensor.backward', side_effect=AssertionError('gradient')):
                result = main([str(folder), '--export', str(target)])
            self.assertEqual(result['policy_status'], 'missing')
            self.assertEqual(result['uncommitted_bytes'], 4)
            self.assertEqual(result['state_sha256'], before['state.pt'])
            self.assertEqual(result['export_sha256'], file_hash(target))
            self.assertEqual({p.name: file_hash(p) for p in folder.iterdir()}, before)
            model = Predictor.from_checkpoint(target)
            self.assertEqual(model.purpose, 'quick')
            self.assertFalse(model.trained)
            for source, actual in zip(original.policy.parameters(), model.net.parameters(), strict=True):
                self.assertTrue(torch.equal(source, actual))
            with self.assertRaises(FileExistsError):
                main([str(folder), '--export', str(target)])
            write_json(folder/'config.json', dict(settings, trainer='wrong'), overwrite=True)
            with self.assertRaisesRegex(ValueError, '配置'):
                main([str(folder), '--export', str(Path(tmp)/'unsafe.pt')])
            self.assertFalse((Path(tmp)/'unsafe.pt').exists())

    def test_resume_rejects_corrupt_optimizer_and_inconsistent_history(self):
        from contextlib import redirect_stdout
        import io
        import torch
        from pvp.rl.runtime import Learner, Metrics, config, configure, read_state
        from pvp.rl.train import DEFAULTS
        configure('cpu', 1, DEFAULTS['seed'])
        settings = config(DEFAULTS, dict(purpose='quick'))
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            folder = Path(tmp)
            log = Metrics(folder)
            log.emit(event='init', config=settings)
            Learner(settings).save(folder, log)
            state = read_state(folder/'state.pt')
            state['optimizer']['param_groups'][0]['lr'] = .99
            with self.assertRaisesRegex(ValueError, '优化器'):
                Learner(settings, state=state)
            state = read_state(folder/'state.pt')
            state['optimizer']['state'][0] = dict(step=torch.tensor(1.), exp_avg=torch.ones(99),
                                                  exp_avg_sq=torch.tensor([float('nan')]))
            with self.assertRaisesRegex(ValueError, '优化器'):
                Learner(settings, state=state)
            state = read_state(folder/'state.pt')
            state['history'][0]['games'] = 1.5
            with self.assertRaisesRegex(ValueError, '历史'):
                Learner(settings, state=state)

    def test_export_preserves_smoke_mark_and_validates_nonempty_adam_and_progress(self):
        from contextlib import redirect_stdout
        import io
        from unittest.mock import patch
        import torch
        from pvp.rl.checkpoint import inspect_checkpoint
        from pvp.rl.inference import Predictor
        from pvp.rl.runtime import Learner, Metrics, config, configure
        from pvp.rl.train import DEFAULTS
        hp = dict(DEFAULTS, episodes=2)
        configure('cpu', 1, hp['seed'])
        settings = config(hp, dict(purpose='smoke'))
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), \
                patch('torch.optim.AdamW.step', side_effect=AssertionError('optimizer')):
            root = Path(tmp)
            logs = Metrics(root)
            logs.emit(event='init', config=settings)
            original = Learner(settings)
            # Simulate committing state and stopping before policy publication. No step executes.
            original.save(root, logs)
            old = (root/'policy.pt').read_bytes()
            for param in original.policy.parameters():
                original.optim.state[param] = dict(step=torch.tensor(1.),
                                                   exp_avg=torch.zeros_like(param),
                                                   exp_avg_sq=torch.zeros_like(param))
            original.updates, original.steps = 1, 7
            logs.emit(event='ppo', update=1, games=2, decisions=7, steps=7)
            original.save(root, logs)
            (root/'policy.pt').write_bytes(old)
            output = root/'new.pt'
            summary = inspect_checkpoint(root, output)
            self.assertEqual(summary['policy_status'], 'different')
            self.assertEqual((root/'policy.pt').read_bytes(), old)
            model = Predictor.from_checkpoint(output)
            self.assertEqual(model.purpose, 'smoke')
            self.assertFalse(model.trained)
            self.assertEqual(model.net.metadata['updates'], 1)
            (root/'policy.pt').write_bytes(b'broken')
            self.assertEqual(inspect_checkpoint(root)['policy_status'], 'invalid')
            # A matching digest alone cannot bless the wrong committed iteration count.
            logs.emit(event='ppo', update=2, games=2, decisions=3, steps=10)
            original.save(root, logs)
            with self.assertRaisesRegex(ValueError, '进度'):
                inspect_checkpoint(root)

    def test_restore_refuses_damaged_policy_or_history_before_any_rollout(self):
        from contextlib import redirect_stdout
        import io
        from pvp.rl.runtime import Learner, Metrics, config, configure, read_state
        from pvp.rl.train import DEFAULTS
        configure('cpu', 1, DEFAULTS['seed'])
        settings = config(DEFAULTS, dict(purpose='quick'))
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            root = Path(tmp)
            metrics = Metrics(root)
            metrics.emit(event='test')
            Learner(settings).save(root, metrics)
            for section in ('model', 'history'):
                state = read_state(root/'state.pt')
                weights = state['model'] if section == 'model' else state['history'][0]['weights']
                weights['species.weight'][0, 0] = float('nan')
                with self.subTest(section=section), self.assertRaisesRegex(ValueError, '权重'):
                    Learner(settings, state=state)

    def test_dry_run_verifies_sources_and_never_writes_or_learns(self):
        from contextlib import redirect_stdout
        import io
        from unittest.mock import patch
        from pvp.rl.train import main
        stream = io.StringIO()
        with TemporaryDirectory() as tmp, redirect_stdout(stream):
            path = Path(tmp)/'absent'
            corpus = Path(tmp)/'data.jsonl'
            write_games(corpus, [synthetic_game('train'), synthetic_game('validation')])
            with patch('pvp.rl.optimize._update', side_effect=AssertionError('dry run')):
                result = main([str(path), '--dry-run', '--updates', '0',
                               '--demonstrations', str(corpus), '--purpose', 'quick'])
            self.assertEqual(result['updates'], 0)
            self.assertEqual(result['config']['provenance']['human_games'], 1)
            displayed = json.loads(stream.getvalue())['config']['provenance']
            self.assertNotIn('human_assignments', displayed)
            self.assertIn('human_assignments_sha256', displayed)
            self.assertNotIn('test-game-', stream.getvalue())
            self.assertNotIn('test-source-', stream.getvalue())
            self.assertFalse(path.exists())
            with self.assertRaises(ValueError):
                main([str(path), '--dry-run', '--updates', '1', '--lr', 'nan'])

    def test_checkpoint_resumes_rng_and_rejects_reconfigured_run(self):
        from contextlib import redirect_stdout
        import io
        import torch
        from pvp.rl.runtime import Learner, Metrics, config, configure, read_state
        from pvp.rl.train import DEFAULTS, main
        hp = dict(DEFAULTS, seed=13, episodes=2)
        configure('cpu', 1, hp['seed'])
        settings = config(hp, dict(purpose='quick'))
        before = Learner(settings)
        before.history.record(0, [1, 0, -1])
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            folder = Path(tmp)
            log = Metrics(folder)
            log.emit(event='init', config=settings)
            before.save(folder, log)
            sample = before.rng.getrandbits(64), torch.rand(4)
            state = read_state(folder/'state.pt')
            after = Learner(settings, state=state)
            self.assertEqual(after.rng.getrandbits(64), sample[0])
            self.assertTrue(torch.equal(torch.rand(4), sample[1]))
            self.assertEqual(before.history.table(), after.history.table())
            args = [tmp, '--resume', '--dry-run', '--updates', '1']
            self.assertEqual(main(args)['config'], settings)
            for flag, value in (('--lr', '.7'), ('--seed', '5'), ('--purpose', 'training')):
                with self.assertRaises(ValueError):
                    main(args + [flag, value])

    def test_smoke_or_quick_checkpoint_never_becomes_a_trained_model(self):
        from pvp.rl.inference import Predictor
        from pvp.rl.model import Policy, export
        from pvp.rl.train import main
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'fixture.pt'
            net = Policy()
            for purpose in ('quick', 'smoke', 'untrained'):
                export(path, net, updates=1, provenance=dict(purpose=purpose), overwrite=True)
                predictor = Predictor.from_checkpoint(path)
                self.assertEqual(predictor.purpose, purpose)
                self.assertFalse(predictor.trained)
                with self.assertRaises(ValueError):
                    main([tmp, '--dry-run', '--updates', '1', '--initial', str(path)])


@unittest.skipUnless(NUMPY, '可选的 NumPy 观测环境')
class Evaluation(unittest.TestCase):
    def test_paired_scores_include_draws_and_resample_whole_pairs(self):
        from pvp.rl.eval import schedule, summarize
        self.assertEqual(schedule(123, 2), [(123, 0), (123, 1), (124, 0), (124, 1)])
        result = summarize([1, 1, 0, -1])
        self.assertEqual((result['wins'], result['draws'], result['losses']), (2, 1, 1))
        self.assertEqual(result['score'], .625)
        self.assertEqual(result['win_rate'], .5)
        self.assertEqual(result['seat_scores'], [.75, .5])
        self.assertEqual(result['pairs'], 2)
        self.assertEqual(summarize([1, -1] * 20)['score_ci95'], [.5, .5])
        self.assertIsNone(summarize([1, -1])['score_ci95'])
        for invalid in ([1, 0, 1], [1, -2], [], [True, False]):
            with self.assertRaises(ValueError):
                summarize(invalid)

    def test_diagnostic_and_temperature_fitting_cannot_use_test(self):
        from contextlib import redirect_stderr
        import io
        from pvp.rl.eval import arguments
        for extra in (['--split', 'test', '--fit-temperature', 'x.json'],
                      ['--diagnostic', '--split', 'test'],
                      ['--diagnostic', '--fit-temperature', 'x.json']):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                arguments(['policy.pt', *extra])


@unittest.skipUnless(TORCH, '可选的 PyTorch 训练环境')
class HeldoutIntegration(unittest.TestCase):
    def test_separate_corpus_cannot_reuse_a_source_or_game_id_after_warm_start(self):
        from contextlib import redirect_stdout
        import io
        from pvp.rl.eval import human_agreement
        from pvp.rl.model import Policy, export, load_policy
        from pvp.rl.train import main
        first = dict(synthetic_game(), source_id='Anon_A', game_id='private-key')
        valid = synthetic_game('validation')
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            folder = Path(tmp)
            initial, corpus = folder/'model.pt', folder/'games.jsonl'
            args = [str(folder/'never-created'), '--dry-run', '--updates', '0',
                    '--purpose', 'quick', '--demonstrations', str(corpus)]
            write_games(corpus, [first])
            origin = main(args)['config']['provenance']
            export(initial, Policy(), updates=0, provenance=origin)
            onward = main([args[0], '--dry-run', '--updates', '1', '--purpose', 'quick',
                           '--initial', str(initial)])
            self.assertEqual(onward['config']['provenance']['human_assignments'],
                             origin['human_assignments'])
            later = dict(synthetic_game(seed=3), source_id='ANON_A')
            write_games(corpus, [later])
            continued = main([*args, '--initial', str(initial)])['config']['provenance']
            second = folder/'second.pt'
            export(second, Policy(), updates=0, provenance=continued)
            for invalid in (dict(valid, source_id='anon_a'), dict(valid, game_id='PRIVATE-KEY')):
                write_games(corpus, [invalid])
                for path in (initial, second):
                    with self.assertRaisesRegex(ValueError, '跨分组'):
                        human_agreement(corpus, load_policy(path), 'validation', 'cpu')
            write_games(corpus, [synthetic_game(seed=4), dict(valid, source_id='anon_a')])
            with self.assertRaisesRegex(ValueError, '跨分组'):
                main([*args, '--initial', str(second)])
            write_games(corpus, [valid])
            self.assertEqual(human_agreement(corpus, load_policy(second), 'validation', 'cpu')['games'], 1)
            self.assertFalse((folder/'never-created').exists())

    def test_legacy_weights_keep_inference_but_require_verifiable_human_provenance(self):
        import torch
        from pvp.rl.artifacts import file_hash
        from pvp.rl.eval import human_agreement
        from pvp.rl.inference import Predictor
        from pvp.rl.model import Policy, export
        torch.set_num_threads(1)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            path, original, other = folder/'old.pt', folder/'all.jsonl', folder/'heldout.jsonl'
            valid = synthetic_game('validation')
            write_games(original, [synthetic_game(), valid])
            write_games(other, [valid])
            for origin in (dict(purpose='quick'), dict(purpose='quick',
                                                       demonstrations_sha256=file_hash(original))):
                export(path, Policy(), updates=0, imitation_epochs=1, provenance=origin, overwrite=True)
                predictor = Predictor.from_checkpoint(path)
                self.assertIsNone(predictor.predict(dict(turn=1, me=dict(uid=4950),
                                                          enemy=dict(uid=4422))).probabilities)
                with self.assertRaisesRegex(ValueError, '旧权重'):
                    human_agreement(other, predictor.net, 'validation', 'cpu')
                if 'demonstrations_sha256' in origin:
                    checked = human_agreement(original, predictor.net, 'validation', 'cpu')
                    self.assertEqual(checked['games'], 1)

    def test_diagnostic_predictions_are_paired_and_demo_replays_the_same_second_seat(self):
        from contextlib import redirect_stdout
        import io
        import torch
        from pvp.rl.demo import main as replay
        from pvp.rl.eval import main as evaluate
        from pvp.rl.model import Policy, export
        torch.manual_seed(47)
        torch.set_num_threads(1)
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            root = Path(folder)
            model = root/'quick.pt'
            report = root/'eval.json'
            corpus = root/'human.jsonl'
            game = root/'replay.json'
            export(model, Policy(), updates=0, provenance=dict(purpose='quick'))
            write_games(corpus, [synthetic_game('validation'), synthetic_game('train')])
            options = ['--seed', '2901', '--against', 'damage', '--inventory', 'practice']
            with self.assertRaises(ValueError):
                evaluate([str(model), '--split', 'test', '--pairs', '1', *options])
            result = evaluate([str(model), '--pairs', '1', '--diagnostic', '--output', str(report),
                               '--demonstrations', str(corpus), *options])
            self.assertEqual(result, json.loads(report.read_text('utf8')))
            self.assertTrue(result['diagnostic'])
            self.assertEqual(result['human']['games'], 1)
            metrics = result['results']['damage']
            self.assertEqual(metrics['pairs'], 1)
            self.assertEqual(len(metrics['outcomes']), 2)
            self.assertEqual(metrics['forecast']['bars']['observations'],
                             metrics['forecast']['full']['observations'])
            info = replay([str(model), str(game), '--side', '1', '--diagnostic', *options])
            self.assertEqual(info, json.loads(game.with_suffix('.moves.json').read_text('utf8')))
            verified = Match.replay(json.loads(game.read_text('utf8')))
            self.assertTrue(verified.battle.done)
            self.assertEqual(len(info['decisions']), len(verified.steps))
            score = 0 if verified.battle.winner is None else 1 if verified.battle.winner == 1 else -1
            self.assertEqual(score, metrics['outcomes'][1])
            for decision, step in zip(info['decisions'], verified.steps, strict=True):
                self.assertEqual(decision['candidates'][0]['command'], step['commands'][1])
                self.assertAlmostEqual(sum(o['probability'] for o in decision['candidates']),
                                       1., places=5)
                self.assertAlmostEqual(sum(decision[k] for k in ('win', 'loss', 'draw')), 1., places=5)

    def test_bar_only_prediction_has_independent_temperature_and_never_selects_an_action(self):
        from pvp.rl.artifacts import write_json
        from pvp.rl.calibration import calibration_record
        from pvp.rl.env import Arena
        from pvp.rl.inference import Predictor
        from pvp.rl.model import Policy, export
        examples = [([[1., 0., 2.]], -1), ([[0., 1., 2.]], 1)]
        bars = [([[3., 0., 2.]], -1), ([[0., 1., 4.]], 1)]
        with TemporaryDirectory() as tmp:
            model, settings = Path(tmp)/'quick.pt', Path(tmp)/'temperature.json'
            export(model, Policy(), updates=0, provenance=dict(purpose='quick'))
            data = calibration_record(model, examples, bars=bars, split='validation',
                                      seed=1, against='balanced', inventory='none')
            self.assertNotAlmostEqual(data['temperature'], data['bars']['temperature'])
            write_json(settings, data)
            net = Predictor.from_checkpoint(model, calibration=settings, view='bars')
            self.assertEqual(net.temperature, data['bars']['temperature'])
            self.assertIsNone(net.predict(Arena(13).reset()[0]).probabilities)


@unittest.skipUnless(NUMPY, '可选的 NumPy 观测环境')
class Diagnostics(unittest.TestCase):
    def test_reports_never_gain_labels_and_reject_private_or_future_fields(self):
        from pvp.rl.diagnose import visible_inputs
        row = dict(turn=4, me=dict(uid=4950), enemy=dict(uid=4422, pct=90.))
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'visible.jsonl'
            write_games(path, [row, dict(row, me=dict(uid=4950, hp=500, max=900))])
            inputs = visible_inputs(path)
            self.assertEqual(inputs['observations'], 2)
            self.assertEqual(inputs['missing']['own_hp']['fraction'], .5)
            self.assertEqual(inputs['missing']['foe_hp']['count'], 0)
            self.assertEqual(inputs['missing']['mask']['count'], 2)
            self.assertNotIn('actions', inputs)
            for extra in (dict(winner=0), dict(enemy=dict(uid=4422, hp=50)),
                          dict(action=0), dict(source_id='private')):
                write_games(path, [row, dict(row, **extra)])
                with self.assertRaisesRegex(ValueError, '第 2 行'):
                    visible_inputs(path)
            for invalid in ('', '{"turn":2,"turn":3}', 'null', '{'):
                path.write_text(invalid, encoding='utf8')
                with self.assertRaises(ValueError):
                    visible_inputs(path)

    def test_only_confirmed_train_perspectives_are_counted(self):
        from pvp.rl.diagnose import human_inputs
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'human.jsonl'
            left = dict(synthetic_game(), sides=[0])
            both = synthetic_game(seed=3)
            heldout = synthetic_game('validation')
            write_games(path, [left, both, heldout])
            result = human_inputs(path)
            self.assertEqual(result['games'], 2)
            self.assertEqual(result['two_human_games'], 1)
            self.assertEqual(result['perspectives_by_side'], [2, 1])
            self.assertEqual(result['sources'], 1)
            self.assertNotIn(left['source_id'], json.dumps(result))
            self.assertNotIn(left['game_id'], json.dumps(result))
            n = len(left['steps']) + 2 * len(both['steps'])
            self.assertEqual(result['inputs']['observations'], n)
            self.assertEqual(sum(result['inputs']['actions'].values()), n)
            write_games(path, [heldout])
            with self.assertRaisesRegex(ValueError, 'train'):
                human_inputs(path)
            write_games(path, [left, dict(heldout, confirmed=False)])
            with self.assertRaises(ValueError):
                human_inputs(path)

    @unittest.skipUnless(TORCH, '可选的 PyTorch 训练环境')
    def test_diagnosis_never_optimizes_or_writes_weights(self):
        from contextlib import redirect_stdout
        import io
        from unittest.mock import patch
        from pvp.rl.diagnose import main
        with TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()):
            output = Path(tmp)/'report.json'
            with patch('torch.optim.AdamW', side_effect=AssertionError('optimizer')), \
                    patch('torch.Tensor.backward', side_effect=AssertionError('gradient')):
                result = main(['--pairs', '2', '--batch', '1', '--iterations', '2',
                               '--inventory', 'practice', '--output', str(output)])
            self.assertEqual(result, json.loads(output.read_text(encoding='utf8')))
            self.assertEqual(list(Path(tmp).iterdir()), [output])
            self.assertEqual(result['optimizer_steps'], 0)
            self.assertTrue(result['parameters_unchanged'])
            self.assertIsNone(result['human'])
            self.assertIsNone(result['reports'])
            self.assertEqual(result['simulation']['games_by_side'], [2, 2])
            self.assertEqual(sum(result['sampling']['species_slots'].values()), 24)
            self.assertEqual(result['sampling']['matched_openings'], 2)
            full, bars = (result['simulation'][k] for k in ('full', 'bars'))
            n = full['observations']
            self.assertGreater(n, 0)
            self.assertEqual(n, sum(full['actions'].values()))
            self.assertEqual(full['missing']['mask']['count'], 0)
            self.assertEqual(bars['observations'], n)
            self.assertEqual(bars['missing']['mask']['count'], n)
            self.assertEqual(bars['missing']['inventory']['count'], n)
            self.assertEqual(full['missing']['inventory']['count'], 0)
            self.assertEqual(full['forced'] + full['voluntary'], n)
            self.assertGreater(result['throughput']['steps_per_second'], 0.)
            self.assertGreater(result['latency_ms']['bars']['p95'], 0.)
            self.assertNotIn('win_rate', result['simulation'])


@unittest.skipUnless(TORCH, '可选的 PyTorch 训练环境')
class Reproducibility(unittest.TestCase):
    def test_restoring_then_resampling_in_two_workers_replays_the_local_batch_without_optimization(self):
        from contextlib import redirect_stdout
        import io
        from unittest.mock import patch
        import torch
        from pvp.rl.runtime import Learner, Metrics, config, configure, read_state
        from pvp.rl.train import DEFAULTS, _iteration
        from pvp.rl.vector import Vector

        hp = dict(DEFAULTS, seed=2, episodes=2, batch=2, epochs=1, snapshot=1)
        configure('cpu', 1, hp['seed'])
        settings = config(hp, dict(purpose='quick'))
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            path = Path(folder)
            log = Metrics(path)
            learner = Learner(settings)
            log.emit(event='fixture')
            learner.save(path, log)
            with patch('pvp.rl.optimize._update', return_value=torch.tensor(0.)) as disabled:
                with Vector(1) as local:
                    a = _iteration(learner, local, hp)
                restored = Learner(settings, state=read_state(path/'state.pt'))
                with Vector(2) as workers:
                    b = _iteration(restored, workers, hp)
                self.assertEqual(disabled.call_count, 2)
            self.assertEqual(a['opponent'], 'snapshot-0')
            for result in (a, b):
                self.assertEqual(sum(result['action_counts']), result['decisions'])
                self.assertEqual(result['actor_steps'] + result['forced_steps'], result['decisions'])
                self.assertEqual(result['history'][0]['games'], 2)
                result.pop('sampling_steps_per_second')
                result.pop('seconds')
            self.assertEqual(a, b)
