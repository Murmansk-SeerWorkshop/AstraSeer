"""Exercise the group callbacks without depending on central registration."""
import unittest
from unittest.mock import patch

from pvp import soul_group_a_early as souls
from pvp.engine import Battle
from pvp.soul_terms import _verified
from pvp.state import Cast


def duel(mark):
    owner = souls.MARKS[mark][0]
    # Keep the real opening hooks out of the fixture after group registration.
    b = Battle([dict(uid=owner, soul=mark, panel={'hp': 902}), 3389],
               [dict(uid=2987, panel={'hp': 1201}), 3389],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, mid, **kwargs):
    return Cast(u, v, u.skills[mid], True, power=u.skills[mid].power, **kwargs)


def advance(b):
    b.turn += 1
    for side in b.order:
        u = b.front(side)
        u.turn = b.turn
        u.reset_turn()


class EntryAndHp(unittest.TestCase):
    def test_source_owner_eid_and_actual_args(self):
        self.assertEqual(set(souls.MARKS), {128, 372, 574, 395, 396, 560, 694})
        for sid, (uid, eid, expected, active, missing) in souls.MARKS.items():
            with self.subTest(mark=sid):
                _, u, _ = duel(sid)
                self.assertEqual((u.uid, u.soul_eid), (uid, eid))
                self.assertEqual(_verified(sid, eid, expected), expected)
                self.assertTrue(active and missing)
        self.assertEqual(souls.MARKS[395][2], (75, 10, 15, 3))
        self.assertEqual(souls.MARKS[396][2], (75, 10, 15, 3, 20, 20))

    def test_128_immune_first_two_turns_only(self):
        b, u, v = duel(128)
        souls.enter(b, u, v)
        self.assertFalse(b.purge(u))
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertTrue(b.change(u, -1))
        advance(b)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        advance(b)
        self.assertTrue(b.inflict(v, u, '麻痹'))
        b.switch(0, 1)
        b.switch(0, 0)
        souls.enter(b, u, v)
        self.assertTrue(b.inflict(v, u, '烧伤'))

    def test_395_396_low_hp_is_sampled_at_start(self):
        for sid in (395, 396):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                u.hp = 300
                souls.start(b, u, v)
                self.assertFalse(b.immune(u, '异常'))
                v.hp = 1
                u.give('禁疗', 1)
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 600)
                advance(b)
                u.hp = v.hp = 100
                souls.start(b, u, v)
                v.hp += 1
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 100)
                self.assertFalse(b.immune(u, '异常'))

    def test_395_396_high_hp_immune_only_for_current_turn(self):
        for sid in (395, 396):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                v.hp = u.hp - 1
                souls.start(b, u, v)
                self.assertFalse(b.inflict(v, u, '害怕'))
                u.hp = 1
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 1)
                advance(b)
                self.assertTrue(b.inflict(v, u, '害怕'))
                souls.start(b, u, v)
                b.switch(0, 1)
                b.switch(0, 0)
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 1)

    def test_560_threshold_is_strict_and_reduction_only_next_turn(self):
        b, u, v = duel(560)
        for kw in (dict(damage=300), dict(damage=301, invalid=True),
                   dict(damage=301, missed=True), dict(damage=301, bonus=True)):
            souls.opponent_used(b, u, cast(v, u, 19100, **kw))
        souls.opponent_used(b, u, cast(v, u, 24640, damage=301))
        self.assertNotIn('减伤', u.effects)
        souls.opponent_used(b, u, cast(v, u, 19100, damage=301))
        self.assertEqual(b.damage(v, u, 200, '攻击'), 200)
        advance(b)
        self.assertEqual(b.damage(v, u, 200, '攻击'), 100)
        self.assertEqual(b.damage(v, u, 200, '固定'), 200)
        advance(b)
        self.assertEqual(b.damage(v, u, 200, '攻击'), 200)

    def test_560_switch_does_not_retarget_a_completed_attack(self):
        b, u, v = duel(560)
        old = cast(v, u, 19100, damage=301)
        b.switch(0, 1)
        b.switch(0, 0)
        souls.opponent_used(b, u, old)
        self.assertNotIn('减伤', u.effects)


class Rebirth(unittest.TestCase):
    def setUp(self):
        # This fixture tests the soul fallback without the skill implementation.
        # The integrated case below checks that a registered skill pays only once.
        from pvp.terms import references
        def unavailable(sid, **kwargs):
            return (False,) * len(references()['skills'][str(sid)])
        self.enterContext(patch('pvp.trial_effects.covered', side_effect=unavailable))

    def test_372_574_hit_energy_and_layer_caps(self):
        for sid, cap in ((372, 5), (574, 6)):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                for kw in (dict(missed=True), dict(invalid=True), dict(hit_muted=True)):
                    souls.used(b, cast(u, v, 19100, **kw))
                self.assertEqual(u.memory['神耀能量'], 0)
                souls.used(b, cast(u, v, 19100))
                self.assertEqual(u.memory['神耀能量'], 1)
                self.assertTrue(b.change(u, -1))
                souls.used(b, cast(u, v, 19100, crit=True))
                self.assertEqual(u.memory['神耀能量'], 3)
                self.assertFalse(b.change(u, -1))
                self.assertFalse(b.inflict(v, u, '睡眠'))
                self.assertEqual(souls.priority_bonus(b, u, 19100), 0)
                for _ in range(2):
                    souls.used(b, cast(u, v, 24640))
                self.assertEqual(u.memory['神耀能量'], cap)
                before = b.snapshot()
                self.assertEqual(souls.priority_bonus(b, u, 19100), 1)
                self.assertEqual(souls.priority_bonus(b, u, 24640), 0)
                self.assertEqual(before, b.snapshot())

    def test_372_574_recovery_from_first_use_until_leaving(self):
        for sid in (372, 574):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                u.hp = 1
                souls.used(b, cast(u, v, 24640))
                souls.after_turn(b, u, v)
                self.assertEqual(u.hp, 1)
                souls.used(b, cast(u, v, 19100))
                souls.after_turn(b, u, v)
                self.assertEqual(u.hp, 301)
                advance(b)
                souls.after_turn(b, u, v)
                self.assertEqual(u.hp, 601)
                b.switch(0, 1)
                b.switch(0, 0)
                souls.enter(b, u, v)
                self.assertTrue(b.immune(u, '异常'))
                souls.after_turn(b, u, v)
                self.assertEqual(u.hp, 601)

    def test_372_574_verdict_and_fifth_cost(self):
        for sid in (372, 574):
            with self.subTest(mark=sid):
                b, u, v = duel(sid)
                attack = cast(u, v, 19102)
                souls.verdict(b, attack, False)
                self.assertEqual(u.memory['神耀能量'], 0)
                v.hp = 0
                souls.verdict(b, attack, True)
                self.assertEqual(u.memory['神耀能量'], 2)
                self.assertTrue(b.immune(u, '异常'))
                v.hp = 1000
                souls.used(b, cast(u, v, 19103, hit_muted=True))
                self.assertEqual(u.memory['神耀能量'], 2)
                souls.used(b, cast(u, v, 19103))
                self.assertEqual(u.memory['神耀能量'], 0)
                self.assertFalse(b.immune(u, '异常'))
                self.assertFalse(b.immune(u, '弱化'))

    def test_574_six_layers_additive_bonus_and_ko(self):
        b, u, v = duel(574)
        u.temp['增伤'] = .2
        for _ in range(2):
            souls.used(b, cast(u, v, 24640))
        souls.prepare(b, cast(u, v, 19103))
        self.assertEqual(u.temp['增伤'], .2)
        souls.used(b, cast(u, v, 24640))
        fifth = cast(u, v, 19103)
        souls.prepare(b, fifth)
        self.assertAlmostEqual(u.temp['增伤'], .8)
        self.assertEqual(fifth.multiplier, 1)
        souls.used(b, fifth)
        self.assertEqual(u.memory['神耀能量'], 6)
        self.assertEqual(u.temp['增伤'], .2)
        souls.verdict(b, fifth, False)
        self.assertEqual(u.memory['神耀能量'], 6)
        v.hp = 0
        souls.verdict(b, fifth, True)
        self.assertEqual(u.memory['神耀能量'], 0)
        self.assertFalse(b.immune(u, '异常'))
        self.assertEqual(souls.priority_bonus(b, u, 19103), 0)
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, 24640), 3)
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, 24640), 0)

    def test_energy_not_duplicated_if_trial_skill_is_registered(self):
        b, u, v = duel(574)
        with patch('pvp.trial_effects.covered', return_value=(True, True, True)):
            souls.used(b, cast(u, v, 19100, crit=True))
        self.assertEqual(u.memory['神耀能量'], 0)

    def test_energy_requires_reviewed_argument_order_and_trigger(self):
        b, u, v = duel(372)
        with patch.object(souls, 'skill_args', return_value=(1, 2)):
            souls.used(b, cast(u, v, 19100, crit=True))
        with patch.object(souls, 'trigger_tag', return_value='iconInherent'):
            souls.used(b, cast(u, v, 19100))
        self.assertEqual(u.memory['神耀能量'], 0)
        self.assertFalse(b.ledger.report(b)['rules'])
        souls.used(b, cast(u, v, 19100, crit=True, hit_muted=True, bypass=True))
        self.assertEqual(u.memory['神耀能量'], 2)
        event = b.ledger.report(b)['rules'][-1]
        self.assertEqual((event['soul'], event['eid'], event['layers']), (372, 685, 2))


class RebirthIntegration(unittest.TestCase):
    def test_registered_reward_and_spend_share_one_source(self):
        for mark in (372, 574):
            b = Battle([dict(uid=2987, soul=mark)], [dict(uid=4422, panel={'hp': 12000})],
                       rules_version=5, experimental=True, audit=True, seed=11)
            u, v = b.front(0), b.front(1)
            b.execute(u, 24640, True)
            self.assertEqual(u.memory['神耀能量'], 2)
            self.assertTrue(b.immune(u, '异常'))
            u.give('必中', 1)
            c = b.execute(u, 19103, True)
            self.assertEqual(c.power, c.move.power + 100)
            self.assertEqual(u.memory['神耀能量'], 0)
            self.assertFalse(b.immune(u, '异常'))


class Artic(unittest.TestCase):
    def test_694_seals_first_two_entries_only(self):
        b, u, v = duel(694)
        for entry in range(1, 4):
            u.entries = entry
            souls.enter(b, u, v)
            self.assertEqual(bool(v.value('封属')), entry <= 2)
            self.assertFalse(v.value('封攻'))
            advance(b)
            self.assertFalse(v.value('封属'))
            self.assertEqual(bool(v.value('封攻')), entry <= 2)
            advance(b)

    def test_694_first_turn_status_including_sealed_attempt(self):
        b, u, v = duel(694)
        u.hp = 1
        souls.enter(b, u, v)
        souls.opponent_used(b, u, cast(v, u, 24640, invalid=True))
        self.assertEqual((u.hp, v.hp), (401, 801))
        advance(b)
        souls.opponent_used(b, u, cast(v, u, 24640))
        self.assertEqual((u.hp, v.hp), (401, 801))

    def test_694_next_damage_plus_persistent_capped_bonus(self):
        b, u, v = duel(694)
        souls.enter(b, u, v)
        souls.opponent_used(b, u, cast(v, u, 19100))
        souls.finish(b, u, v)
        advance(b)
        souls.prepare(b, cast(u, v, 30790, missed=True))
        self.assertFalse(u.temp['增伤'])
        for damage, expected in ((0, 1.3), (45, 1.3), (45, .3)):
            attack = cast(u, v, 30790, damage=damage)
            souls.prepare(b, attack)
            self.assertAlmostEqual(u.temp['增伤'], expected)
            souls.used(b, attack)
            self.assertFalse(u.temp['增伤'])
        for _ in range(6):
            advance(b)
            souls.finish(b, u, v)
        b.switch(0, 1)
        b.switch(0, 0)
        souls.enter(b, u, v)
        souls.prepare(b, cast(u, v, 30790))
        self.assertAlmostEqual(u.temp['增伤'], 1.5)
