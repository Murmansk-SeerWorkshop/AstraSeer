"""Test measurement and replay plumbing. Do not freeze a disputed engine answer."""
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from tools import audit_field as field


class FieldAudit(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source, cls.rows = field.observations()
        cls.groups = field.panel_groups()
        cls.report = field.audit()

    def battle(self):
        return field.scenario(field.member(self.groups[2824], 957),
                              field.member(self.groups[2469], 1100), seed=1)

    def test_source_is_one_game_in_banner_order(self):
        self.assertEqual([field.expected_moves(r) for r in self.rows], [
            [29466, 28090], [29467, 28091], [28090, 29467], [36141, 29467],
            [29466, 28090], [38567, 28091], [38566, 28090], [36141, 38567]])
        self.assertEqual([r['after']['active'] for r in self.rows],
                         [907, 749, 857, 957, 699, 749, 762, 879])
        self.assertEqual([self.rows[i]['foe_hit']['damage'] for i in (3, 7)], [204, 0])
        self.assertEqual(self.rows[4]['floats']['actor_white'], -50)
        self.assertNotIn('actor_white', self.rows[5]['floats'])

    def test_reject_gap_duplicate_or_reversed_banners(self):
        for rows in (self.rows[:-1], self.rows[:3]+self.rows[2:]):
            with self.assertRaises(ValueError):
                field.validate(rows)
        broken = deepcopy(self.rows)
        broken[5]['before']['active'] += 1
        with self.assertRaises(ValueError):
            field.validate(broken)
        broken = deepcopy(self.rows)
        broken[2]['first'] = 'actor'
        with self.assertRaises(ValueError):
            field.validate(broken)

    def test_cap_is_estimated_on_two_hits_and_checked_on_the_third(self):
        history = field.capacity_history(self.rows)
        self.assertEqual(history[1]['options'], [('round', 1099), ('round', 1100)])
        self.assertEqual(history[1]['options'], history[2]['options'])
        changed = deepcopy(self.rows)
        changed[-1]['hit']['damage'] = 1
        changed[-1]['after']['foe_pct'] = 12.3
        different = field.capacity_history(changed)
        self.assertEqual(different[:2], history[:2])
        self.assertEqual(different[2]['options'], [])

    def test_arithmetic_alternatives_keep_non_matching_cases(self):
        data = self.report['hypotheses']
        self.assertEqual(data['starfire_pp'], dict(spend_first=5, refund_first=4, observed=4))
        cases = data['conditional_hp']
        self.assertEqual(len(cases), 16)
        compatible = [c for c in cases if c['matches'] == [2, 3, 5, 6]]
        self.assertEqual([(c['cap'], c['heal'], c['loss'], c['extra']) for c in compatible],
                         [(1099, 366, 208, 50), (1100, 366, 208, 50)])
        self.assertEqual(self.rows[2]['floats']['actor'], 366-208)
        self.assertEqual(self.rows[2]['after']['active']-self.rows[2]['before']['active'], 366-208-50)

    def test_continuous_run_cannot_see_measured_endpoints(self):
        changed = deepcopy(self.rows)
        changed[0]['after']['active'] = 333
        changed[3]['foe_hit']['damage'] = 99
        changed[4]['after']['pp']['29466'] = 0
        new = field.replay(self.battle(), changed)
        actual = self.report['continuous']
        self.assertEqual(new['stop'], actual['stop'])
        for a, b in zip(actual['turns'], new['turns'], strict=True):
            for k in ('moves', 'before', 'after', 'events', 'pp_events'):
                self.assertEqual(a[k], b[k])
        for prev, cur in zip(actual['turns'], actual['turns'][1:]):
            self.assertEqual(prev['after'], cur['before'])

    def test_anchors_only_use_visible_pre_action_values(self):
        for row, step in zip(self.rows, self.report['anchored']['turns'], strict=True):
            for k in ('active', 'foe_pct', 'pp'):
                self.assertEqual(row['before'][k], step['before'][k])
        b = self.battle()
        b.front(1).give('星火抑制', 2, later=True)
        b.front(1).pp[36141] = 1
        field.restore_visible(b, self.rows[-1]['before'])
        self.assertIn('星火抑制', b.front(1).effects)
        self.assertEqual(b.front(1).pp[36141], 1)
        self.assertEqual(b.front(1).hp, 959)
        with self.assertRaises(ValueError):
            field.restore_visible(b, dict(self.rows[0]['before'], active=1000))

    def test_no_guess_or_auto_refill_when_the_next_move_is_illegal(self):
        b = self.battle()
        b.front(0).pp[29466] = 0
        run = field.replay(b, self.rows)
        self.assertEqual(run['turns'], [])
        self.assertEqual(run['stop']['moves'], [29466])
        self.assertEqual(run['first_gap'], 1)
        self.assertEqual(b.turn, 1)

    def test_selected_but_blocked_action_is_not_a_banner(self):
        b = self.battle()
        b.front(1).give('停动', 1, removable=False)
        result = field.replay(b, self.rows[:1])['turns'][0]
        self.assertEqual(result['moves'], [29466])
        self.assertFalse(result['checks']['moves'])

    def test_random_pp_clear_is_scored_by_count_and_debit(self):
        row = self.rows[5]
        step = deepcopy(self.report['anchored']['turns'][5])
        # Two different random slots, with exactly one normal debit to 38567.
        slots = step['after']['pp'] = {'38566': 0, '29466': 4, '29467': 4, '38567': 4, '38568': 0}
        self.assertTrue(field.compare(row, step)['pp'])
        slots['38567'] = 5
        self.assertFalse(field.compare(row, step)['pp'])
        slots['38567'] = 4
        slots['29466'] = 0
        self.assertFalse(field.compare(row, step)['pp'])

    def test_missing_attack_event_cannot_count_as_zero_damage(self):
        row = self.rows[7]
        step = deepcopy(self.report['anchored']['turns'][7])
        step.pop('foe_hit', None)
        self.assertFalse(field.compare(row, step)['foe_hit'])
        step['foe_hit'] = {'loss': 0}
        self.assertTrue(field.compare(row, step)['foe_hit'])

    def test_controls_cannot_change_the_continuous_path(self):
        with self.assertRaises(ValueError):
            field.replay(self.battle(), self.rows, omit=('星火抑制',))
        for case in self.report['controls']:
            if not case['omitted']:
                step = self.report['anchored']['turns'][case['turn']-1]
                self.assertEqual(case['final'], step['after']['active'])
        self.assertEqual(field.replay(self.battle(), self.rows), self.report['continuous'])

    def test_matrix_keeps_stopped_paths_in_the_denominator(self):
        groups = {k: self.groups[k] for k in (2824, 2469)}
        grid = field.sweep(self.source, self.rows, groups, [1099, 1100], 2)
        self.assertEqual(grid['runs'], 8)
        self.assertEqual(grid['completed'] + sum(grid['stopped'].values()), 8)
        self.assertEqual(grid['no_gap'] + sum(grid['first_gap'].values()), 8)
        self.assertEqual(grid['turns'][-1]['reached'], grid['completed'])

    def test_strict_exit_reflects_evidence_instead_of_unit_test_status(self):
        for gap in (None, 1):
            run = dict(first_gap=gap)
            with patch.object(field, 'audit', return_value=dict(continuous=run, anchored=run)), \
                    patch.object(field, 'describe'), patch('sys.argv', ['audit_field', '--strict']):
                self.assertEqual(field.main(), int(bool(gap)))

    def test_page_contains_all_banners_and_escapes_untrusted_notes(self):
        from replays.field.report import render
        report = deepcopy(self.report)
        report['observed'][0]['scope'] = '<script>alert(0)</script>'
        page = render(report, field.LABELS)
        self.assertEqual(page.count('https://www.bilibili.com/video/BV12BS3zSEg2/?t='), 16)
        self.assertNotIn('<script', page)
        self.assertIn('&lt;script&gt;', page)
        self.assertIn('实战红字 −204', page)
        self.assertIn('体力 857 → 653', page)
        self.assertIn('血条 87.2% → 48.7%', page)
        self.assertIn('东辉绿字 +89', page)
        self.assertIn('2327 / 2469', page)
        self.assertIn('219 暴击', page)
        self.assertIn('61.5%', page)
        self.assertIn('中间血条与先回满的计算冲突', page)
        self.assertIn('这一终值无法反推出转化量', page)
        self.assertEqual(page.count('<details'), page.count('</details>'))
