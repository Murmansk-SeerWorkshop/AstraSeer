"""The counterfactuals must not turn their own assumptions into observations."""
from copy import deepcopy
from unittest import TestCase

from tools import audit_field as field
from tools import field_timing as timing


class FieldTiming(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.op, cls.rows = field.observations()
        cls.groups = field.panel_groups()
        cls.study = timing.study(cls.op, cls.rows, cls.groups)

    def test_partial_renewals_do_not_explain_the_hit(self):
        variants = self.study['starfire']
        for case in ('normal', 'omit_second', 'omit_third'):
            self.assertTrue(variants[case]['active'])
            self.assertEqual(variants[case]['red'], 0)
        once = variants['no_refresh']
        self.assertFalse(once['active'])
        self.assertGreater(once['red'], 0)
        self.assertEqual([x['extended'] for x in once['applications']], [True, False, False])
        self.assertEqual([x['stop'] for x in variants['normal']['applications']], [4, 5, 6])
        self.assertEqual(once['red'], variants['omit_both']['red'])

    def test_invalidation_has_no_red_damage_and_can_purge_unlike_suppression(self):
        v = self.study['starfire']
        self.assertEqual(v['whole_invalid']['red'], 0)
        self.assertTrue(v['whole_invalid']['invalid'])
        self.assertTrue(v['whole_invalid']['lost_starfire'])
        self.assertFalse(v['normal']['invalid'])
        self.assertFalse(v['normal']['lost_starfire'])
        self.assertTrue(v['only_mute']['muted'])
        self.assertFalse(v['only_mute']['lost_starfire'])
        self.assertEqual(v['only_mute']['red'], v['no_refresh']['red'])
        self.assertNotEqual(v['only_mute']['end_hp'], v['no_refresh']['end_hp'])

    def test_formula_scans_each_panel_and_roll_not_just_selected_seeds(self):
        scan = self.study['red']
        self.assertEqual((len(scan['panels']), scan['cases']), (12, 12 * 39))
        self.assertEqual(scan['variants']['plain']['range'], [208, 284])
        self.assertEqual(scan['variants']['plain']['matches'], 0)
        self.assertGreater(scan['variants']['subtract_floor']['matches'], 0)
        self.assertEqual(scan['variants']['floor_final']['matches'], 0)
        self.assertEqual(scan['observed'], 204)
        self.assertFalse(scan['variants']['plain']['possible'])

    def test_five_pp_slots_as_a_vector_and_cost_timing_equivalence(self):
        report = self.study['pp']
        plausible = [r for r in report['joint'] if r['compatible']]
        self.assertEqual({r['mode'] for r in plausible}, {'refund_first', 'protect_cost'})
        self.assertTrue(all(r['cost'] == 1 and r['refund_turn5'] for r in plausible))
        self.assertEqual({r['refund_turn1'] for r in plausible}, {True, False})
        self.assertEqual({r['start'] for r in report['counterexamples']}, {1, 2, 3, 4, 5})
        for row in report['counterexamples']:
            self.assertEqual(row['protect_cost'], row['refund_first'])
            self.assertEqual(row['refund_first'] == row['spend_first'], row['start'] <= 3)

    def test_two_zeroes_have_distinct_causes_and_different_late_ticks(self):
        a, b = (self.study['late'][s] for s in ('on_use', 'on_valid'))
        self.assertTrue(a['rain']['invalid'] and b['rain']['invalid'])
        self.assertTrue(a['rain']['extended'])
        self.assertFalse(b['rain']['extended'])
        self.assertEqual((a['red'], b['red']), (0, 0))
        self.assertEqual((a['reason'], b['reason']), ('星火抑制', '转化为恢复'))
        self.assertTrue(a['conversion'] and b['conversion'])
        self.assertIsNone(a['tick'])
        self.assertEqual(b['tick'], dict(raw=119, loss=77))
        self.assertEqual((a['final'], b['final']), (957, 880))
        self.assertNotEqual(b['foe'], self.rows[7]['after']['foe_pct'])
        self.assertEqual(self.study['rounding'], {
            'wave': dict(raw=319, resist=35, floor_final=207, subtract_floor=208),
            'silence': dict(raw=119, resist=35, floor_final=77, subtract_floor=78)})

    def test_partial_data_never_changes_an_independent_trial(self):
        rows = deepcopy(self.rows)
        rows[3]['foe_hit']['damage'] = 175
        rows[4]['after']['pp']['29467'] = 3
        modified = timing.study(self.op, rows, self.groups)
        self.assertEqual(self.study['starfire'], modified['starfire'])
        self.assertEqual(self.study['red']['panels'], modified['red']['panels'])
        self.assertFalse(any(x['compatible'] for x in modified['pp']['joint']))
        self.assertEqual(self.rows[4]['after']['pp']['29467'], 4)

    def test_probe_has_no_global_state_or_replay_effect(self):
        left, right = field.member(self.groups[2824], 957), field.member(self.groups[2469], 1100)
        baseline = field.replay(field.scenario(left, right, 1), self.rows, anchor=True)
        timing.study(self.op, self.rows, self.groups)
        after = field.replay(field.scenario(left, right, 1), self.rows, anchor=True)
        self.assertEqual(baseline, after)
        self.assertEqual(self.study['starfire']['normal']['end_hp'], baseline['turns'][3]['after']['active'])
