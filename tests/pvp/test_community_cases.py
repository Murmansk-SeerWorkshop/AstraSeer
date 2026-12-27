"""Player text can constrain a mechanism without supplying a replay."""
from copy import deepcopy
import json
from unittest import TestCase

from tools import check_community as community


class CommunityCases(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(community.DATA.read_text(encoding='utf8'))
        cls.report = community.check()
        cls.rows = cls.report['results']

    def test_distinct_sources_and_no_verified_replays(self):
        r = self.report
        self.assertEqual(json.loads(json.dumps(r)), r)
        self.assertEqual((r['sources'], r['cases'], r['insufficient_for_full_replay']), (7, 12, 12))
        self.assertEqual((r['full_replays'], r['policy']['actions_verified']), (0, 0))
        self.assertEqual(r['by_kind'], dict(player_report=8, author_rule=1, secondary_transcript=1, history_only=2))
        self.assertEqual(r['by_result'], dict(compatible=4, different=1, partial=5, history_only=2))
        self.assertEqual(self.rows.keys(), self.data['cases'].keys())
        self.assertNotIn('reported', self.data['cases']['drain_item'])
        self.assertNotIn('published_at', self.data['sources']['vine'])

    def test_reject_unsafe_reuse_and_missing_provenance(self):
        for key in ('training_allowed', 'formal_evaluation_allowed'):
            data = deepcopy(self.data)
            data['policy'][key] = True
            with self.assertRaises(ValueError):
                community.check(data)
        for group, name, field, value in [
                ('sources', 'hole', 'url', 'file:///record'),
                ('cases', 'cap', 'locator', ''), ('cases', 'gate_blocked', 'gaps', ''),
                ('cases', 'figure3', 'kind', 'player_report'), ('cases', 'old_clear', 'source', 'light'),
                ('cases', 'old_heal', 'kind', 'player_report'), ('cases', 'cap', 'training_allowed', True)]:
            with self.subTest(name=name, field=field), self.assertRaises(ValueError):
                data = deepcopy(self.data)
                data[group][name][field] = value
                community.check(data)

    def test_extra_action_with_and_without_synthetic_block(self):
        for name, blocked in [('gate_blocked', True), ('gate_active', False)]:
            row = self.rows[name]
            self.assertEqual((row['pool'], row['skill'], row['result']), ('standard', 25294, 'compatible'))
            self.assertEqual({(x['invalid'], x['took_effect'], x['pp']) for x in row['outcomes']},
                             {(blocked, not blocked, 4)})
            self.assertEqual({x['extra_action'] for x in row['outcomes']}, {True, False})

    def test_distinguish_regular_cast_cost_and_slot_clear(self):
        fresh, prior = self.rows['fresh_illusion'], self.rows['prior_illusion']
        self.assertEqual((fresh['pool'], fresh['reported_slots'], fresh['result']), ('standard', 0, 'different'))
        self.assertEqual((prior['pool'], prior['reported_slots'], prior['result']), ('trial', 2, 'compatible'))
        for row in (fresh, prior, fresh['control_one_turn_later']):
            self.assertTrue(row['removed'])
            self.assertEqual((row['cast_cost'], len(set(row['cleared']))), (1, 2))
        self.assertTrue(fresh['sure'])
        self.assertFalse(prior['sure'])
        self.assertIn(prior['breaker_skill'], prior['cleared'])

    def test_medicine_consumes_a_turn_and_is_not_a_skill(self):
        row = self.rows['drain_item']
        self.assertEqual((row['loss_on_item'], row['loss_on_skill'], row['turns_left']), (0, 800, [3, 2]))
        self.assertEqual(self.rows['both_items']['pp_from_zero_if_item_only'], {'300701': 3, '300750': 5})

    def test_pp_total_cannot_identify_remaining_moves(self):
        row = self.rows['tianzun']
        self.assertEqual(row['skills'], [26542, 32912, 26543, 32912])
        self.assertEqual((row['conditional_left'], row['allocations'], row['only_first']), (11, 531, 1))
        self.assertEqual(row['alternatives'], [[10, 1, 0, 0, 0], [11, 0, 0, 0, 0]])
        for remaining in row['alternatives']:
            self.assertEqual(sum(remaining), sum(row['full']) - 29)
            for n, cap, sid in zip(remaining, row['full'], row['default_slots']):
                self.assertLessEqual(n + row['skills'].count(sid), cap)

    def test_counterfactual_reports_do_not_set_local_outcomes(self):
        data = deepcopy(self.data)
        data['cases']['cap']['author_model']['stated_damage'] = 393
        data['cases']['fresh_illusion']['reported']['cleared_slots'] = 2
        data['cases']['figure3']['reported']['ratios'].reverse()
        data['cases']['tianzun']['author_tally']['total_pp_spent'] = 40
        rows = community.check(data)['results']
        self.assertEqual(rows['cap']['author_projection'], 392)
        self.assertEqual(rows['fresh_illusion']['result'], 'compatible')
        self.assertEqual(rows['fresh_illusion']['cleared'], self.rows['fresh_illusion']['cleared'])
        self.assertFalse(rows['figure3']['matches'])
        self.assertEqual(rows['tianzun']['allocations'], 1)

    def test_conditional_damage_and_native_matchups_only(self):
        cap = self.rows['cap']
        self.assertEqual((cap['author_caps'], cap['battle_caps'], cap['battle_bonus']), ([576, 519], [576, 518], 5))
        self.assertNotIn('damage', self.data['cases']['cap']['reported'])
        self.assertEqual((cap['author_projection'], cap['per_point_projection'], cap['stated_damage']), (392, 408, 392))
        self.assertEqual(self.rows['figure3']['native_ratios'], [1.25, .75])
        self.assertTrue(self.rows['figure3']['matches'])
        for name in ('cap', 'figure3'):
            self.assertEqual((self.rows[name]['pool'], self.rows[name]['result']), ('trial', 'partial'))

    def test_no_transfer_between_monica_forms(self):
        light = self.rows['blessing']
        self.assertEqual((light['soul'], light['entry_layers'], light['mixed']), (987, [4, 2], True))
        self.assertTrue(light['matches_reentry'])
        self.assertEqual(self.rows['old_clear'], dict(result='history_only', pet=3355, soul=672))
        self.assertTrue(self.rows['old_heal']['hypothetical_tie'])
        self.assertEqual(self.rows['old_heal']['result'], 'history_only')
