"""Cross-owner skill restrictions and damage factors supplied by trial effects."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_souls


def pair(uid=3586, *, version=5, trial=True):
    b = Battle([dict(uid=uid, panel={'hp': 12000}), 4422],
               [dict(uid=2724 if trial else 3586, panel={'hp': 30000})],
               experimental=trial, seed=1, audit=True, rules_version=version)
    return b, b.front(0), b.front(1)


class OutputModifiers(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))

    def test_2145_mutes_both_kinds_of_hit_effect_but_keeps_attack_damage_and_actual_use(self):
        b, u, v = pair()
        u.give('技能命中失效', 2)
        old = u.pp.copy()
        with patch.object(b, 'resolve_hit') as hit:
            attack = b.execute(u, 31894, True)
            attr = b.execute(u, 26056, False)
        self.assertTrue(attack.hit_muted and attr.hit_muted)
        self.assertFalse(attack.invalid or attack.missed or attr.invalid or attr.missed)
        self.assertGreater(attack.damage, 0)
        self.assertEqual((u.pp[31894], u.pp[26056]), (old[31894]-1, old[26056]-1))
        hit.assert_not_called()

    def test_1776_suppresses_only_attack_damage_and_hit_without_invalidating_the_skill(self):
        b, u, v = pair()
        u.give('攻击失效', 2)
        b.grant_attack_immunity(v, 1)
        v.status['睡眠'] = v.turn+3
        with patch.object(b, 'resolve_hit') as hit:
            attack = b.execute(u, 31894, True)
            attr = b.execute(u, 26056, False)
        self.assertFalse(attack.invalid or attack.missed or attr.hit_muted)
        self.assertTrue(attack.hit_muted)
        self.assertEqual((attack.raw, attack.damage, v.hp, v.charges['免攻击']), (0, 0, v.maxhp, 1))
        self.assertNotIn('睡眠', v.status)
        hit.assert_called_once_with(attr)
        report = b.ledger.report(b)
        self.assertEqual([e['reason'] for e in report['events'] if e['kind'] == '攻击'], ['攻击失效'])
        self.assertFalse(any(e['residual'] for e in report['net']))

    def test_1776_never_changes_a_miss_or_an_actual_invalid_skill_to_a_hit(self):
        b, u, v = pair(3541)
        u.give('攻击失效', 2)
        v.temp['闪避'] = 1
        with patch.object(trial_effects, 'on_attack', create=True) as receive:
            self.assertTrue(b.execute(u, 31661, True).missed)
            u.charges['技能无效'] = 1
            self.assertTrue(b.execute(u, 31663, True).invalid)
            receive.assert_not_called()
        self.assertFalse(any(e['reason'] == '攻击失效' for e in b.ledger.report(b)['events']))

    def test_2228_exact_integer_percentage_before_resistance_and_cover(self):
        b, u, v = pair()
        u.give('固定百分比输出降低', 2, .8)
        for kind in ('固定', '百分比'):
            self.assertEqual([b.damage(u, v, n, kind) for n in (5, 100, 499)], [1, 20, 99])
            v.resist[kind] = 50
            v.cover = 10
            self.assertEqual(b.damage(u, v, 500, kind), 40)
            trace = b.ledger.report(b)['events'][-1]
            self.assertEqual((trace['adjusted'], trace['cover'], trace['loss']), (50, 10, 40))
        self.assertEqual(b.damage(u, v, 105, '攻击'), 105)
        self.assertEqual(b.damage(u, v, 105, '真实'), 105)

    def test_2348_is_an_independent_outgoing_multiplier_and_drain_uses_actual_loss(self):
        b, u, v = pair()
        u.give('威怯', 3)
        for kind in ('攻击', '固定', '百分比'):
            self.assertEqual(b.damage(u, v, 333, kind), 133)
        self.assertEqual(b.damage(u, v, 333, '真实'), 333)
        u.give('固定百分比输出降低', 2, .6)
        b.set_hp(u, u.maxhp-500, '消耗')
        self.assertEqual(b.drain(u, v, 250), 40)
        self.assertEqual(u.hp, u.maxhp-460)
        v.give('减伤', 1, .5)
        v.shield = 15
        self.assertEqual(b.damage(u, v, 100, '攻击'), 5)
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_transformation_to_true_damage_precedes_outgoing_reductions(self):
        b, u, v = pair(3311)
        u.element = '神灵'
        u.give('威怯', 3)
        u.give('固定百分比输出降低', 3, .8)
        self.assertEqual(b.damage(u, v, 100, '百分比'), 100)
        self.assertEqual(b.ledger.report(b)['events'][-1]['kind'], '真实')

    def test_delayed_start_purge_switch_and_old_rules(self):
        for version, trial in ((1, True), (2, True), (3, True), (4, True), (5, False), (5, True)):
            b, u, v = pair(version=version, trial=trial)
            enabled = version == 5 and trial
            for key in ('威怯', '技能命中失效', '攻击失效'):
                u.give(key, 2, later=True)
            u.give('固定百分比输出降低', 2, .6, later=True)
            baseline = b.damage(u, v, 100, '固定')
            self.assertGreater(baseline, 0)
            u.turn += 1
            self.assertEqual(b.damage(u, v, 100, '固定'), 16 if enabled else baseline)
            with patch.object(b, 'resolve_hit'):
                self.assertEqual(b.execute(u, 31894, True).hit_muted, enabled)
                self.assertEqual(b.execute(u, 26056, True).hit_muted, enabled)
            self.assertTrue(b.purge(u))
            self.assertEqual(b.damage(u, v, 100, '固定'), baseline)
            u.give('威怯', 2)
            b.switch(0, 1)
            self.assertFalse(u.value('威怯'))
