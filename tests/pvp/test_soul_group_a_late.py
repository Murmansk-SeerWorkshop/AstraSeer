"""Direct rule-five callbacks for the 3507–3550 trial owners."""
import unittest

from pvp import Battle, soul_group_a_late as souls
from pvp.state import Cast


def battle(mark, *, allies=(), foes=(), seed=1):
    # Keep opening effects isolated even after central registration.
    uid = souls.MARKS[mark][0]
    left = [dict(uid=uid, soul=mark, panel={'hp': 900})]
    right = [dict(uid=2724, panel={'hp': 900})]
    for team, bench in ((left, allies), (right, foes)):
        team.extend(dict(uid=i, panel={'hp': 900}) for i in bench)
    b = Battle(left, right, seed=seed, experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, attack=True, **kwargs):
    move = next(m for m in u.skills.values() if bool(m.attack) == attack)
    return Cast(u, v, move, True, power=move.power, **kwargs)


class MoonShadow(unittest.TestCase):
    def test_priority_sampled_at_start_for_every_skill(self):
        for mark in (817, 1718):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                souls.start(b, u, v)
                v.status['冰封'] = v.turn + 2
                for mid in u.skills:
                    self.assertEqual(souls.priority_bonus(b, u, mid), 1)
                b.turn += 1
                u.turn = v.turn = b.turn
                u.reset_turn()
                souls.start(b, u, v)
                v.status.clear()
                for mid in u.skills:
                    self.assertEqual(souls.priority_bonus(b, u, mid), 0)

    def test_landed_hit_includes_status_skills_and_zero_red_damage(self):
        for mark in (817, 1718):
            for attack in (False, True):
                with self.subTest(mark=mark, attack=attack):
                    b, u, v = battle(mark)  # first roll < .5
                    v.give('必中', 2)
                    u.hp = 100
                    souls.used(b, cast(u, v, attack))
                    self.assertIn('冰封', v.status)
                    self.assertTrue(v.value('必中'))
                    self.assertEqual((u.hp, v.hp), (100, 600 if attack else 900))

    def test_failed_freeze_purges_then_only_advanced_drains(self):
        for mark in (817, 1718):
            for failure in ('免异常', '转化', '概率'):
                with self.subTest(mark=mark, failure=failure):
                    b, u, v = battle(mark, seed=2 if failure == '概率' else 1)
                    v.give('必中', 2)
                    if failure == '免异常':
                        v.give('免异常', 2)
                    elif failure == '转化':
                        b.party[v.side]['星执'] = '冰封'
                    u.hp, v.cover = 100, 75
                    souls.used(b, cast(u, v))
                    self.assertNotIn('冰封', v.status)
                    self.assertFalse(v.value('必中'))
                    self.assertEqual((u.hp, v.hp), (325, 675) if mark == 1718 else (100, 900))

    def test_trigger_failure_does_not_cancel_independent_frozen_check(self):
        b, u, v = battle(817, seed=2)
        v.status['冰封'] = v.turn + 3
        v.give('先制', 2)
        souls.used(b, cast(u, v))
        self.assertEqual(v.hp, 600)
        self.assertFalse(v.value('先制'))

    def test_unconfirmed_cases_do_not_draw_or_attack_a_stale_target(self):
        for mark in (817, 1718):
            b, u, v = battle(mark)
            before = b.rng.getstate()
            for flag in ('missed', 'invalid', 'hit_muted'):
                souls.used(b, cast(u, v, **{flag: True}))
            c = cast(u, v)
            v.entries += 1
            souls.used(b, c)
            v.hp = 0
            souls.used(b, cast(u, v))
            self.assertEqual(b.rng.getstate(), before)
            self.assertFalse(v.status)


class Reinhardt(unittest.TestCase):
    def test_start_boost_grants_shield_without_deferred_drain(self):
        for mark, amount in ((828, 300), (1985, 400)):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                u.shield = 400
                b.change(u, 1, ('acc',))
                souls.start(b, u, v)
                b.clear_stages(u)
                souls.finish(b, u, v)
                self.assertEqual((u.shield, v.hp), (400 + amount, 900))
                self.assertEqual(v.memory['留魂之蛊'], int(mark == 1985))

    def test_deferred_drain_uses_damage_after_cover_and_never_deletes_shield(self):
        for mark in (828, 1985):
            for shield, expected in ((0, 250), (200, 400), (700, 700)):
                with self.subTest(mark=mark, shield=shield):
                    b, u, v = battle(mark)
                    u.hp, u.shield, v.cover = 100, shield, 50
                    souls.start(b, u, v)
                    b.change(u, 1)
                    b.purge(u)
                    souls.finish(b, u, v)
                    self.assertEqual((u.hp, v.hp, u.shield), (350, 650, expected))
                    self.assertEqual(v.memory['留魂之蛊'], int(mark == 1985 and expected == 400))

    def test_no_stale_drain_on_return_or_on_a_fallen_opponent(self):
        for mark in (828, 1985):
            b, u, v = battle(mark)
            souls.start(b, u, v)
            u.reset_field()
            u.entries += 1
            souls.finish(b, u, v)
            self.assertEqual((u.shield, v.hp), (0, 900))
            souls.start(b, u, v)
            u.shield, v.hp = 400, 0
            souls.finish(b, u, v)
            self.assertEqual((u.shield, v.memory['留魂之蛊']), (400, 0))

    def test_positive_multiple_and_persistent_cap_only(self):
        b, u, v = battle(1985)
        souls.finish(b, u, v)
        self.assertFalse(v.memory['留魂之蛊'])
        v.memory['留魂之蛊'] = 3
        u.shield = 800
        souls.finish(b, u, v)
        v.reset_field()
        souls.finish(b, u, v)
        self.assertEqual(v.memory['留魂之蛊'], 4)

    def test_reflected_drain_cannot_plant_after_death(self):
        b, u, v = battle(1985)
        u.hp, u.shield = 200, 400
        v.give('弹粉', 1)
        souls.start(b, u, v)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.shield, v.hp, v.memory['留魂之蛊']), (0, 400, 900, 0))


class SpiritKing(unittest.TestCase):
    def test_first_entry_purge_then_fear_and_single_attack_seal(self):
        b, u, v = battle(847)
        v.give('必中', 2)
        souls.enter(b, u, v)
        self.assertNotIn('害怕', v.status)
        self.assertNotIn('必中', v.effects)
        souls.start(b, u, v)
        self.assertIn('害怕', v.status)
        v.status.clear()
        self.assertTrue(b.execute(v, cast(v, u).id, True).invalid)
        self.assertFalse(v.charges['封攻'])
        v.give('必中', 2)
        u.entries += 1
        souls.enter(b, u, v)
        self.assertTrue(v.value('必中'))
        self.assertFalse(v.charges['封攻'])

    def test_no_fear_without_purge_or_if_same_turn_start_has_passed(self):
        for late in (False, True):
            b, u, v = battle(847)
            if late:
                v.give('必中', 2)
            v.charges['封攻'] = 2
            souls.enter(b, u, v)
            self.assertEqual(v.charges['封攻'], 2)
            if late:
                u.turn += 1
                u.reset_turn()
            souls.start(b, u, v)
            self.assertNotIn('害怕', v.status)

    def test_strict_half_and_delayed_heal(self):
        for hp in (449, 450, 451):
            with self.subTest(hp=hp):
                b, u, v = battle(847)
                u.hp = hp
                u.give('必中', 3)
                souls.start(b, u, v)
                self.assertEqual(b.purge(u), hp <= 450)
                self.assertEqual(bool(u.value('必中')), hp > 450)
                u.hp = 500
                for mid in u.skills:
                    self.assertEqual(souls.priority_bonus(b, u, mid), int(hp < 450))
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 800 if hp < 450 else 500)


class Emperor(unittest.TestCase):
    def test_entry_ward_survives_purge_and_only_blocks_named_kinds(self):
        b, u, v = battle(849)
        self.assertFalse(b.immune(u, '固定'))
        souls.enter(b, u, v)
        u.give('必中', 2)
        self.assertTrue(b.purge(u))
        self.assertFalse(b.inflict(v, u, '麻痹'))
        for kind in ('固定', '百分比'):
            self.assertEqual(b.damage(v, u, 100, kind), 0)
        for kind in ('真实', '攻击'):
            self.assertEqual(b.damage(v, u, 100, kind), 100)
        self.assertTrue(b.change(u, -1, ('spe',)))
        u.reset_field()
        self.assertFalse(b.immune(u, '百分比'))
        u.entries += 1
        souls.enter(b, u, v)
        self.assertTrue(b.immune(u, '百分比'))

    def test_enter_rates_bench_only_and_true_damage_floor(self):
        b, u, v = battle(849, allies=(3541, 3507), foes=(3541, 3507, 3516))
        _, ally, fallen = b.teams[0]
        _, foe, low, dead = b.teams[1]
        ally.hp, fallen.hp, low.hp, dead.hp = 100, 0, 10, 0
        souls.enter(b, u, v)
        self.assertEqual((ally.hp, fallen.hp, foe.hp, low.hp, dead.hp), (400, 0, 600, 1, 0))
        self.assertEqual((u.hp, v.hp), (900, 900))
        u.hp = 500
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 1)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        self.assertEqual((ally.hp, foe.hp), (500, 500))
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 0)

    def test_fallen_bonus_ignores_vanished_and_does_not_stack_per_cast(self):
        b, u, v = battle(849, allies=(3541, 3507, 3516))
        _, fallen, vanished, living = b.teams[0]
        fallen.hp = vanished.hp = 0
        fallen.out = vanished.out = True
        vanished.memory['消逝'] = 1
        u.temp['增伤'] = .25
        souls.prepare(b, cast(u, v, attack=False))
        self.assertEqual(u.temp['增伤'], .25)
        for _ in range(2):
            souls.prepare(b, cast(u, v))
            self.assertAlmostEqual(u.temp['增伤'], .35)
        living.hp, living.out = 0, True
        souls.prepare(b, cast(u, v))
        self.assertAlmostEqual(u.temp['增伤'], .45)

    def test_used_counts_live_opposing_bench_and_deals_actual_healing(self):
        b, u, v = battle(849, foes=(3541, 3507, 3516))
        b.teams[1][1].hp = 0
        u.hp = 680
        souls.used(b, cast(u, v, attack=False))
        self.assertEqual((u.hp, v.hp), (860, 720))
        souls.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (900, 680))
        souls.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (900, 680))
        u.hp = 600
        for p in b.teams[1][1:]:
            p.hp = 0
        souls.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (600, 680))
