"""Rules-5 group E. Exercise the hit callbacks with real trial loadouts."""
from functools import partial
import unittest
from unittest.mock import patch

from tests.pvp.test_trial_extra_e import cast, hit


fixture = partial(cast, target=2724, target_hp=2000)


class LateHitEffects(unittest.TestCase):
    def test_1401_roll_only_when_acting_second_and_next_two_turns_on_failure(self):
        for first, roll, immune in ((True, 0, False), (False, .599, False),
                                    (False, .6, False), (False, .2, True)):
            with self.subTest(first=first, roll=roll, immune=immune):
                b, c = fixture(3739, 32664, first=first)
                u, v = c.user, c.target
                if immune:
                    v.give('免异常', 1)
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    self.assertIs(hit(b, c, 1401), not first)
                    self.assertEqual(draw.call_count, int(not first))
                poisoned = not first and roll < .6 and not immune
                self.assertEqual('中毒' in v.status, poisoned)
                self.assertFalse(u.value('必暴'))
                for turn in (2, 3, 4):
                    u.turn = turn
                    self.assertEqual(bool(u.value('必暴')), not first and not poisoned and turn < 4)

    def test_1522_compares_only_attack_loss_before_appending_fixed_damage(self):
        for damage, expected in ((400, 150), (500, 150), (501, 300)):
            b, c = fixture(4808, 38055, damage=damage)
            b.damage(c.user, c.target, c.damage, '攻击')
            b.damage(c.user, c.target, 101, '百分比')
            self.assertIs(hit(b, c, 1522), True)
            self.assertEqual(b.this_fixed, expected)
            self.assertEqual(c.user.temp['造成伤害'], damage+101+expected)

    def test_1524_feedback_heals_only_when_a_stage_reaches_the_target(self):
        for uid, sid in ((4697, 37684), (4872, 38274), (4000, 38422)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            u.hp, u.stages['atk'], u.stages['acc'] = 300, -2, 1
            v.give('免弱化', 1)
            self.assertIs(hit(b, c, 1524), True)
            self.assertEqual((u.hp, u.down, u.up, v.down), (300, 0, 1, 0))
            b.purge(v)
            self.assertIs(hit(b, c, 1524), False)
            u.stages['atk'] = -2
            u.give('锁弱化', 1)
            self.assertIs(hit(b, c, 1524), False)
            b.purge(u)
            self.assertIs(hit(b, c, 1524), True)
            self.assertEqual((u.hp, u.down, v.stages['atk']), (1200, 0, -2))

    def test_1539_strict_threshold_and_conversion_followed_by_purge(self):
        for sid in (33952, 38677):
            b, c = fixture(3994, sid, damage=300)
            v = c.target
            v.give('免弱化', 1)
            self.assertIs(hit(b, c, 1539), False)
            self.assertFalse(c.user.attempts)
            c.damage += 1
            self.assertIs(hit(b, c, 1539), True)
            self.assertIn('麻痹', v.status)
            self.assertTrue(v.value('免弱化'))
            b.cleanse(v)
            b.party[v.side]['星执'] = '麻痹'
            self.assertIs(hit(b, c, 1539), True)
            self.assertIn('星赐', v.status)
            self.assertFalse(v.value('免弱化'))

    def test_1604_restores_all_moves_including_fifth_with_caps_and_no_roll(self):
        b, c = fixture(4622, 37221)
        u = c.user
        before = b.rng.getstate()
        self.assertIs(hit(b, c, 1604), False)
        u.pp[c.id] -= 1
        u.pp[37222] = u.pp[37218] = 0
        self.assertIs(hit(b, c, 1604), True)
        self.assertEqual((u.pp[c.id], u.pp[37222], u.pp[37218]), (5, 2, 2))
        self.assertEqual(b.rng.getstate(), before)

    def test_1641_positive_stage_and_strict_pre_heal_half_hp(self):
        for hp, boost, gain, loss in ((599, 0, 0, 0), (600, 1, 100, 0), (599, 1, 100, 100)):
            b, c = fixture(4163, 34774, damage=201)
            u, v = c.user, c.target
            u.hp, u.stages['spe'] = hp, boost
            self.assertIs(hit(b, c, 1641), bool(boost))
            self.assertEqual((u.hp-hp, v.maxhp-v.hp), (gain, loss))
        b, c = fixture(4163, 34774, damage=201)
        c.user.hp, c.user.stages['spe'] = 599, 1
        c.user.give('禁疗', 1)
        c.target.resist['百分比'] = 20
        self.assertIs(hit(b, c, 1641), True)
        self.assertEqual((c.user.hp, c.target.hp), (599, 1920))

    def test_1697_immunity_checked_before_scale_consumption_not_zero_loss(self):
        b, c = fixture(4275, 35378)
        v = c.target
        v.cover = 300
        self.assertIs(hit(b, c, 1697), False)
        self.assertEqual((v.hp, v.cover), (2000, 0))
        v.resist['百分比'] = 50
        self.assertIs(hit(b, c, 1697), True)
        self.assertEqual(v.hp, 1850)
        b, c = fixture(4275, 35378, target=4500)
        self.assertIs(hit(b, c, 1697), True)
        self.assertEqual((c.target.memory['红色龙鳞'], c.target.hp), (0, 1700))
        self.assertEqual([e['kind'] for e in b.ledger.report(b)['events'][-2:]], ['百分比', '真实'])

    def test_1736_only_move_actually_used_this_turn_and_only_when_acting_second(self):
        for uid, sid, loss in ((4421, 36132, 3), (4515, 36654, 4)):
            b, c = fixture(uid, sid)
            v = c.target
            v.temp['选择编号'] = 12011
            b.execute(v, 17226, True)
            before = v.pp.copy()
            self.assertIs(hit(b, c, 1736), False)
            c.first = False
            self.assertIs(hit(b, c, 1736), True)
            before[17226] -= loss
            self.assertEqual(v.pp, before)
            v.reset_turn()
            v.temp['选择编号'] = 17226
            v.acted = True
            self.assertIs(hit(b, c, 1736), False)
            self.assertEqual(v.pp, before)

    def test_2134_reversal_precedes_1772_for_same_move_and_restores_pp_even_at_full_hp(self):
        b, c = fixture(4902, 38388)
        u, v = c.user, c.target
        u.hp, u.pp[c.id], u.pp[38390] = 250, 0, 1
        v.stages.update(atk=2, spe=-3, acc=1)
        v.give('免弱化', 1)
        self.assertIs(hit(b, c, 2134), False)
        self.assertEqual((u.hp, u.pp[c.id], v.up), (250, 0, 2))
        b.purge(v)
        self.assertIs(hit(b, c, 2134), True)
        self.assertEqual((u.hp, u.pp[c.id], u.pp[38390], v.down), (1200, 10, 10, 3))
        self.assertIs(hit(b, c, 1772), True)
        self.assertEqual(b.this_fixed, 6*15)
        u.pp[c.id], v.stages['acc'] = 0, 1
        self.assertIs(hit(b, c, 2134), True)
        self.assertEqual(u.pp[c.id], 10)
        b, c = fixture(4358, 35814)
        c.target.stages.update(spe=4)
        self.assertIs(hit(b, c, 1772), False)
        c.target.stages.update(acc=-2)
        self.assertIs(hit(b, c, 1772), True)
        self.assertEqual(b.this_fixed, 2*50)

    def test_1822_actual_pp_spent_at_hit_and_single_attack_block(self):
        for left, protected, expected in ((39, 0, 240), (40, 1, 240), (40, 0, 480)):
            b, c = fixture(4902, 38390)
            u, v = c.user, c.target
            u.pp[38388], u.pp[c.id] = left-39, 9
            u.memory['琼华之庇'] = protected
            self.assertIs(hit(b, c, 1822), True)
            self.assertEqual((sum(u.pp.values()), v.maxhp-v.hp), (protected, expected))
            self.assertFalse(b.execute(v, 23977, False).invalid)
            self.assertEqual(b.execute(v, 17226, False).invalid, expected == 480)
            self.assertFalse(b.execute(v, 17226, False).invalid)

    def test_1837_burn_fallback_weakens_only_the_user_unless_protected(self):
        for immune, protected in ((False, False), (True, False), (True, True)):
            b, c = fixture(3954, 36670)
            if immune:
                c.target.give('免异常', 1)
            if protected:
                c.user.give('免弱化', 1)
            self.assertIs(hit(b, c, 1837), not protected)
            self.assertEqual('烧伤' in c.target.status, not immune)
            self.assertEqual((c.user.down, c.target.down), (6 if immune and not protected else 0, 0))

    def test_2173_moves_status_deadlines_and_rolls_pp_once_per_transfer(self):
        b, c = fixture(4761, 29055)
        u, v = c.user, c.target
        u.give('免异常', 2)
        u.status['烧伤'] = 6
        v.status.update(烧伤=3, 星赐=4, 麻痹=2)
        with patch.object(b.rng, 'sample', side_effect=[[17226], [23977], [12011]]) as draws:
            self.assertIs(hit(b, c, 2173), True)
            self.assertIs(hit(b, c, 2173), False)
            self.assertEqual(draws.call_count, 3)
        self.assertEqual(u.status, dict(烧伤=6, 星赐=4, 麻痹=2))
        self.assertFalse(v.status)
        self.assertEqual(v.pp, {17226: 0, 23977: 0, 23976: 1, 12011: 0})
        self.assertFalse(u.attempts)

    def test_2195_locked_rounds_and_two_turn_priority_penalty(self):
        b, c = fixture(4800, 38086)
        v = c.target
        self.assertIs(hit(b, c, 2195), False)
        v.give('锁回合', 1)
        v.give('免异常', 3)
        self.assertIs(hit(b, c, 2195), False)
        v.turn = 2
        self.assertIs(hit(b, c, 2195), True)
        self.assertFalse(v.value('免异常'))
        initial = b.priority(1, 17226)
        for turn in (3, 4, 5):
            v.turn = turn
            self.assertEqual(b.priority(1, 17226), initial - (2 if turn < 5 else 0))

    def test_2207_expiry_evolves_once_without_shortening_foe(self):
        b, c = fixture(4677, 37513)
        u, v = c.user, c.target
        v.status['烧伤'] = 4
        self.assertIs(hit(b, c, 2207), False)
        u.status.update(中毒=4, 渐冻=2)
        self.assertIs(hit(b, c, 2207), True)
        self.assertEqual(u.status, dict(中毒=3, 冰封=4))
        self.assertEqual(v.status, dict(烧伤=4))
