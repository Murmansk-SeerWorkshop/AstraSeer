"""Direct rule-5 branches, isolated from both old and future trial dispatch."""
import unittest
from unittest.mock import patch

from pvp.engine import Battle
from pvp.state import CONTROL, WEAK, Cast
from pvp import soul_group_a_tail as group


def battle(mark, *, enemies=(2724,)):
    uid = group.MARKS[mark][0]
    b = Battle([dict(uid=uid, soul=mark, panel={'hp': 901}), 3022],
               [dict(uid=i, panel={'hp': 1200}) for i in enemies],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, *, attack=True, **options):
    move = next(m for m in u.skills.values() if m.attack == attack)
    return Cast(u, v, move, True, **options)


class Sarika(unittest.TestCase):
    def test_defenses_and_speed_only(self):
        for mark in (928, 1474):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                group.start(b, u, v)
                for key in u.stages:
                    amount = int(key in ('def', 'spd', 'spe'))
                    self.assertEqual((u.stages[key], v.stages[key]), (amount, -amount))

    def test_immunity_and_stage_caps_are_independent(self):
        for mark in (928, 1474):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                u.stages['def'] = 6
                v.give('免弱化', 1)
                group.start(b, u, v)
                self.assertEqual((u.stages['def'], u.stages['spd'], v.down), (6, 1, 0))
                v.effects.clear()
                v.hp = 0
                group.start(b, u, v)
                self.assertEqual((u.stages['spd'], v.down), (2, 0))


class Demon(unittest.TestCase):
    def test_first_control_later_random_and_immunity(self):
        b, u, v = battle(968)
        with patch.object(b.rng, 'choice', side_effect=('疲惫', '中毒', '烧伤')) as choose:
            group.enter(b, u, v)
            choose.assert_called_once_with(CONTROL)
            self.assertEqual(v.status, {'疲惫': 2})
            u.entries = 2
            group.enter(b, u, v)
            self.assertEqual(tuple(choose.call_args.args[0]), (*CONTROL, *sorted(WEAK)))
            self.assertEqual(v.status['中毒'], 2)
            v.give('免异常', 1)
            group.after_attack(b, cast(u, v, damage=281))
            self.assertNotIn('烧伤', v.status)
            self.assertEqual(choose.call_count, 3)
            v.hp = 0
            group.enter(b, u, v)
            group.after_attack(b, cast(u, v, damage=281))
            self.assertEqual(choose.call_count, 3)

    def test_above_but_not_at_threshold_attempts_an_ailment(self):
        b, u, v = battle(968)
        state = b.rng.getstate()
        for fields in (dict(damage=0), dict(damage=280), dict(damage=281, invalid=True),
                       dict(damage=279, missed=True), dict(damage=281, attack=False)):
            group.after_attack(b, cast(u, v, **fields))
        self.assertEqual((u.effects, v.status, b.rng.getstate()), ({}, {}, state))
        group.after_attack(b, cast(u, v, damage=281))
        self.assertEqual(len(v.status), 1)
        self.assertIn(next(iter(v.status)), set(CONTROL) | WEAK)

    def test_one_turn_attack_priority_and_crit_pure_preview(self):
        b, u, v = battle(968)
        group.after_attack(b, cast(u, v, damage=279))
        for turn, expected in ((1, 0), (2, 1), (3, 0)):
            b.turn = u.turn = turn
            u.reset_turn()
            for attack in (False, True):
                c = cast(u, v, attack=attack)
                before = b.snapshot(), b.rng.getstate()
                value = expected if attack else 0
                for _ in range(2):
                    self.assertEqual(group.priority_bonus(b, u, c.id), value)
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
                group.prepare(b, c)
                self.assertEqual(c.crit, bool(value))


class Hakensa(unittest.TestCase):
    def test_first_entry_counts_both_dragon_types_and_fallen_slots_once(self):
        b, u, v = battle(1756, enemies=(2724, 3022, 3724))
        b.teams[1][1].hp = 0
        b.teams[1][1].out = True
        group.enter(b, u, v)
        self.assertEqual(u.memory['黯龙余恨'], 20)
        b.turn = 8
        group.start(b, u, v)
        self.assertEqual(u.memory['堕龙残怨'], 8)
        u.reset_field()
        u.entries += 1
        group.enter(b, u, v)
        self.assertEqual((u.memory['黯龙余恨'], u.memory['堕龙残怨']), (20, 8))
        b.turn = 45
        group.start(b, u, v)
        self.assertEqual((u.memory['黯龙余恨'], u.memory['堕龙残怨']), (20, 30))

    def test_dragon_cap_and_ordinary_damage_bonus_once_per_turn(self):
        b, u, v = battle(1756, enemies=(3022, 3724, 4186, 4288, 4618, 4712))
        group.enter(b, u, v)
        group.start(b, u, v)
        self.assertEqual((u.memory['黯龙余恨'], u.memory['堕龙残怨']), (50, 0))
        u.temp['增伤'] = .25
        group.prepare(b, cast(u, v, attack=False))
        group.prepare(b, cast(u, v, invalid=True))
        self.assertEqual(u.temp['增伤'], .25)
        for _ in range(2):
            group.prepare(b, cast(u, v))
            self.assertAlmostEqual(u.temp['增伤'], 1.25)
        b, u, v = battle(999, enemies=(3022,))
        group.enter(b, u, v)
        group.start(b, u, v)
        group.prepare(b, cast(u, v))
        self.assertEqual((u.memory['黯龙余恨'], u.memory['堕龙残怨'], u.temp['增伤']), (0, 0, 0))

    def test_heal_and_percentage_based_on_actual_gain(self):
        for mark in (999, 1756):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                b.set_hp(u, 800, '消耗')
                u.give('禁疗', 1)  # Only skill healing is blocked.
                v.resist['百分比'] = 10
                group.finish(b, u, v)
                self.assertEqual((u.hp, v.hp), (901, 1110))
                report = b.ledger.report(b)
                self.assertEqual(report['events'][-1]['raw'], 101)
                self.assertTrue(all(n['residual'] == 0 for n in report['net']))
                b.set_hp(u, 400, '消耗')
                u.give('受疗降低', 1, 50)
                group.finish(b, u, v)
                self.assertEqual((u.hp, v.hp), (550, 975))

    def test_equal_hp_strict_threshold_and_next_turn_priority(self):
        for mark, layers, gain, priority in (
                (999, 0, 0, 1), (1756, 30, 0, 1), (1756, 31, 300, 2)):
            for equal in (True, False):
                with self.subTest(mark=mark, layers=layers, equal=equal):
                    b, u, v = battle(mark)
                    u.hp, v.hp = 500, 500 if equal else 400
                    if layers:
                        u.memory['黯龙余恨'] = 20
                        u.memory['堕龙残怨'] = layers-20
                    group.finish(b, u, v)
                    self.assertEqual((u.hp, v.hp), (500+gain, (500 if equal else 400)-gain))
                    for turn in (1, 2, 3):
                        b.turn = u.turn = turn
                        u.reset_turn()
                        for mid in u.skills:
                            self.assertEqual(group.priority_bonus(b, u, mid),
                                             priority if turn == 2 and not equal else 0)

    def test_no_new_priority_after_heal_crosses_foe_and_no_dead_target_damage(self):
        b, u, v = battle(1756)
        u.memory['堕龙残怨'] = 31
        u.hp, v.hp = 400, 401
        group.finish(b, u, v)
        self.assertEqual((u.hp, v.hp), (700, 101))
        b.turn = u.turn = 2
        self.assertEqual(group.priority_bonus(b, u, 32587), 0)
        v.hp = 0
        group.finish(b, u, v)
        self.assertEqual((u.hp, v.hp), (901, 0))
        self.assertEqual(b.ledger.report(b)['events'][-1]['kind'], '恢复')
