"""Source-only tests for the offline training data, independent of battle rules."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
import subprocess
import sys
import unittest

import training


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'training/data'


class TrainingCommand(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, '-X', 'utf8', '-B', '-m', 'training', *args],
            cwd=ROOT, capture_output=True, encoding='utf-8',
        )

    def test_list_accounts_for_all_120_species_without_opt_in(self):
        result = self.run_cli('--coverage')
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)
        self.assertEqual(len(rows), 120)
        self.assertEqual(sum(row['groups'] for row in rows), 238)
        self.assertEqual(sum(row['groups'] > 0 for row in rows), 97)
        self.assertEqual(sum(row['groups'] > 1 for row in rows), 77)
        self.assertEqual(sum(row['groups'] == 0 for row in rows), 23)

    def test_command_preserves_a_whole_build_in_team_order(self):
        result = self.run_cli('--seed', '13', '4950', '3056')
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)
        self.assertEqual([row['sprite_id'] for row in rows], [4950, 3056])
        gaia = rows[1]
        self.assertEqual(gaia['reference_share_id'], 2183)
        self.assertEqual(gaia['talent'], 0)
        self.assertEqual(gaia['base_snapshot']['hp'], 932)
        self.assertEqual([v['id'] for v in gaia['marks']], [42399, 42390, 42399])
        self.assertEqual(gaia['damage_reduction_pp'], dict(critical=5, fixed=35, percent=35))
        self.assertEqual([x['estimated_percent'] for x in gaia['resistance']],
                         [55, 18, 10, 10, 10, 10])

    def test_missing_build_has_no_partial_cli_output(self):
        result = self.run_cli('--seed', '13', '4950', '2724')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')
        self.assertIn('幻影蝶', result.stderr)

    def test_standard_scope_and_review_pool_require_explicit_switches(self):
        result = self.run_cli('--standard-only', '--review', '--coverage')
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)
        self.assertEqual((len(rows), sum(r['groups'] for r in rows)), (24, 58))
        self.assertTrue(all(row['standard'] and row['groups'] for row in rows))

    def test_import_and_sample_without_any_game_modules(self):
        code = ("import sys, training; training.Sampler(7).sample(4950); "
                "print([m for m in ('pvp', 'liveboard', 'legacy', 'start') if m in sys.modules])")
        run = subprocess.run([sys.executable, '-B', '-S', '-c', code], cwd=ROOT,
                             capture_output=True, encoding='utf-8')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), '[]')


class TrainingData(unittest.TestCase):
    def test_original_snapshot_and_supplemental_share_selection(self):
        # Normalize CRLF on Windows before comparing the approved export.
        raw = (DATA / 'core.jsonl').read_text(encoding='utf-8')
        self.assertEqual(hashlib.sha256(raw.encode()).hexdigest(),
                         '9ec8a95bd3c9ea5ddf24d3924ef8b64a2d8f3c9c341f2e3aced61f8081ba464f')
        rows = (DATA / 'review.jsonl').read_text(encoding='utf-8').splitlines()
        self.assertCountEqual([r['reference_share_id'] for r in map(json.loads, rows)],
                              [1647, 841, 1658, 1672, 1693, 1704, 1748, 801, 1852, 1404, 758,
                               2043, 666, 2177, 2169, 2446, 2324, 1162, 2396, 1667])

    def test_all_records_have_complete_stats_and_no_duplicate_or_inflated_weights(self):
        effects = json.loads((DATA / 'abnormal.json').read_text(encoding='utf-8'))
        rows = [json.loads(s) for file in ('core.jsonl', 'review.jsonl')
                for s in (DATA / file).read_text(encoding='utf-8').splitlines()]
        sizes = Counter(r['sprite_id'] for r in rows)
        self.assertEqual(len({r['group_id'] for r in rows}), len(rows))
        self.assertEqual(len(sizes), 110)
        shares = [sid for r in rows for sid in r['linked_share_ids']]
        self.assertEqual(len(set(shares)), len(shares))
        stats = {'hp', 'attack', 'defense', 'specialAttack', 'specialDefense', 'speed'}
        slots = {(kind, i) for kind in ('control', 'weaken') for i in range(3)}
        for row in rows:
            with self.subTest(share=row['reference_share_id']):
                self.assertEqual(row['source'], 'game_bag_share')
                self.assertIn(row['reference_share_id'], row['linked_share_ids'])
                self.assertEqual(row['within_species_tier_weight'], 1 / sizes[row['sprite_id']])
                self.assertEqual(set(row['base_snapshot']), stats)
                self.assertTrue(all(v > 0 for v in row['base_snapshot'].values()))
                self.assertEqual(set(row['ev']), stats)
                self.assertEqual(sum(row['ev'].values()), 510)
                self.assertEqual(len(row['marks']), 3)
                self.assertEqual(set(row['damage_reduction_pp']), {'critical', 'fixed', 'percent'})
                self.assertEqual({(v['type'], v['slot']) for v in row['resistance']}, slots)
                self.assertEqual(len(row['resistance']), 6)
                self.assertEqual(len({v['effect_id'] for v in row['resistance']}), 6)
                for v in row['resistance']:
                    self.assertEqual(effects[str(v['effect_id'])],
                                     {'name': v['name'], 'category': v['type']})
                self.assertEqual(row['included_global_bonus_pp'],
                                 5 if row['inferred_green_cost'] == 200 else 0)


class WholeBuilds(unittest.TestCase):
    def test_unsafe_string_flags_cannot_silently_enable_review_or_disable_scope(self):
        for options in ({'review': 'false'}, {'standard_only': None}):
            with self.subTest(**options), self.assertRaises(TypeError):
                training.Sampler(7, **options)

    def test_every_sample_matches_its_original_record_and_all_groups_are_reachable(self):
        rows = (DATA / 'core.jsonl').read_text(encoding='utf-8').splitlines()
        reference = {r['group_id']: r for r in map(json.loads, rows)}
        sampler = training.Sampler(873)
        seen = set()
        for row in sampler.coverage():
            uid = row['sprite_id']
            if not row['groups']:
                with self.assertRaises(training.MissingBuild):
                    sampler.sample(uid)
                continue
            species = set()
            for _ in range(120):
                build = sampler.sample(uid)
                self.assertEqual(build.pop('tier'), 'core')
                self.assertEqual(build['sprite_id'], uid)
                self.assertEqual(build, reference[build['group_id']])
                species.add(build['group_id'])
            self.assertEqual(len(species), row['groups'])
            seen.update(species)
        self.assertEqual(len(seen), 238)

    def test_independent_seeds_and_team_draws_do_not_share_mutable_fields(self):
        before = random.getstate()
        a, b = training.Sampler(91), training.Sampler(91)
        ids = [4950, 3056, 4766, 3711, 4500, 4946]
        team = a.sample_team(ids)
        self.assertEqual(team, [b.sample(i) for i in ids])
        team[1]['base_snapshot']['hp'] = 0
        team[1]['resistance'][0]['estimated_percent'] = 0
        team[1]['marks'].clear()
        again = a.sample(3056)
        self.assertEqual(again['base_snapshot']['hp'], 932)
        self.assertEqual(again['resistance'][0]['estimated_percent'], 55)
        self.assertEqual(len(again['marks']), 3)
        self.assertEqual(random.getstate(), before)

    def test_failure_does_not_advance_rng_or_substitute_a_different_form(self):
        a, b = training.Sampler(26), training.Sampler(26)
        for ids in ([], [3056] * 7, [4950, 3512], [4950, 4502], [4950, 999999],
                    [4950.0], [True], ['4950']):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                a.sample_team(ids)
        self.assertEqual(a.sample_team([4950, 3311, 13311]),
                         b.sample_team([4950, 3311, 13311]))

    def test_equal_probability_per_group_not_per_share_or_per_species(self):
        rng = training.Sampler(714)
        counts = Counter(rng.sample(4946)['group_id'] for _ in range(6000))
        self.assertEqual(len(counts), 6)
        self.assertTrue(all(850 < n < 1150 for n in counts.values()), counts)

    def test_review_never_reweights_or_replaces_core(self):
        original = training.Sampler(15)
        review = training.Sampler(15, review=True)
        ids = [r['sprite_id'] for r in original.coverage() if r['groups']]
        for uid in ids * 3:
            self.assertEqual(original.sample(uid), review.sample(uid))
        status = review.coverage()
        self.assertEqual(sum(row['groups'] for row in status), 258)
        self.assertEqual(sum(row['groups'] > 0 for row in status), 110)
        self.assertEqual(Counter(r['tier'] for r in status),
                         {'core': 97, 'hp_review': 8, 'special_review': 2, 'title_review': 2,
                          'custom_review': 1, None: 10})
        self.assertEqual({row['sprite_id'] for row in status if not row['groups']},
                         {4648, 4902, 4377, 3022, 4502, 3437, 4636, 4344, 2724, 3389})
        with self.assertRaises(training.MissingBuild):
            review.sample(2724)

    def test_only_targeted_review_groups_and_no_implicit_hp_or_soul_adjustment(self):
        sampler = training.Sampler(9, review=True)
        sample = sampler.sample(3512)
        self.assertEqual((sample['tier'], sample['reference_share_id']), ('hp_review', 1693))
        self.assertEqual(sample['sprite_name'], '帝皇之御')
        self.assertEqual(sample['base_snapshot']['hp'], 623)
        self.assertEqual(sampler.sample(3414)['tier'], 'title_review')
        self.assertEqual(sampler.sample(3637)['damage_reduction_pp']['critical'], 5)
        unit = sampler.sample(4661)
        self.assertEqual(unit['tier'], 'special_review')
        self.assertEqual(unit['base_snapshot']['hp'], 750)
        self.assertEqual(unit['base_snapshot']['speed'], 98)
        draws = [sampler.sample(4510) for _ in range(40)]
        self.assertEqual({r['reference_share_id'] for r in draws}, {2446, 2324, 1162})
        self.assertTrue(all(r['base_snapshot']['defense'] < 300 for r in draws))

    def test_custom_base_stats_are_review_only_and_use_the_original_panel(self):
        with self.assertRaises(training.MissingBuild):
            training.Sampler(5).sample(3378)
        row = training.Sampler(5, review=True).sample(3378)
        self.assertEqual((row['tier'], row['reference_share_id']), ('custom_review', 1667))
        self.assertEqual(row['base_snapshot'], dict(hp=936, attack=228, defense=387,
                                                    specialAttack=682, specialDefense=375, speed=436))
        self.assertEqual(training.resistance_percentages(row)['麻痹'], 15)

    def test_standard_scope_never_accepts_trial_sprites(self):
        sampler = training.Sampler(5, standard_only=True)
        self.assertEqual(sum(r['groups'] for r in sampler.coverage()), 53)
        for review in (False, True):
            restricted = training.Sampler(5, review=review, standard_only=True)
            with self.assertRaises(ValueError):
                restricted.sample(13311)
            with self.assertRaises(ValueError):
                restricted.sample(3512)

    def test_unbound_resistance_gets_only_the_global_bonus_once(self):
        full = training.Sampler(2).sample(3056)
        values = training.resistance_percentages(full)
        self.assertEqual(len(values), 29)
        self.assertEqual((values['睡眠'], values['疲惫'], values['狂信']), (55, 18, 5))
        self.assertNotIn('固定', values)
        partial = training.Sampler(2).sample(4288)
        self.assertEqual(partial['included_global_bonus_pp'], 0)
        self.assertEqual(training.resistance_percentages(partial)['狂信'], 0)
