"""Direct rule-5 callback probes. The opening uses v4 to bypass central dispatch."""
import unittest

from pvp import Battle, attack_rules, soul_group_a_middle as souls
from pvp.soul_terms import _verified
from pvp.state import Cast


def battle(mark, *, seed=1):
    uid = souls.MARKS[mark][0]
    b = Battle([dict(uid=uid, soul=mark, panel={'hp': 1200}), 2724],
               [dict(uid=2724, panel={'hp': 1200}), 2987],
               seed=seed, experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, *, attack=True, **kwargs):
    move = next(m for m in u.skills.values() if m.attack == attack)
    return Cast(u, v, move, first=True, power=move.power, **kwargs)


class MiddleMarks(unittest.TestCase):
    def test_bindings(self):
        self.assertEqual(set(souls.MARKS), {718, 722, 2093, 752, 1209, 782, 804, 1736})
        for mark, (owner, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                self.assertEqual((u.uid, u.soul_eid), (owner, eid))
                self.assertEqual(_verified(mark, eid, args), args)
                self.assertTrue(active and missing)
                self.assertEqual(souls.priority_bonus(b, u, -1), 0)

    def test_718_counts_kinds_at_start_and_only_positive_attacks(self):
        b, u, v = battle(718)
        v.stages.update(atk=4, spe=1, acc=-1)
        souls.start(b, u, v)
        b.clear_stages(v)
        c = cast(u, v)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
        souls.after_attack(b, c)
        souls.after_attack(b, cast(u, v, attack=False, damage=60))
        self.assertEqual(v.hp, 1200)
        souls.after_attack(b, cast(u, v, damage=1))
        self.assertEqual(v.hp, 1070)
        self.assertFalse(v.status)
        b.switch(0, 1)
        b.switch(0, 0)
        souls.after_attack(b, cast(u, v, damage=1))
        self.assertEqual(v.hp, 1070)

    def test_718_unboosted_priority_and_paralysis_probability(self):
        for seed, expected in ((1, True), (2, False)):
            b, u, v = battle(718, seed=seed)
            souls.start(b, u, v)
            v.hp = 600
            v.stages['spe'] = 2
            c = cast(u, v, damage=1)
            self.assertEqual(souls.priority_bonus(b, u, c.id), 1)
            self.assertEqual(souls.priority_bonus(b, u, cast(u, v, attack=False).id), 0)
            souls.after_attack(b, c)
            self.assertEqual('麻痹' in v.status, expected)
            self.assertEqual(v.hp, 600)

    def test_718_rescue_once_both_thresholds_and_three_casts_across_switch(self):
        b, u, v = battle(718)
        u.hp = 400
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 400)
        u.hp = v.hp = 399
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 399)
        v.hp = 400
        u.stages.update(atk=-2, spa=2)
        b.inflict(v, u, '中毒')
        v.shield, v.cover = 100, 20
        v.give('先制', 2)
        v.give('必暴', 2, removable=False)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.up, u.down, u.status), (1200, 1, 0, {}))
        self.assertEqual((v.shield, v.cover, v.value('先制'), v.value('必暴')), (0, 20, 0, 1))
        b.switch(0, 1)
        b.switch(0, 0)
        for i in range(4):
            c = cast(u, v, attack=i != 1)
            for _ in range(2):
                self.assertEqual(souls.priority_bonus(b, u, c.id), 3 if i < 3 else 0)
            souls.prepare(b, c)
            self.assertEqual(c.multiplier, 2 if i in (0, 2) else 1)
            souls.used(b, c)
        u.hp = 1
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 1)

    def test_722_snapshot_and_healing_uses_actual_gain(self):
        b, u, v = battle(722)
        v.hp = 1100
        b.inflict(u, v, '中毒')
        souls.start(b, u, v)
        b.cleanse(v)
        u.hp = 1099
        c = cast(u, v)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 1)
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v, attack=False).id), 0)
        souls.prepare(b, c)
        self.assertEqual(u.temp['增伤'], .5)
        souls.used(b, c)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, v.hp), (1200, 999))
        self.assertEqual(v.status, {'麻痹': 4, '烧伤': 5})

    def test_722_2093_equal_hp_no_start_or_finish_bonus(self):
        for mark in (722, 2093):
            b, u, v = battle(mark)
            souls.start(b, u, v)
            c = cast(u, v)
            self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
            souls.prepare(b, c)
            self.assertEqual(u.temp['增伤'], 0)
            souls.finish(b, u, v)
            self.assertFalse(u.status or v.status or u.charges)

    def test_722_paralysis_conversion_counts_as_failure_and_attack_charge(self):
        b, u, v = battle(722)
        u.hp = 500
        b.party[v.side]['星执'] = '麻痹'
        souls.start(b, u, v)
        souls.finish(b, u, v)
        self.assertIn('星赐', v.status)
        self.assertNotIn('烧伤', v.status)
        self.assertEqual((u.hp, v.hp), (500, 1200))
        for attack, priority in ((False, 0), (True, 2), (True, 2), (True, 0)):
            c = cast(u, v, attack=attack)
            self.assertEqual(souls.priority_bonus(b, u, c.id), priority)
            souls.used(b, c)

    def test_2093_thunder_success_failure_and_conversion(self):
        b, u, v = battle(2093)
        v.hp = 1000
        souls.start(b, u, v)
        c = cast(u, v)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 1)
        souls.prepare(b, cast(u, v, attack=False))
        self.assertFalse(u.status)
        souls.prepare(b, c)
        self.assertEqual((u.status['雷解'], u.charges['九劫之痕']), (4, 1))
        souls.prepare(b, cast(u, v))
        self.assertEqual((v.status['焚烬'], u.charges['九劫之痕']), (4, 1))
        u.status.update(中毒=2, 烧伤=4, 麻痹=2)
        souls.turn_end(b, u, v)
        self.assertEqual(u.status, {'雷解': 5, '麻痹': 2})

    def test_2093_paralysis_failure_grants_capped_flame_and_converts_attached(self):
        b, u, v = battle(2093)
        u.hp = 200
        v.give('免异常', 1)
        v.status.update(星赐=7, 冰封=2)
        for _ in range(4):
            souls.finish(b, u, v)
        self.assertEqual(u.charges['百炼之炎'], 3)
        self.assertNotIn('烧伤', v.status)
        souls.turn_end(b, u, v)
        self.assertEqual(v.status, {'烧伤': 5, '冰封': 2})
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 600)
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 0)

    def test_2093_after_turn_no_burn_grants_two_attack_uses(self):
        b, u, v = battle(2093)
        u.hp = 300
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 300)
        for attack, expected in ((False, 0), (True, 2), (True, 2), (True, 0)):
            c = cast(u, v, attack=attack)
            self.assertEqual(souls.priority_bonus(b, u, c.id), expected)
            souls.used(b, c)
            self.assertEqual('焚烬' in v.status, bool(expected))
            b.cleanse(v)
        souls.finish(b, u, v)
        self.assertEqual(v.status, {'麻痹': 5, '烧伤': 5})

    def test_752_1209_ordinary_and_extra_bonus_ignore_is_removable(self):
        for mark, increase in ((752, .5), (1209, .6)):
            for hp, extra in ((1200, 1), (1199, 1.25)):
                with self.subTest(mark=mark, hp=hp):
                    b, u, v = battle(mark)
                    u.hp = hp
                    u.temp['增伤'] = .25
                    souls.prepare(b, cast(u, v, attack=False))
                    souls.prepare(b, cast(u, v, missed=True))
                    self.assertEqual((u.temp['增伤'], u.value('无视强化')), (.25, 0))
                    c = cast(u, v)
                    v.stages['def'] = 3
                    souls.prepare(b, c)
                    self.assertEqual(u.temp['增伤'], .25 + increase)
                    self.assertEqual(c.multiplier, extra)
                    self.assertEqual(attack_rules.stats(c, 'atk', 'def')[1], v.base['def'])
                    self.assertTrue(b.purge(u))
                    self.assertGreater(attack_rules.stats(c, 'atk', 'def')[1], v.base['def'])
                    self.assertEqual(v.stages['def'], 3)
                    souls.used(b, c)
                    self.assertEqual(u.temp['增伤'], .25)

    def test_752_1209_probabilities_total_damage_and_stale_cast(self):
        # The first draw with seed 10 is between 50% and 60%.
        for mark, seed, loss in ((752, 1, 50), (752, 10, 0), (1209, 10, 50), (1209, 2, 0)):
            b, u, v = battle(mark, seed=seed)
            before = b.rng.getstate()
            souls.after_attack(b, cast(u, v, damage=0))
            souls.after_attack(b, cast(u, v, invalid=True, damage=101))
            self.assertEqual(before, b.rng.getstate())
            c = cast(u, v, damage=101)
            souls.after_attack(b, c)
            self.assertEqual(v.hp, 1200-loss)
            b.switch(1, 1)
            b.switch(1, 0)
            before = b.rng.getstate()
            souls.after_attack(b, c)
            self.assertEqual(before, b.rng.getstate())

    def test_782_recovers_half_lost_only_at_finish(self):
        b, u, v = battle(782)
        u.hp = v.hp = 401
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 401)
        v.hp += 1
        u.give('禁疗', 1)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 800)

    def test_804_1736_strict_thresholds_and_attack_reduction(self):
        for mark, upper in ((804, 600), (1736, 400)):
            for hp in {400, upper, upper + 1}:
                with self.subTest(mark=mark, hp=hp):
                    b, u, v = battle(mark)
                    u.hp = hp
                    souls.start(b, u, v)
                    self.assertFalse(u.value('免攻'))
                    self.assertEqual(b.damage(v, u, 100, '攻击'), 25 if hp > upper else 100)
                    self.assertEqual(b.damage(v, u, 90, '固定'), 90)
                    before = u.hp, v.hp
                    souls.finish(b, u, v)
                    self.assertEqual((u.hp, v.hp), before)

    def test_804_1736_low_hp_guard_and_distinct_finish_effects(self):
        for mark, gain, loss in ((804, 250, 0), (1736, 150, 150)):
            b, u, v = battle(mark)
            u.hp = 399
            v.resist['固定'] = 50
            souls.start(b, u, v)
            b.purge(u)
            mid = cast(v, u).id
            self.assertTrue(b.execute(v, mid, True).invalid)
            u.hp = 650
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (650+gain, 1200-loss))
            b.switch(0, 1)
            b.switch(0, 0)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (650+gain, 1200-loss))
            self.assertFalse(u.value('免攻'))

    def test_804_1736_preserve_599_and_clear_turn_reduction_on_reentry(self):
        for mark in (804, 1736):
            b, u, v = battle(mark)
            u.give('减伤', 3, .6)
            souls.start(b, u, v)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 0)
            self.assertEqual(u.value('减伤'), .6)
            self.assertTrue(b.purge(u))
            self.assertEqual(b.damage(v, u, 100, '攻击'), 25)
            b.switch(0, 1)
            b.switch(0, 0)
            souls.enter(b, u, v)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_804_1736_high_and_low_states_both_expire_next_turn(self):
        for mark in (804, 1736):
            for hp in (399, 1200):
                with self.subTest(mark=mark, hp=hp):
                    b, u, v = battle(mark)
                    u.hp = hp
                    souls.start(b, u, v)
                    u.hp = 400
                    b.turn += 1
                    u.turn = b.turn
                    u.reset_turn()
                    souls.start(b, u, v)
                    self.assertFalse(u.value('免攻'))
                    self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
                    souls.finish(b, u, v)
                    self.assertEqual((u.hp, v.hp), (300, 1200))

    def test_dead_target_no_drain_no_attempt_no_draw(self):
        for mark in (718, 722, 2093, 752, 1209, 782, 1736):
            b, u, v = battle(mark)
            u.hp = 300
            souls.start(b, u, v)
            c = cast(u, v, damage=1200)
            v.hp = 0
            before = b.rng.getstate()
            souls.after_attack(b, c)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp, v.status, u.attempts), (300, 0, {}, []))
            self.assertEqual(before, b.rng.getstate())
