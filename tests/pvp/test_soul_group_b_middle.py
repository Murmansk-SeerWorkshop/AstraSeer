"""Direct rule-5 callback checks, independent of the central registration."""
import unittest

from pvp import soul_group_b_middle as souls
from pvp.engine import Battle
from pvp.state import Cast
from pvp.terms import references


def battle(soul, *bench, seed=1):
    # No automatic rule-5 hooks in the opening, even once registered.
    b = Battle([dict(uid=souls.MARKS[soul][0], soul=soul, panel={'hp': 1200}), *bench],
               [dict(uid=2724, panel={'hp': 3000})], seed=seed, audit=True,
               experimental=True, rules_version=4)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, attack=True, first=True, **kwargs):
    move = next(m for m in u.skills.values() if m.attack == attack)
    return Cast(u, v, move, first, power=move.power, **kwargs)


def advance(u):
    u.turn += 1
    u.reset_turn()


class TrialDarknessAndMaple(unittest.TestCase):
    def test_reviewed_arguments_and_owners(self):
        self.assertEqual(set(souls.MARKS), {1204, 1834, 1218, 1730, 1246, 1253, 2176, 2098, 1260, 2121})
        for soul, (uid, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(soul=soul):
                _, u, _ = battle(soul)
                self.assertEqual((u.uid, u.soul_eid), (uid, eid))
                self.assertEqual(references()['souls'][str(soul)], [eid, list(args)])
                self.assertTrue(active and missing)

    def test_huo_fear_or_drain_at_low_hp_not_half(self):
        for soul in (1204, 1834):
            with self.subTest(soul=soul):
                b, u, v = battle(soul)
                u.hp = 600
                souls.start(b, u, v)
                souls.finish(b, u, v)
                self.assertFalse(u.effects or v.status)
                u.hp = 100
                v.acted = True
                souls.finish(b, u, v)
                self.assertEqual(v.status.get('害怕'), v.turn + 2)
                self.assertEqual((u.hp, v.hp), (100, 3000))
                v.give('免异常', 1)
                v.resist['百分比'] = 20
                u.give('禁疗', 1)
                souls.finish(b, u, v)
                self.assertEqual((u.hp, v.hp), (900, 2200))
                v.hp = 0
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 900)

    def test_huo_1204_reflects_after_normal_end_or_interruption_once(self):
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted):
                b, u, v = battle(1204)
                if interrupted:
                    v.hp = 0
                else:
                    souls.finish(b, u, v)
                    u.hp = 1  # No second check before the status clock finishes.
                souls.after_turn(b, u, v)
                self.assertFalse(v.status)
                v.hp = v.maxhp
                for expected in (True, True, False):
                    advance(u)
                    b.purge(u)
                    self.assertEqual(bool(u.value('弹控')), expected)
                    if expected:
                        self.assertFalse(b.inflict(v, u, '烧伤'))
                        self.assertIn('烧伤', v.status)

    def test_huo_longer_reflection_is_preserved_and_1834_immunity_starts_now(self):
        b, u, v = battle(1204)
        u.give('弹控', 4)
        souls.finish(b, u, v)
        self.assertTrue(u.value('弹控'))
        self.assertEqual(u.effects['弹控'].stop, 5)
        b.purge(u)
        u.give('弹控', 1)
        souls.finish(b, u, v)
        self.assertTrue(u.value('弹控'))
        self.assertEqual(u.effects['弹控'].stop, 4)
        b, u, v = battle(1834)
        souls.start(b, u, v)
        for expected in (True, True, False):
            b.purge(u)
            self.assertEqual(b.immune(u, '异常'), expected)
            advance(u)
        u.hp = 1
        souls.after_turn(b, u, v)
        self.assertFalse(v.status)

    def test_maple_switches_between_crit_and_removal_at_start(self):
        for soul in (1218, 1730):
            with self.subTest(soul=soul):
                b, u, v = battle(soul)
                souls.start(b, u, v)
                b.purge(u)
                b.change(v, 1, ('def',))
                attack, status = cast(u, v), cast(u, v, attack=False)
                souls.prepare(b, attack)
                souls.prepare(b, status)
                self.assertTrue(attack.crit)
                self.assertFalse(status.crit)
                advance(u)
                b.change(v, -1, ('acc',))
                souls.start(b, u, v)
                self.assertEqual((v.up, v.down), (0, 1))
                self.assertIn('烧伤', v.status)
                attack = cast(u, v)
                souls.prepare(b, attack)
                self.assertFalse(attack.crit)

    def test_1730_only_purges_after_removal_then_failed_burn(self):
        for soul in (1218, 1730):
            for locked, converted in ((True, False), (False, True), (False, False)):
                with self.subTest(soul=soul, locked=locked, converted=converted):
                    b, u, v = battle(soul)
                    b.change(v, 2)
                    v.give('增伤', 1)
                    if locked:
                        v.give('锁强化', 1)
                    if converted:
                        b.party[v.side]['星执'] = '烧伤'
                    else:
                        v.give('免异常', 1)
                    souls.start(b, u, v)
                    self.assertEqual(bool(v.up), locked)
                    self.assertEqual(bool(v.value('增伤')), locked or soul == 1218)
                    self.assertEqual('星赐' in v.status, converted)

    def test_maple_pp_and_advanced_heal_only_with_status(self):
        for soul in (1218, 1730):
            with self.subTest(soul=soul):
                b, u, v = battle(soul)
                u.hp = 200
                original = v.pp.copy()
                souls.finish(b, u, v)
                self.assertEqual((u.hp, v.pp), (200, original))
                b.inflict(v, u, '害怕')
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 500 if soul == 1730 else 200)
                self.assertEqual(v.pp, {sid: max(0, n-2) for sid, n in original.items()})


class TrialGuardianAndTeam(unittest.TestCase):
    def test_1246_own_lead_shield_and_three_hp_states(self):
        b, u, v = battle(1246)
        souls.enter(b, u, v)
        self.assertEqual(u.shield, 360)
        souls.start(b, u, v)
        b.purge(u)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertFalse(b.change(u, -1))
        advance(u)
        u.hp = 600
        souls.start(b, u, v)
        self.assertFalse(b.immune(u, '异常') or b.immune(u, '弱化'))
        self.assertEqual(u.shield, 360)
        u.hp = 599
        souls.start(b, u, v)
        self.assertEqual(u.shield, 720)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        self.assertEqual(u.shield, 0)

    def test_2098_last_slot_responds_to_use_and_stops_when_dead(self):
        b, u, v = battle(2098, 4586)
        original = u.pp.copy()
        b.pp(u, -2)
        souls.opponent_used(b, u, cast(v, u, attack=False))
        self.assertEqual(u.pp, {k: n-1 for k, n in original.items()})
        souls.opponent_used(b, u, cast(v, u, missed=True))
        self.assertEqual(u.pp, original)
        b.pp(u, -1)
        b.teams[u.side][-1].hp = 0
        souls.opponent_used(b, u, cast(v, u))
        self.assertEqual(u.pp, {k: n-1 for k, n in original.items()})
        self.assertFalse(b.immune(u, '固定'))
        souls.start(b, u, v)
        self.assertTrue(b.immune(u, '固定'))
        self.assertFalse(b.immune(u, '百分比'))

    def test_2098_first_slot_loss_and_return_preserve_immunity(self):
        b = Battle([2724, 4000, 4586], [2724], experimental=True, rules_version=4)
        b.rules_version = 5
        b.index[0] = 1
        u, v = b.front(0), b.front(1)
        first = b.teams[0][0]
        first.hp = 0
        souls.enter(b, u, v)
        self.assertEqual(b.damage(v, u, 100, '百分比'), 0)
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        u.reset_field()
        first.hp = 1
        souls.enter(b, u, v)
        self.assertTrue(b.immune(u, '百分比'))


class TrialLightning(unittest.TestCase):
    def test_rage_hp_checked_only_at_start_and_additive_bonus_scoped_to_cast(self):
        for soul, rate in ((1253, 50), (2176, 60)):
            for first in (True, False):
                with self.subTest(soul=soul, first=first):
                    b, u, v = battle(soul)
                    souls.start(b, u, v)
                    u.hp = 401
                    u.temp['增伤'] = .25
                    attack = cast(u, v, first=first)
                    souls.prepare(b, attack)
                    self.assertAlmostEqual(u.temp['增伤'], .25 + rate*(2 if first else 1)/100)
                    b.strike(attack)
                    self.assertGreater(attack.damage, 0)
                    hp = v.hp
                    souls.after_attack(b, attack)
                    souls.used(b, attack)
                    self.assertEqual((v.hp, u.temp['增伤']), (hp, .25))
                    advance(u)
                    u.hp = 600
                    souls.start(b, u, v)
                    attack = cast(u, v, damage=50)
                    souls.prepare(b, attack)
                    souls.after_attack(b, attack)
                    self.assertEqual((v.hp, u.temp['增伤']), (hp, 0))

    def test_rage_low_hp_uses_current_loss_only_on_positive_attack_damage(self):
        for soul, rate in ((1253, 50), (2176, 60)):
            for first in (True, False):
                with self.subTest(soul=soul, first=first):
                    b, u, v = battle(soul)
                    u.hp = 100
                    souls.start(b, u, v)
                    u.hp = 801
                    for bad in (dict(damage=0), dict(invalid=True, damage=1),
                                dict(missed=True, damage=1), dict(attack=False, damage=1)):
                        souls.after_attack(b, cast(u, v, **bad))
                    self.assertEqual(v.hp, 3000)
                    attack = cast(u, v, first=first, damage=100)
                    souls.after_attack(b, attack)
                    self.assertEqual(v.hp, 3000 - 399*rate*(2 if first else 1)//100)

    def test_1253_first_attack_crit_and_extra_damage_roll_on_return(self):
        for seed, success in ((1, True), (2, False)):
            with self.subTest(seed=seed):
                b, u, v = battle(1253, seed=seed)
                for entry in (1, 2):
                    u.entries = entry
                    u.reset_field()
                    souls.enter(b, u, v)
                    for kwargs in (dict(attack=False), dict(missed=True), dict(invalid=True)):
                        bad = cast(u, v, **kwargs)
                        souls.prepare(b, bad)
                        self.assertFalse(bad.crit)
                    attack = cast(u, v, damage=201)
                    souls.prepare(b, attack)
                    self.assertEqual(attack.crit, entry == 1 or success)
                    hp = v.hp
                    souls.after_attack(b, attack)
                    self.assertEqual(hp-v.hp, 100 if attack.crit else 0)
                    second = cast(u, v, damage=201)
                    souls.prepare(b, second)
                    self.assertFalse(second.crit)
                self.assertEqual(len(b.rng.draws), 1)

    def test_2176_entry_thresholds_and_reset(self):
        b, u, v = battle(2176, 4586)
        ally = b.teams[0][-1]
        original = v.element, ally.element
        for entry in range(1, 8):
            u.reset_field()
            u.entries = entry
            souls.enter(b, u, v)
            self.assertEqual(u.memory['狂怒之雷'], min(6, entry))
            self.assertEqual(u.element, '电' if entry >= 6 else '电战斗')
            self.assertEqual((v.element, ally.element), original)
            self.assertEqual(u.charges['狂怒必暴'], 1 + min(6, entry)//3)
            for n in range(4):
                attack = cast(u, v)
                souls.prepare(b, attack)
                self.assertEqual(attack.crit, entry >= 6 or n < 1 + entry//3)

    def test_1260_entry_paralysis_and_low_hp_fallback(self):
        b, u, v = battle(1260)
        souls.enter(b, u, v)
        attack = cast(u, v, damage=1)
        souls.prepare(b, attack)
        souls.after_attack(b, attack)
        self.assertIn('麻痹', v.status)
        b.cleanse(v)
        attack = cast(u, v, damage=1)
        souls.prepare(b, attack)
        souls.after_attack(b, attack)
        self.assertNotIn('麻痹', v.status)
        v.give('免异常', 1)
        u.hp = 600
        souls.finish(b, u, v)
        self.assertTrue(v.value('免异常'))
        u.hp = 599
        souls.finish(b, u, v)
        self.assertFalse(v.value('免异常'))

    def test_1260_high_hp_random_boost_lasts_one_turn(self):
        b, u, v = battle(1260)
        souls.finish(b, u, v)
        for expected in (0, .58, 0):  # Random(1).randint(50, 100) = 58.
            b.purge(u)
            attack = cast(u, v)
            souls.prepare(b, attack)
            self.assertAlmostEqual(u.temp['增伤'], expected)
            souls.used(b, attack)
            advance(u)

    def test_2121_entry_stacks_only_spend_on_attacks_and_immunity_triggers_late_purge(self):
        b, u, v = battle(2121)
        souls.enter(b, u, v)
        souls.start(b, u, v)
        self.assertEqual(v.memory['荣光之裁'], 1)
        v.give('免异常', 1)
        b.change(v, 1)
        b.inflict(v, u, '烧伤')
        souls.used(b, cast(u, v, attack=False))
        self.assertEqual(u.charges['神圣之霆'], 1)
        souls.used(b, cast(u, v, damage=100))
        self.assertEqual((u.charges['神圣之霆'], v.memory['荣光之裁']), (0, 2))
        souls.finish(b, u, v)
        self.assertTrue(v.up and u.status and v.effects)
        souls.after_turn(b, u, v)
        self.assertFalse(v.up or u.status or v.effects)
        for expected in (.5, 0):
            attack = cast(u, v)
            souls.prepare(b, attack)
            self.assertEqual(u.temp['增伤'], expected)
            souls.used(b, attack)

    def test_2121_entry_after_success_and_unrelated_failed_reapplication(self):
        b, u, v = battle(2121)
        souls.enter(b, u, v)
        souls.start(b, u, v)
        souls.used(b, cast(u, v, damage=100))
        self.assertIn('麻痹', v.status)
        u.hp = 599
        b.change(v, 1)
        souls.finish(b, u, v)
        souls.after_turn(b, u, v)
        self.assertTrue(v.up)  # Same duration is not proof of immunity.
        u.reset_field()
        souls.enter(b, u, v)
        self.assertEqual((u.charges['神圣之霆'], v.memory['荣光之裁']), (2, 3))

    def test_2121_only_new_paralysis_and_living_targets(self):
        for new in (True, False):
            b, u, v = battle(2121)
            u.hp = 600
            if not new:
                b.inflict(v, u, '麻痹', turns=2)
            souls.start(b, u, v)
            if new:
                b.inflict(v, u, '麻痹')
            b.change(v, 1)
            souls.finish(b, u, v)
            self.assertNotIn('麻痹', v.status)
            v.hp = 0
            souls.after_turn(b, u, v)
            self.assertEqual(bool(u.status), not new)
            self.assertTrue(v.up)

    def test_2121_six_charges_persist_and_do_not_follow_a_switched_target(self):
        b, u, v = battle(2121)
        u.memory['神圣之霆增量'] = 5
        souls.enter(b, u, v)
        stale = cast(u, v, damage=1)
        v.entries += 1
        souls.used(b, stale)
        self.assertFalse(v.status)
        souls.used(b, cast(u, v, damage=1))
        self.assertIn('麻痹', v.status)
        self.assertEqual(u.charges['神圣之霆'], 6)
        self.assertEqual((u.memory['神圣之霆增量'], v.memory['荣光之裁']), (5, 3))
