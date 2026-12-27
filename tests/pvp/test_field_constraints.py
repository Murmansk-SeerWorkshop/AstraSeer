"""Independent checks for one conditional field analysis. No battle fixtures."""
import json
from copy import deepcopy
from unittest import TestCase

from tools import field_constraints as fc


class FieldConstraints(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = fc.constraints()

    def test_same_four_hits_require_the_same_panel_pair(self):
        r = self.report
        self.assertEqual(json.loads(json.dumps(r)), r)
        self.assertEqual(r['panel_pairs'], 12)
        self.assertEqual(r['hp_fits'], [])
        for name, rolls in [('A', [226, 239, 225, 219]), ('B', [226, 241, 227, 219])]:
            match, = r['models'][name]['matches']
            self.assertEqual(match['shares'], [2327, 2469])
            self.assertEqual(match['equipped_hp'], [1022, 1149])
            self.assertEqual(match['red'], [204, 520, 141, 423])
            self.assertEqual([case[0]['roll'] for case in match['hits']], rolls)
            self.assertEqual([{x['crit'] for x in case} for case in match['hits']],
                             [{False}, {False}, {False}, {True}])

    def test_inverse_without_panels_includes_integer_stage_boundaries(self):
        for name, expected in [('A', [(147, 219), (147, 220), (150, 223), (150, 224)]),
                               ('B', [(142, 211), (142, 212), (142, 214), (143, 214),
                                      (146, 217), (146, 220), (149, 223), (150, 223)])]:
            pairs = self.report['models'][name]['inverse']
            self.assertEqual(sorted(tuple(p['base']) for p in pairs), expected)
            self.assertTrue(all(p['crit'] == [False, True] for p in pairs))
        self.assertFalse(fc._compatible('A', 150, 225))
        self.assertTrue(fc._compatible('B', 150, 225))
        self.assertFalse(fc._compatible('B', 164, 249))  # 55/45 violates the panel bounds
        # Identical attack/defense ratio, but cutting the stage first changes B6.
        for a, d, expected in [(202, 193, 142), (606, 579, 143)]:
            self.assertEqual(fc._base(160, a, d), 214)
            self.assertEqual(fc._base(160, 2*a//3, d), expected)

    def test_inverse_is_checked_against_forward_rolls(self):
        for name, model in self.report['models'].items():
            for p in model['inverse']:
                for i, t, goal in [(0, 6, 520), (1, 8, 423)]:
                    self.assertIn(goal, {fc._hit(name, t, p['base'][i], r, p['crit'][i])
                                         for r in range(217, 256)})

    def test_leave_six_out_and_allow_one_invisible_point(self):
        rows = fc._rows()
        windows = fc._windows(*[rows[i]['hit'] for i in (6, 7, 8)])
        self.assertEqual(windows['continuous'], [[1099, 520], [1100, 520]])
        self.assertIn([1098, 519], windows['same_display'])
        self.assertEqual(windows['truncate'], [])
        self.assertEqual(windows['refilled_pct'], [61.5, 61.6, 61.7, 61.8])
        del rows[6]['hit']['damage']
        rows[6]['floats'].clear()
        rows[8]['after'].clear()
        self.assertEqual(fc._windows(*[rows[i]['hit'] for i in (6, 7, 8)]), windows)
        rows[6]['hit']['to_pct'] = 52.8
        self.assertEqual(fc._windows(*[rows[i]['hit'] for i in (6, 7, 8)])['continuous'],
                         [[1099, 519], [1100, 519]])
        rows[8]['hit']['to_pct'] = 61.5
        other = fc._windows(*[rows[i]['hit'] for i in (6, 7, 8)])
        self.assertEqual(other['continuous'], [])
        self.assertEqual(other['refilled_pct'], windows['refilled_pct'])
        rows[8]['hit']['from_pct'] = 87.3
        with self.assertRaises(ValueError):
            fc._windows(*[rows[i]['hit'] for i in (6, 7, 8)])

    def test_only_red_window_conflicts_with_immediate_refill(self):
        for mode, bounds in [('A', [137, 161]), ('B', [137, 162])]:
            match, = self.report['models'][mode]['matches']
            self.assertEqual(match['conversion']['charged'], bounds)
            self.assertEqual(len(match['paths']), 2)
            for p in match['paths']:
                self.assertEqual(p['actor_hp'], [907, 749, 857, 957, 699, 749, 762, 879])
                self.assertEqual(p['without_conversion'], 879)
                self.assertTrue(p['incoming_ranges_same_hp'])
                self.assertEqual((p['t4_after_red'], p['t6_after_red']), (653, 52.7))
                self.assertEqual(p['foe_pct'], [100]*6 + [87.2, 56.8])
                self.assertEqual((p['immediate_pct'], p['red_only_pct']), (61.5, 48.7))
                self.assertEqual(p['foe_nonred'], 89)
                self.assertTrue(p['endpoints_match'])
                self.assertFalse(p['immediate_match'])
                self.assertTrue(p['red_only_match'])

    def test_observed_endpoint_is_only_a_check(self):
        rows = fc._rows()
        changed = deepcopy(rows)
        changed[8]['after']['active'] -= 1
        path = fc._analyse(changed)['models']['A']['matches'][0]['paths'][0]
        self.assertFalse(path['endpoints_match'])
        self.assertEqual(path['actor_hp'][-1], 879)
        changed[6]['hit']['damage'] = 1
        other = fc._analyse(changed)
        self.assertEqual(other['windows'], self.report['windows'])
        self.assertEqual([c['loss_match'] for c in other['t6_checks']], [False, False])
        for model in other['models'].values():
            self.assertEqual(model['matches'], [])
