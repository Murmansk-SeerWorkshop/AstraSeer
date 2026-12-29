"""Rule 11. Burn perception, conversion and the clock in term 481."""

import unittest

from pvp import registry, trial_effects
from pvp.state import Cast
from tests.pvp.test_december_effects import fixture, supported
from tests.pvp.test_trial_locks import duel


class BurnTrio(unittest.TestCase):
    def test_virtual_burn_has_no_dot_and_does_not_replace_an_anomaly(self):
        b = duel(4875)
        u, v = b.front(0), b.front(1)
        v.give('免弱化', 3)
        base = b.priority(0, 38284)
        b.end_phase()
        self.assertEqual(u.charges['神惧劫炎'], 3)
        self.assertEqual(b.priority(0, 38284), base + 2)
        self.assertEqual(v.hp, v.maxhp)
        self.assertNotIn('烧伤', v.status)
        b.switch(0, 1)
        self.assertFalse(u.charges['神惧劫炎'])

    def test_actual_pp_loss_and_burn_growth_before_expiry(self):
        b = duel(4875)
        u, v = b.front(0), b.front(1)
        u.charges['神惧劫炎'] = 5
        u.temp['炎兽先手'] = u.entries
        v.status['烧伤'] = b.turn + 1
        mid, other = next(iter(u.pp)), next(iter(v.pp))
        u.pp[mid] -= 3
        v.pp[other] -= 1
        b.end_phase()
        self.assertEqual(u.charges['神惧劫炎'], 4)
        self.assertEqual(v.skills[other].pp - v.pp[other], 3)
        self.assertEqual(v.status['烧伤'], b.turn + 2)
        self.assertEqual(u.skills[mid].pp - u.pp[mid], 3)

    def test_healing_uses_actual_recovery_or_shield(self):
        b = duel(4875)
        u, v = b.front(0), b.front(1)
        u.hp -= 73
        b.trigger('battle_end', u)
        self.assertEqual((v.hp, u.shield), (v.maxhp - 73, 0))
        b.trigger('battle_end', u)
        self.assertEqual(u.shield, u.maxhp // 3)

    def test_blocked_attempt_preserves_one_conversion(self):
        b = duel(4875)
        u, v = b.front(0), b.front(1)
        v.give('免异常', 2)
        c = Cast(v, u, v.skills[10008], True)
        registry.opponent_use(b, c)
        self.assertFalse(v.value('免异常'))
        u.charges['免异常'] = 1
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertTrue(b.inflict(v, u, '麻痹'))
        self.assertEqual(u.status, {'烧伤': b.turn + 2})
        self.assertTrue(b.inflict(v, u, '疲惫'))
        self.assertIn('疲惫', u.status)

    def test_2419_counts_real_foe_anomalies_and_caps_at_eight(self):
        self.assertTrue(supported(38284, 2419))
        self.assertFalse(supported(38284, 2419, 10))
        b, c = fixture(4875, 38284)
        u, v = c.user, c.target
        u.status.update(麻痹=b.turn + 2, 烧伤=b.turn + 2)
        v.status.update(烧伤=b.turn + 4, 寄生=b.turn + 3)
        u.charges['神惧劫炎'] = 6
        trial_effects.hit(b, c)
        self.assertFalse(u.status or v.status)
        self.assertEqual(u.charges['神惧劫炎'], 8)
        self.assertEqual(v.value('受疗降低'), 50)
