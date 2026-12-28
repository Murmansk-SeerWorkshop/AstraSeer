"""Conditional form mechanics are per-cast. Movement order queries stay pure."""

import unittest
from pvp import trial_effects as effects
from pvp.state import Cast
from tests.pvp.test_trial_locks import duel
from tests.pvp.test_december_effects import supported


class FormChecks(unittest.TestCase):
    def test_god_form_previews_fifth_before_activation_and_slot_cap(self):
        b = duel(13311)
        u, v = b.front(0), b.front(1)
        self.assertNotEqual(u.element, '神灵')
        original = u.skills[38626]
        b.actions(0)
        self.assertEqual(b.party[0]['神魂之器'], 15)
        b.execute(u, 38626, True)
        self.assertEqual((u.element, b.party[0]['神魂之器']), ('神灵', 7))
        u.pp[38626] = 0
        self.assertIn(38626, b.actions(0))
        self.assertEqual(b.priority(1, 10008, against=38624), 0)
        c = b.execute(u, 38626, True)
        self.assertEqual(c.move.element, '神灵')
        self.assertIs(u.skills[38626], original)
        self.assertEqual(b.party[0]['神魂之器'], 7)
        v.give('减伤', 1, 0.8)
        c = b.execute(u, 38625, False)
        self.assertEqual((c.ignore_reduction, c.move.element), (1, '神灵'))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertNotEqual(u.element, '神灵')

    def test_invalid_only_purges_and_heals(self):
        b = duel(13311)
        u, v = b.front(0), b.front(1)
        u.hp = 50
        v.give('测试', 2)
        u.give('封攻', 1)
        c = b.execute(u, 38624, True)
        self.assertTrue(c.invalid)
        self.assertEqual((u.hp, v.value('测试')), (u.maxhp, 0))
        self.assertFalse(supported(38624, 2570, 10))
        self.assertTrue(supported(38624, 2570))

    def test_when_faster_no_pp_and_no_copy_after_switch(self):
        b = duel(4644)
        u, v = b.front(0), b.front(1)
        initial = u.pp[28726]
        b.execute(u, 28726, False)
        self.assertEqual(u.pp[28726], initial - 1)
        self.assertFalse(u.charges['构造III'])
        b.execute(u, 28726, True)
        self.assertEqual((u.pp[28726], u.charges['构造III']), (initial - 1, 1))
        priority = b.priority(0, 37358)
        b.execute(u, 28725, True)
        self.assertEqual(b.priority(0, 37358), priority + 1)
        before = u.pp[37358]
        b.execute(u, 37358, False)
        self.assertEqual(u.pp[37358], before)
        self.assertTrue(v.charges['构造降伤'])
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertFalse(u.charges['构造III'])
        self.assertEqual(b.priority(0, 37358), priority)

    def test_additional_action_has_two_modes(self):
        b = duel(4644)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[37358], True)
        effects.hit(b, c)
        self.assertIn('麻痹', v.status)
        self.assertEqual((u.shield, v.maxhp - v.hp), (300, v.maxhp // 3))
        u.charges['构造I'] = u.charges['构造IV'] = 1
        v.give('测试', 2)
        hp = v.hp
        c = Cast(u, v, u.skills[37358], False)
        effects.prepare(b, c)
        effects.hit(b, c)
        self.assertEqual(v.value('测试'), 0)
        self.assertLess(v.hp, hp)
        self.assertEqual(u.shield, 300)
