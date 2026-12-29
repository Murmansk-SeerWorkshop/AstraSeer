"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from pvp import trial_effects
from tests.pvp.test_trial_classic import paired


from pvp.terms import status_name


class ClauseBoundaries(unittest.TestCase):
    def test_direct_and_scaled_hp(self):
        b, c = paired(4646, 37373)
        u = c.user
        u.hp = 10
        c.damage = 300
        trial_effects.hit(b, c)
        self.assertEqual(u.hp, 10)
        c.damage = 301
        trial_effects.hit(b, c)
        self.assertEqual(u.hp, 10 + u.maxhp // 2)

    def test_prepare_specific_scales(self):
        b, c = paired(4629, 37260)
        c.user.shield = 30
        trial_effects.prepare(b, c)
        self.assertEqual(c.multiplier, 2)
        b, c = paired(3686, 38232)
        c.target.hp = c.target.maxhp // 2
        trial_effects.prepare(b, c)
        self.assertEqual(c.power, 187)
        b, c = paired(4816, 38084)
        trial_effects.prepare(b, c)
        self.assertEqual(c.power, 150)
        b, c = paired(4816, 38084)
        c.target.status['中毒'] = 4
        trial_effects.prepare(b, c)
        self.assertEqual(c.power, 450)

    def test_copy_and_steal_differ(self):
        b, c = paired(4658, 37435)
        b.change(c.target, 2, ('atk',))
        trial_effects.hit(b, c)
        self.assertEqual(c.user.stage('atk'), 2)
        self.assertTrue(c.target.up)
        self.assertTrue(c.user.charges['免异常'])
        b, c = paired(4745, 37860)
        b.change(c.target, 2, ('atk',))
        trial_effects.hit(b, c)
        self.assertFalse(c.target.up)
        self.assertTrue(c.target.value('封属'))
        self.assertNotIn('先制', c.user.effects)

    def test_clear_success_and_count_only(self):
        b, c = paired(4887, 38327)
        c.target.give('测试', 3)
        trial_effects.hit(b, c)
        self.assertFalse(c.target.value('测试'))
        self.assertTrue(all(n == 0 if c.target.skills[k].attack else n > 0 for k, n in c.target.pp.items()))

    def test_pp_sum_each_side(self):
        b, c = paired(4517, 36668)
        b.pp(c.user, -1)
        b.pp(c.target, -2)
        old = c.target.hp
        trial_effects.hit(b, c)
        self.assertEqual(old - c.target.hp, (len(c.user.pp) + len(c.target.pp) * 2) * 10)

    def test_drain_convert_when_immune(self):
        b, c = paired(4635, 37319)
        b.pp(c.target, -99, [next(iter(c.target.pp))])
        c.target.give('免固定', 1)
        old = c.target.hp
        trial_effects.hit(b, c)
        self.assertEqual(old - c.target.hp, 150)

    def test_self_different_ailments(self):
        b, c = paired(4956, 29481)
        trial_effects.hit(b, c)
        self.assertEqual(len(c.user.status), 2)
        self.assertTrue(set(c.user.status) <= {status_name(i) for i in (16, 36, 31, 14)})

    def test_both_purge_no_short_circuit(self):
        b, c = paired(4345, 27902)
        c.user.give('测试', 3)
        c.target.give('测试', 3)
        trial_effects.hit(b, c)
        self.assertFalse(c.user.value('测试'))
        self.assertFalse(c.target.value('测试'))
        self.assertIn('石化', c.user.status)
        self.assertIn('石化', c.target.status)

    def test_cover_threshold(self):
        for n, factor in ((249, 2), (250, 1)):
            b, c = paired(3983, 33902)
            c.user.cover = n
            old = c.target.hp
            trial_effects.hit(b, c)
            self.assertEqual(c.user.cover, 0)
            self.assertEqual(old - c.target.hp, n * factor)

    def test_empower_without_boost_only_purges(self):
        b, c = paired(4834, 38149)
        c.target.give('测试', 2)
        trial_effects.hit(b, c)
        self.assertFalse(c.target.value('测试'))

    def test_removes_counters_before_recovery(self):
        b, c = paired(4496, 28283)
        trial_effects.hit(b, c)
        self.assertTrue(c.target.value('封攻'))
        b, c = paired(3983, 29193)
        c.user.hp = 5
        trial_effects.hit(b, c)
        self.assertEqual(c.user.hp, c.user.maxhp)

    def test_2587_does_not_fake_lethality(self):
        b, c = paired(4956, 38597)
        c.target.status.update(烧伤=5, 麻痹=3)
        trial_effects.hit(b, c)
        self.assertFalse(c.target.status)
        self.assertTrue(c.target.value('停动'))
        self.assertGreater(c.target.hp, 0)

    def test_seerapi_pinned_new_clause_signatures(self):
        from tests.pvp.test_december_effects import supported
        from pvp import trial_returns

        for e, (_, seq, rows) in trial_returns.RULES.items():
            for mid, ar in rows.items():
                with self.subTest(mid=mid, e=e):
                    self.assertTrue(supported(mid, e))
                    self.assertFalse(supported(mid, e, 10))
                    self.assertIsNone(trial_returns.compile_clause(mid, e, ar + (1,)))
