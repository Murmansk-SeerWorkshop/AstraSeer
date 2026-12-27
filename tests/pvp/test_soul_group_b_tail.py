"""Rules-5 callback tests independent of when the central router is installed."""
import unittest
from unittest.mock import patch

from pvp import Battle, soul_group_b_tail as soul
from pvp.state import Cast


def fixture(mark):
    row = dict(uid=soul.MARKS[mark][0], soul=mark, panel={'hp': 1200})
    # Skip any centrally installed rule-5 opening hooks in this direct fixture.
    b = Battle([row], [row], experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    u, v = b.front(0), b.front(1)
    return b, u, v


def next_turn(b, u, v):
    b.turn += 1
    for p in (u, v):
        p.stay += 1
        p.turn = b.turn
        p.reset_turn()


class Source(unittest.TestCase):
    def test_collapse_threshold_and_both_clocks(self):
        for damage, key in ((300, '封属'), (301, '封攻')):
            with self.subTest(damage=damage):
                b, u, v = fixture(2139)
                b.set_hp(u, 100, '消耗')
                v.cover = 500
                u.give('禁疗', 2)
                soul.used(b, Cast(u, v, u.skills[35285], True, damage=damage))
                self.assertEqual((u.hp, v.hp, v.cover), (340, 1080, 500))
                self.assertTrue(v.value(key))
                self.assertFalse(any(t['residual'] for t in b.ledger.report(b)['net']))
                next_turn(b, u, v)
                self.assertTrue(v.value(key))
                next_turn(b, u, v)
                self.assertFalse(v.value(key))

    def test_zero_is_an_attack_use_but_a_status_move_is_not(self):
        for kwargs in ({'missed': True}, {'invalid': True}, {'damage': 0}):
            b, u, v = fixture(2139)
            soul.used(b, Cast(u, v, u.skills[27680], False))
            self.assertFalse(v.effects)
            soul.used(b, Cast(u, v, u.skills[35285], False, **kwargs))
            self.assertEqual((v.value('封属'), v.hp), (1, 1200))
            self.assertFalse(b.ledger.report(b)['events'])

    def test_collapse_respects_fall_and_longer_seal(self):
        b, u, v = fixture(2139)
        v.give('封攻', 4)
        soul.used(b, Cast(u, v, u.skills[35285], True, damage=400))
        self.assertEqual(v.effects['封攻'].stop, 5)
        v.hp = 0
        v.effects.clear()
        soul.used(b, Cast(u, v, u.skills[35285], True, damage=301))
        self.assertFalse(v.effects)

    def test_barrier_pp_only_after_turn_and_capped_by_move(self):
        b, u, v = fixture(2139)
        b.pp(u, -99)
        soul.opponent_used(b, u, Cast(v, u, v.skills[27680], False))
        soul.after_turn(b, u, v)
        self.assertFalse(any(u.pp.values()))
        soul.opponent_used(b, u, Cast(v, u, v.skills[35285], False, damage=300))
        self.assertFalse(any(u.pp.values()))
        soul.after_turn(b, u, v)
        self.assertEqual(u.pp, {35285: 8, 27680: 2, 27681: 2, 35287: 2, 38515: 2})
        self.assertFalse(v.effects)
        soul.opponent_used(b, u, Cast(v, u, v.skills[35285], False, damage=301))
        soul.after_turn(b, u, v)
        self.assertEqual((u.pp[35285], v.value('降先制')), (8, 0))
        next_turn(b, u, v)
        self.assertEqual(v.value('降先制'), 1)


class Wheel(unittest.TestCase):
    def test_constant_one_no_stacking_and_constant_two_skill_healing_only(self):
        b, u, v = fixture(1499)
        u.shield, u.cover = 125, 320
        with patch.object(b.rng, 'randrange', return_value=0):
            soul.start(b, u, v)
        self.assertEqual((u.shield, u.cover, u.up), (200, 320, 6))
        self.assertFalse(v.value('禁疗'))
        next_turn(b, u, v)
        with patch.object(b.rng, 'randrange', return_value=1):
            soul.start(b, u, v)
        self.assertEqual(list(v.pp.values()).count(0), 1)
        v.hp = 200
        self.assertEqual((b.heal(v, 100), b.heal(v, 100, skill=False)), (0, 100))
        next_turn(b, u, v)
        self.assertFalse(v.value('禁疗'))

    def test_boundary_one_or_two_and_active_switch(self):
        for choice, changed in ((0, False), (1, False), (1, True)):
            b, u, v = fixture(1499)
            u.hp = 100
            with patch.object(b.rng, 'randrange', return_value=0):
                soul.start(b, u, v)
            v.temp['已切换'] = int(changed)
            with patch.object(b.rng, 'randrange', return_value=choice) as roll:
                soul.finish(b, u, v)
            self.assertEqual(roll.call_count, int(not changed))
            self.assertEqual((v.down, u.hp), (6 if not choice or changed else 0, 500 if choice else 100))
            self.assertEqual(soul.priority_bonus(b, u, 27723), 0)
            next_turn(b, u, v)
            self.assertEqual(soul.priority_bonus(b, u, 27723), choice)
            self.assertEqual(soul.priority_bonus(b, u, 35375), choice)


class Totem(unittest.TestCase):
    def test_three_distinct_blessings_on_first_turn(self):
        b, u, v = fixture(1509)
        soul.enter(b, u, v)
        u.status = {'麻痹': 4, '烧伤': 4}
        u.stages['def'] = -1
        u.pp[35439] = 0
        u.hp = 100
        soul.finish(b, u, v)
        self.assertEqual((u.status, u.hp, u.pp[35439]), ({'烧伤': 4}, 400, 1))
        self.assertEqual((u.shield, u.cover, v.value('失先')), (0, 0, 0))
        next_turn(b, u, v)
        soul.start(b, u, v)
        self.assertEqual((u.shield, u.cover), (300, 300))
        self.assertEqual((v.value('失先'), v.value('禁换'), v.value('降先制')), (1, 1, 1))
        self.assertTrue(b.purge(v))
        self.assertEqual((v.value('失先'), v.value('禁换')), (1, 0))
        u.status['害怕'] = 4
        u.pp[35439] = 0
        soul.finish(b, u, v)
        self.assertIn('害怕', u.status)
        self.assertEqual((u.hp, u.pp[35439]), (700, 1))
        next_turn(b, u, v)
        self.assertFalse(v.value('禁换') or v.value('失先') or v.value('降先制'))

    def test_fifth_zero_excluded_late_trigger_and_release(self):
        b, u, v = fixture(1509)
        soul.enter(b, u, v)
        u.pp[35442] = 0
        soul.finish(b, u, v)
        self.assertFalse(v.effects)
        self.assertFalse(u.pp[35442])
        next_turn(b, u, v)
        u.pp[35439] = 0
        soul.finish(b, u, v)
        self.assertNotIn('失先', v.effects)
        self.assertFalse(u.pp[35439])
        next_turn(b, u, v)
        soul.start(b, u, v)
        self.assertEqual(u.shield, 300)
        soul.used(b, Cast(u, v, u.skills[35442], False, hit_muted=True))
        next_turn(b, u, v)
        soul.start(b, u, v)
        self.assertEqual(u.shield, 600)
        soul.used(b, Cast(u, v, u.skills[35442], False))
        next_turn(b, u, v)
        soul.start(b, u, v)
        self.assertEqual(u.shield, 600)

    def test_return_during_and_after_two_off_field_turns(self):
        for turns, shield in ((1, 300), (2, 0)):
            b, u, v = fixture(1509)
            soul.enter(b, u, v)
            u.pp[35439] = 0
            soul.finish(b, u, v)
            next_turn(b, u, v)
            soul.start(b, u, v)
            u.reset_field()
            u.entries += 1
            u.turn = b.turn = b.turn + turns
            soul.enter(b, u, v)
            soul.start(b, u, v)
            self.assertEqual(u.shield, shield)


class Nyx(unittest.TestCase):
    def test_first_turn_only_in_both_versions(self):
        for mark in (1555, 1735):
            b, u, v = fixture(mark)
            v.stages['spe'] = 1
            soul.start(b, u, v)
            self.assertFalse(v.value('封属'))
            self.assertEqual(b.damage(v, u, 100, '攻击'), 50)
            for kind in ('固定', '百分比'):
                self.assertEqual(b.damage(v, u, 100, kind), 50 if mark == 1735 else 100)
            next_turn(b, u, v)
            soul.start(b, u, v)
            self.assertEqual(v.value('封属'), 1)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
            next_turn(b, u, v)
            self.assertFalse(v.value('封属'))

    def test_equal_and_below_start_hp_are_distinct_for_base_soul(self):
        for mark in (1555, 1735):
            for loss in (0, 1):
                b, u, v = fixture(mark)
                u.hp = 500
                soul.start(b, u, v)
                self.assertFalse(u.effects)
                u.hp -= loss
                soul.finish(b, u, v)
                self.assertEqual(u.hp, 500-loss+(400 if loss or mark == 1735 else 0))
                self.assertEqual(v.hp, 800 if mark == 1735 else 1200)
                next_turn(b, u, v)
                self.assertEqual(soul.priority_bonus(b, u, 35660), int(mark == 1735 or not loss))
                self.assertEqual(soul.priority_bonus(b, u, 27862), int(mark == 1735))
                self.assertFalse(v.value('封属'))

    def test_increase_crit_and_advanced_only_silence(self):
        for mark in (1555, 1735):
            b, u, v = fixture(mark)
            u.hp = 500
            soul.start(b, u, v)
            u.hp += 1
            soul.finish(b, u, v)
            next_turn(b, u, v)
            c = Cast(u, v, u.skills[35660], False)
            soul.prepare(b, c)
            self.assertTrue(c.crit)
            self.assertEqual(v.down, 6 if mark == 1735 else 0)
            soul.used(b, c)
            self.assertNotIn('沉默', v.status)
            soul.used(b, Cast(u, v, u.skills[27862], False))
            self.assertEqual('沉默' in v.status, mark == 1735)
            next_turn(b, u, v)
            c = Cast(u, v, u.skills[35660], True)
            soul.prepare(b, c)
            self.assertFalse(c.crit)

    def test_midturn_reentry_has_no_start_snapshot(self):
        for mark in (1555, 1735):
            b, u, v = fixture(mark)
            soul.start(b, u, v)
            u.reset_field()
            u.entries += 1
            u.hp -= 1
            soul.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (1199, 1200))
            self.assertFalse(u.effects)


class RandomStages(unittest.TestCase):
    def test_compare_current_hp_and_draw_distinct_stages(self):
        for hp, count in ((1199, 3), (1200, 2)):
            b, u, v = fixture(1569)
            u.hp = hp
            soul.start(b, u, v)
            self.assertEqual((u.up, sum(u.stages.values()), v.up), (count, count, 0))
            self.assertTrue(b.rng.draws)
            u.stages = dict.fromkeys(u.stages, 6)
            soul.start(b, u, v)
            self.assertEqual(set(u.stages.values()), {6})
