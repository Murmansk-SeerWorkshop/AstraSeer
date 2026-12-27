"""Boundary checks against ordered trial clauses, independent of preset selection."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects as trial
from pvp.state import Cast
from pvp.terms import references


def fixture(sid, **options):
    team = [dict(uid=4422, panel={'hp': 1200})]
    b = Battle(team, team, seed=2, audit=True)
    u, v = b.front(0), b.front(1)
    move = replace(u.skills[36141], id=sid)
    return b, Cast(u, v, move, True, power=100, **options)


class TrialClauses(unittest.TestCase):
    def test_empty_unknown_hidden_and_conflict_are_distinct(self):
        self.assertEqual(trial.covered(10127), ())
        self.assertEqual(trial.covered(-1), ())
        self.assertFalse(trial.hidden_covered(10127))
        self.assertFalse(trial.hidden_covered(38236))
        self.assertFalse(any(trial.covered(38236)))
        self.assertTrue(trial.hidden_covered(10367))
        self.assertTrue(trial.hidden_covered(10369))
        b, c = fixture(10367)
        trial.prepare(b, c)
        self.assertTrue(c.crit)

    def test_every_flag_has_an_input_row_and_calling_twice_is_stable(self):
        for sid, clauses in references()['skills'].items():
            flags = trial.covered(int(sid))
            self.assertEqual(len(flags), len(clauses), sid)
            self.assertTrue(all(type(value) is bool for value in flags))
            self.assertEqual(trial.covered(int(sid)), flags)

    def test_inherent_flags_require_a_known_ordinary_effect(self):
        self.assertTrue(trial.has(33404, 881))
        self.assertTrue(trial.has(33404, 760))
        self.assertTrue(trial.has(19102, 699))
        self.assertFalse(trial.has(19102, 760))
        self.assertFalse(trial.has(36744, 2028))

    def test_malformed_packed_stage_is_not_interpreted_as_two_rows(self):
        self.assertEqual(trial.covered(20269), (True, True, True, True, False))
        b, c = fixture(20269)
        trial.hit(b, c)
        self.assertEqual(tuple(c.user.stages.values()), (1, 1, 1, 1, 0, 0))

    def test_stage_groups_apply_together_and_keep_both_sources(self):
        b, c = fixture(25070)
        trial.hit(b, c)
        self.assertEqual((c.user.stages['spa'], c.user.stages['acc']), (2, 2))
        rows = b.ledger.report(b)['rules']
        self.assertEqual([x['args'] for x in rows[-1]['seerapi']], [[2, 100, 2], [5, 100, 2]])
        b, c = fixture(24889)
        trial.hit(b, c)
        self.assertEqual((c.target.stages['spe'], c.target.stages['acc']), (-1, -1))

    def test_unknown_prefix_does_not_hide_two_different_instances_of_one_id(self):
        b, c = fixture(36744)
        self.assertEqual(trial.covered(36744), (False, False, False, True, True))
        trial.hit(b, c)
        self.assertEqual(c.user.attempts, [('害怕', 1), ('烧伤', 1)])
        terms = [term for row in b.ledger.report(b)['rules'] for term in row.get('seerapi', [])]
        self.assertEqual([term['args'] for term in terms], [[100, 6], [100, 2]])

    def test_duplicate_shared_rows_are_validated_locally_not_by_first_occurrence(self):
        b, c = fixture(999999)
        bad = [[29, [20]], [29, [True]], [43, [0]], [29, [30]], [1605, [100, 99999]]]
        trial._plan.cache_clear()
        self.addCleanup(trial._plan.cache_clear)
        with patch.object(trial, 'references', return_value={'skills': {'999999': bad}, 'conflicts': {}}):
            self.assertEqual(trial.covered(c.id), (True, False, False, True, False))
            trial.hit(b, c)
            self.assertEqual(c.target.hp, 1150)

    def test_timed_effects_start_on_the_correct_action(self):
        b, c = fixture(25502)
        trial.hit(b, c)
        u = c.user
        self.assertEqual((u.stages['atk'], u.value('先制'), u.value('吸取')), (2, 0, 3))
        u.turn += 1
        self.assertEqual(u.value('先制'), 2)
        u.turn += 2
        self.assertEqual(u.value('先制'), 0)
        b, c = fixture(24586)
        c.target.acted = True
        trial.hit(b, c)
        self.assertFalse(c.user.value('弹控'))
        self.assertEqual(c.user.effects['弹控'].stop, c.user.turn+5)

    def test_recovery_and_extra_damage_follow_distinct_clocks(self):
        b, c = fixture(25171)
        c.user.hp = 400
        trial.hit(b, c)
        trial.used(b, c)
        self.assertEqual((c.user.hp, c.target.hp), (1200, 400))
        trial.used(b, c)
        self.assertEqual(c.target.hp, 0)
        b, c = fixture(25502)
        c.user.hp = 400
        trial.hit(b, c)
        trial.used(b, c)
        self.assertEqual(c.target.hp, 1200)  # engine.after_use owns the shared 吸取 marker

    def test_power_and_immediate_effects_obey_hit_suppression_except_unmarked_multi(self):
        b, c = fixture(10405, hit_muted=True)
        trial.prepare(b, c)
        self.assertEqual(c.power, 100)
        c.bypass = True
        trial.prepare(b, c)
        self.assertEqual(c.power, 200)
        b, c = fixture(10439, hit_muted=True)
        with patch.object(b.rng, 'randint', return_value=3) as roll:
            trial.prepare(b, c)
            self.assertEqual(c.hits, 3)
            roll.assert_called_once_with(2, 3)
        b, c = fixture(25070, hit_muted=True)
        trial.hit(b, c)
        self.assertEqual(c.user.up, 0)
        c.bypass = True
        trial.hit(b, c)
        self.assertEqual(c.user.up, 2)

    def test_random_heal_then_damage_never_draws_twice_for_audit(self):
        b, c = fixture(16765)
        c.user.hp = 500
        with patch.object(b.rng, 'randint', side_effect=(128, 86)) as roll:
            trial.hit(b, c)
            self.assertEqual((c.user.hp, c.target.hp), (628, 1114))
            self.assertEqual([item.args for item in roll.call_args_list], [(100, 180), (80, 150)])

    def test_opponent_pp_loss_precedes_the_selected_slot_check(self):
        b, c = fixture(16686)
        v = c.target
        v.pp[36141] = 2
        v.temp['选择编号'] = 36141
        trial.hit(b, c)
        self.assertEqual(v.pp[36141], 0)
        self.assertTrue(v.value('停动'))
        self.assertFalse(v.effects['停动'].removable)

    def test_repeat_self_statuses_activate_independent_fallbacks(self):
        b, c = fixture(37514)
        trial.hit(b, c)
        self.assertEqual(set(c.user.status), {'星赐', '星哲'})
        self.assertEqual(c.user.up, 0)
        trial.hit(b, c)
        self.assertEqual(set(c.user.stages.values()), {2})

    def test_trial_user_with_partial_skill_logs_only_missing_terms(self):
        b = Battle([dict(uid=3724, moves=[36744, 28381, 28380, 14816, 36745])],
                   [3378], experimental=True, seed=2)
        u, v = b.front(0), b.front(1)
        u.give('必中', 1)
        b.execute(u, 36744, True)
        self.assertTrue({'害怕', '烧伤'} <= v.status.keys())
        self.assertTrue(any('2028、2055、604' in text and '1605' not in text for text in b.log))

    def test_trial_engine_executes_shared_drain_once_and_inherent_pierce(self):
        b = Battle([dict(uid=3378, panel={'hp': 1200})],
                   [dict(uid=2987, panel={'hp': 2400})], experimental=True)
        u, v = b.front(0), b.front(1)
        b.execute(u, 25502, True)
        self.assertEqual(v.hp, 1600)
        u.give('免攻', 1)
        v.give('必中', 1)
        action = b.execute(v, 19102, False)
        self.assertTrue(action.pierce)
        self.assertFalse(action.invalid)
