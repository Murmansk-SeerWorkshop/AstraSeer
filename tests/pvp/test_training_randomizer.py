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

    def test_review_cli_can_exclude_synthetic_builds_for_a_bag_only_run(self):
        mixed = self.run_cli('--review', '--seed', '42', '3022', '4648')
        self.assertEqual(mixed.returncode, 0, mixed.stderr)
        self.assertEqual([r['source'] for r in json.loads(mixed.stdout)],
                         ['training_template', 'game_bag_share'])
        bags = self.run_cli('--review', '--no-templates', '4648', '3022')
        self.assertNotEqual(bags.returncode, 0)
        self.assertEqual(bags.stdout, '')
        self.assertIn('王之哈莫', bags.stderr)

    def test_import_and_sample_without_any_game_modules(self):
        code = ("import sys, training; training.Sampler(7, review=True).sample_team([4950, 3022, 2724]); "
                "print([m for m in ('pvp', 'liveboard', 'legacy', 'start') if m in sys.modules])")
        run = subprocess.run([sys.executable, '-B', '-S', '-c', code], cwd=ROOT,
                             capture_output=True, encoding='utf-8')
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.strip(), '[]')

    def test_evidence_is_a_review_only_lookup_not_a_team_draw(self):
        self.assertNotEqual(self.run_cli('--evidence', '3022').returncode, 0)
        result = self.run_cli('--review', '--evidence', '3022', '4648')
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = json.loads(result.stdout)
        self.assertEqual([(r['sprite_id'], r['groups']) for r in rows], [(3022, 2), (4648, 1)])
        self.assertNotEqual(self.run_cli('--review', '--evidence', '--coverage').returncode, 0)
        self.assertNotEqual(self.run_cli('--standard-only', '--review', '--evidence', '3022').returncode, 0)


class TrainingData(unittest.TestCase):
    def test_original_snapshot_and_supplemental_share_selection(self):
        # Normalize CRLF on Windows before comparing the approved export.
        raw = (DATA / 'core.jsonl').read_text(encoding='utf-8')
        self.assertEqual(hashlib.sha256(raw.encode()).hexdigest(),
                         '9ec8a95bd3c9ea5ddf24d3924ef8b64a2d8f3c9c341f2e3aced61f8081ba464f')
        rows = (DATA / 'review.jsonl').read_text(encoding='utf-8').splitlines()
        self.assertCountEqual([r['reference_share_id'] for r in map(json.loads, rows)],
                              [1647, 841, 1658, 1672, 1693, 1704, 1748, 801, 1852, 1404, 758,
                               2043, 666, 2177, 2169, 2446, 2324, 1162, 2396, 1667, 532, 1294])

    def test_all_records_have_complete_stats_and_no_duplicate_or_inflated_weights(self):
        effects = json.loads((DATA / 'abnormal.json').read_text(encoding='utf-8'))
        rows = [json.loads(s) for file in ('core.jsonl', 'review.jsonl')
                for s in (DATA / file).read_text(encoding='utf-8').splitlines()]
        sizes = Counter(r['sprite_id'] for r in rows)
        self.assertEqual(len({r['group_id'] for r in rows}), len(rows))
        self.assertEqual(len(sizes), 112)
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
        for options in ({'review': 'false'}, {'standard_only': None}, {'templates': 'false'}):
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

    def test_bag_only_review_never_reweights_or_replaces_core(self):
        original = training.Sampler(15)
        review = training.Sampler(15, review=True, templates=False)
        ids = [r['sprite_id'] for r in original.coverage() if r['groups']]
        for uid in ids * 3:
            self.assertEqual(original.sample(uid), review.sample(uid))
        status = review.coverage()
        self.assertEqual(sum(row['groups'] for row in status), 260)
        self.assertEqual(sum(row['groups'] > 0 for row in status), 112)
        self.assertEqual(Counter(r['tier'] for r in status),
                         {'core': 97, 'hp_review': 8, 'special_review': 2, 'title_review': 2,
                          'custom_review': 1, 'gear_review': 1, 'hp_conflict_review': 1, None: 8})
        self.assertEqual({row['sprite_id'] for row in status if not row['groups']},
                         {4377, 3022, 4502, 3437, 4636, 4344, 2724, 3389})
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


class ReviewEvidence(unittest.TestCase):
    def test_incomplete_equipment_and_hp_discrepancy_preserve_the_bag_not_video_numbers(self):
        review = training.Sampler(33, review=True)
        for uid in (4648, 4902):
            with self.assertRaises(training.MissingBuild):
                training.Sampler(33).sample(uid)
        king, doctor = review.sample_team([4648, 4902])
        self.assertEqual((king['tier'], king['reference_share_id']), ('gear_review', 532))
        self.assertEqual(king['suit'], {'id': None, 'name': None})
        self.assertEqual(king['base_snapshot']['hp'], 684)
        self.assertEqual([m['id'] for m in king['marks']], [42387, 42387, 40997])
        self.assertEqual(training.resistance_percentages(king)['麻痹'], 55)
        self.assertEqual((doctor['tier'], doctor['reference_share_id']), ('hp_conflict_review', 1294))
        self.assertEqual(doctor['base_snapshot']['hp'], 740)
        self.assertIn('18', doctor['panel_verification'])
        self.assertEqual(training.resistance_percentages(doctor)['疲惫'], 55)

    def test_all_ten_gaps_have_independent_references_with_replay_locations(self):
        review = training.Sampler(13, review=True)
        evidence = review.evidence()
        self.assertEqual(len(evidence), 10)
        docs = {r['sprite_id']: r for r in evidence}
        roster = {r['sprite_id']: r for r in review.coverage()}
        self.assertEqual(set(docs), {4648, 4902, 4377, 3022, 4502, 3437, 4636, 4344, 2724, 3389})
        self.assertFalse(docs[2724]['resistance_applicable'])
        for uid, doc in docs.items():
            self.assertEqual(doc['sprite_name'], roster[uid]['sprite_name'])
            self.assertEqual(doc['groups'], roster[uid]['groups'])
            video = [r for r in doc['observations'] if r['source'] == 'bilibili']
            self.assertTrue(video, uid)
            for item in video:
                self.assertRegex(item['bvid'], r'^BV[A-Za-z0-9]{10}$')
                self.assertRegex(item['date'], r'^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
                self.assertTrue(item['seconds'] and min(item['seconds']) >= 0)
                self.assertNotIn('group_id', item['values'])
            candidates = [o for o in doc['observations'] if o['kind'] == 'candidate']
            if uid in (4648, 4902):
                draw = review.sample(uid)
                self.assertEqual(len(candidates), 1)
                self.assertEqual(candidates[0]['source'], 'seer_bag')
                self.assertEqual(candidates[0]['values']['group_id'], draw['group_id'])
                self.assertEqual(candidates[0]['share_id'], draw['reference_share_id'])
            else:
                self.assertFalse(candidates)
                self.assertEqual(review.sample(uid)['source'], 'training_template')
        self.assertEqual({row['sprite_id'] for row in docs.values()
                          if any(o['source'] == 'dafeiyu' for o in row['observations'])}, {4648})
        hp = {r['values']['max_hp'] for r in docs[4377]['observations'] if r['kind'] == 'pvp'}
        self.assertEqual(hp, {964, 978})

    def test_evidence_does_not_leak_into_other_pools_or_consume_random_state(self):
        with self.assertRaises(ValueError):
            training.Sampler().evidence()
        self.assertEqual(training.Sampler(review=True, standard_only=True).evidence(), [])
        a, b = training.Sampler(42, review=True), training.Sampler(42, review=True)
        a.evidence([3022])[0]['observations'].clear()
        self.assertTrue(a.evidence([3022])[0]['observations'])
        self.assertEqual(a.sample_team([4950, 4510, 4648]), b.sample_team([4950, 4510, 4648]))


class TrainingTemplates(unittest.TestCase):
    ids = {2724, 3022, 3389, 3437, 4344, 4377, 4502, 4636}

    def test_review_fills_only_the_eight_missing_species_and_keeps_all_bag_draws(self):
        sampler = training.Sampler(19, review=True)
        rows = sampler.coverage()
        self.assertEqual((len(rows), sum(r['groups'] for r in rows)), (120, 269))
        self.assertTrue(all(r['groups'] for r in rows))
        self.assertEqual({r['sprite_id'] for r in rows if r['tier'] == 'template_review'}, self.ids)
        observed = training.Sampler(19, review=True, templates=False)
        for row in rows:
            uid = row['sprite_id']
            if uid in self.ids:
                for restricted in (training.Sampler(), observed,
                                   training.Sampler(review=True, standard_only=True)):
                    with self.assertRaises(ValueError):
                        restricted.sample(uid)
            else:
                self.assertEqual(sampler.sample(uid), observed.sample(uid))

    def test_king_hamo_only_rolls_dual_defense_as_a_complete_pair(self):
        sampler = training.Sampler(438, review=True)
        draws = [sampler.sample(3022) for _ in range(64)]
        self.assertEqual({(r['nature'], r['ev']['defense'], r['ev']['specialDefense'],
                           r['ev']['hp']) for r in draws},
                         {('顽皮', 254, 252, 4), ('慎重', 252, 254, 4)})
        self.assertEqual(len({r['group_id'] for r in draws}), 2)
        for row in draws:
            self.assertEqual(row['sprite_name'], '王之哈莫')
            self.assertEqual(row['within_species_tier_weight'], 0.5)
            panel = row['base_snapshot']
            self.assertEqual(panel['defense'] > panel['specialDefense'], row['nature'] == '顽皮')
            self.assertGreater(min(panel['defense'], panel['specialDefense']), panel['attack'])

    def test_templates_are_whole_synthetic_builds_without_borrowing_share_ids(self):
        sampler = training.Sampler(1, review=True)
        stored = [json.loads(s) for s in (DATA / 'templates.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual(Counter(r['sprite_id'] for r in stored), Counter([*self.ids, 3022]))
        self.assertEqual(len({r['group_id'] for r in stored}), 9)
        reference = {r['group_id']: r for r in stored}
        draws = [sampler.sample(uid) for uid in sorted(self.ids) * 32]
        self.assertEqual({r['group_id'] for r in draws}, set(reference))
        for r in draws:
            self.assertEqual(r, reference[r['group_id']])
        for row in stored:
            with self.subTest(group=row['group_id']):
                self.assertEqual((row['source'], row['tier']), ('training_template', 'template_review'))
                self.assertIsNone(row['reference_share_id'])
                self.assertEqual(row['linked_share_ids'], [])
                self.assertEqual(len(row['marks']), 3)
                self.assertEqual(len(row['base_snapshot']), 6)
                self.assertTrue(all(v > 0 for v in row['base_snapshot'].values()))
                self.assertEqual(row['within_species_tier_weight'], 0.5 if row['sprite_id'] == 3022 else 1)
                self.assertEqual(sum(row['ev'].values()), 510)
                self.assertTrue(all(0 <= ev <= 255 for ev in row['ev'].values()))
                if row['sprite_id'] != 2724:
                    self.assertEqual(len({x['effect_id'] for x in row['resistance']}), 6)
                    self.assertEqual(sorted(x['estimated_percent'] for x in row['resistance']),
                                     [10, 10, 10, 10, 18, 55])
                    self.assertEqual(len(training.resistance_percentages(row)), 29)

    def test_butterfly_has_no_trainable_resistances_or_global_bonus(self):
        row = training.Sampler(2, review=True).sample(2724)
        self.assertFalse(row['resistance_applicable'])
        self.assertEqual(row['resistance'], [])
        self.assertEqual(row['included_global_bonus_pp'], 0)
        self.assertEqual(training.resistance_percentages(row), {})
        self.assertEqual(row['damage_reduction_pp'], dict(critical=0, fixed=0, percent=0))
