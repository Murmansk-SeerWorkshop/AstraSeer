"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from unittest.mock import patch
from pvp import registry, trial_effects, trial_passives as trial
from tests.pvp.test_trial_watchers import battle, cast
from tests.pvp.test_trial_spans import advance
from tests.pvp.test_trial_classic import paired


class MoonCycles(unittest.TestCase):
    def test_moon_crossover_and_cooldown(self):
        from pvp.soul_moons import move_moon, owns

        b, u, v = battle(4147)
        v.hp = v.maxhp
        move_moon(b, '寒月')
        self.assertTrue(owns(b, 0, '寒月'))
        v.hp = 1
        move_moon(b, '血月')
        self.assertTrue(owns(b, 0, '血月'))
        advance(b)
        move_moon(b, '寒月')
        self.assertTrue(owns(b, 1, '寒月'))
        v.hp = v.maxhp
        move_moon(b, '血月')
        self.assertTrue(owns(b, 0, '血月'))
        with patch.object(b, 'chance', side_effect=lambda n, **kw: n > 0):
            self.assertFalse(b.inflict(v, u, '烧伤', chance=0.5))
            self.assertTrue(b.inflict(v, u, '烧伤', chance=0.51))

    def test_2006_bench_protection_has_a_full_hp_exception(self):
        b, u, v = battle(4814)
        bench = b.teams[0][1]
        self.assertEqual(b.damage(v, bench, 20, '固定'), 20)
        self.assertEqual(b.damage(v, bench, 25, '固定'), 0)
        u.hp = 0
        self.assertEqual(b.damage(v, bench, 25, '固定'), 25)

    def test_cleansing_limited_to_four_cap_rewards(self):
        b, u, v = battle(4632)
        original = u.maxhp
        for i in range(5):
            u.status['中毒'] = b.turn + 1
            b.trigger('start', u)
            advance(b)
            if i == 3:
                cap = u.maxhp
        self.assertGreater(u.maxhp, original)
        self.assertEqual(u.maxhp, cap)

    def test_1577_drain_before_hit_and_faster_foe(self):
        b, u, v = battle(4353)
        u.hp = 12
        mid = cast(u, v).id
        c = b.execute(u, mid, True)
        self.assertTrue(c and not c.missed)
        self.assertGreater(u.hp, 12)
        registry.opponent_use(b, cast(v, u))
        self.assertTrue(v.effects.get('花寅失先'))

    def test_bird_records_only_after_entry_confusion(self):
        b, u, v = battle(4553)
        self.assertIn('混乱', u.status)
        self.assertFalse(u.marks.get('春啼记录'))
        b.inflict(v, u, '冻伤')
        self.assertEqual(u.marks['春啼记录'], '冻伤')
        self.assertNotIn('冻伤', u.status)
        self.assertEqual(u.status['混乱'], u.turn + 3)

    def test_domain_split_and_final_shields(self):
        b, u, v = battle(4184)
        self.assertTrue(u.value('机械领域'))
        n = b.damage(v, u, 5000, '攻击')
        self.assertEqual(n, u.maxhp * 4 // 10)
        b.trigger('battle_end', u)
        self.assertTrue(u.effects.get('先制'))
        u.turn += 2
        b.trigger('battle_end', u)
        self.assertGreaterEqual(min(u.shield, u.cover), 500)
        v.hp = 500
        b.trigger('enter', u)
        self.assertTrue(u.value('次元领域'))
        self.assertEqual(b.heal(v, 100), 0)
        self.assertGreater(b.heal(v, 100, skill=False), 0)

    def test_dream_has_separate_rolls_and_cap(self):
        b, u, v = battle(3816)
        v.give('免异常', 1)
        b.trigger('use', u, cast(u, v))
        self.assertEqual(u.charges['噬梦出手'], 15)
        self.assertFalse(u.charges['噬梦受攻'])
        for _ in range(6):
            b.trigger('use', u, cast(u, v))
        self.assertEqual(u.temp['噬梦暴击'], 80)

    def test_fire_cancels_a_mushroom_guard(self):
        from dataclasses import replace

        b, u, v = battle(4693)
        self.assertTrue(u.charges['孢子守护'])
        c = cast(v, u)
        c.move = replace(c.move, element='火')
        registry.opponent_use(b, c)
        self.assertFalse(u.charges['孢子守护'])

    def test_1725_extra_shield_and_unbreakable_punishment(self):
        b, u, v = battle(4511)
        v.shield = 370
        u.status['麻痹'] = 2
        b.trigger('battle_end', u)
        self.assertEqual(v.shield, 70)
        self.assertNotIn('麻痹', u.status)
        u.turn += 1
        self.assertEqual(trial.invoke(b, u, 'priority_cap', -1), -1)
        self.assertAlmostEqual(u.value('南霜增伤'), 0.72)

    def test_kabuta_immunity_to_drain_scaling(self):
        b, u, v = battle(4829)
        v.give('测试回合', 3)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertFalse(v.value('测试回合'))
        c = cast(u, v)
        before = v.hp
        registry.move_hook(b, 'used', c)
        self.assertEqual(before - v.hp, v.maxhp * 3 // 10)

    def test_tan_threshold_is_before_recovery(self):
        b, u, v = battle(4387)
        for sid in list(u.pp)[:3]:
            u.pp[sid] = 0
        b.trigger('end', u)
        self.assertIn('沉默', v.status)
        self.assertGreater(min(u.pp.values()), 0)

    def test_odin_failed_roll_and_extension(self):
        b, u, v = battle(3434)
        v.give('免异常', 1)
        u.hp -= 100
        v.hp = 1
        b.trigger('start', u)
        v.status['中毒'] = v.turn + 1
        b.trigger('battle_end', u)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(v.status['中毒'], v.turn + 3)


class FieldClauses(unittest.TestCase):
    def test_2539_does_not_restore_skill_pp_and_domain_expires(self):
        b, c = paired(4184, 38461)
        u, v = c.user, c.target
        u.pp[c.id] = 0
        self.assertTrue(b.free_pp(u, c.id))
        v.pp[next(iter(v.skills))] -= 1
        b._acting = (v.side, v.slot, v.entries)
        self.assertEqual(b.pp(v, 1), 0)
        u.turn += 3
        self.assertFalse(b.free_pp(u, c.id))
        self.assertEqual(b.pp(v, 1), 1)

    def test_1906_only_once_and_settles_at_ko(self):
        b, c = paired(4468, 36392)
        u, v = c.user, c.target
        v.shield = v.cover = 100
        u.hp = 100
        trial_effects.hit(b, c)
        self.assertEqual((u.hp, u.charges['永昌玺'], v.cover, v.shield), (u.maxhp, 6, 0, 0))
        v.hp = 0
        registry.trial_event(b, u, 'after_ko', c)
        self.assertEqual((u.hp, sum(u.pp.values())), (1, 0))
        v.hp = 200
        trial_effects.hit(b, c)
        self.assertEqual(u.hp, 1)

    def test_south_uses_shield_before_hit_no_mutation_in_prepare(self):
        b, c = paired(4511, 36628)
        v = c.target
        v.shield = 60
        trial_effects.prepare(b, c)
        self.assertGreaterEqual(c.multiplier, 6)
        self.assertEqual(v.shield, 60)
        trial_effects.hit(b, c)
        self.assertEqual(v.shield, 0)
        self.assertGreaterEqual(v.maxhp - v.hp, 36)

    def test_2524_borrows_once_without_changing_panel(self):
        from pvp import attack_rules

        b, c = paired(4921, 38451)
        u, v = c.user, c.target
        b.change(v, 1, ('atk',))
        before = u.stat('atk')
        trial_effects.prepare(b, c)
        value, _ = attack_rules.stats(c, 'atk', 'def', rules_version=11)
        self.assertEqual(value, before + max(v.stat('atk'), v.stat('spa')))
        self.assertEqual(before, u.stat('atk'))

    def test_1319_transfers_once_on_defeat(self):
        b, c = paired(4632, 37294)
        u = c.user
        trial_effects.hit(b, c)
        self.assertFalse(b.party[0].get('遗赠等级'))
        u.hp = 0
        registry.trial_event(b, u, 'defeated')
        self.assertEqual(b.party[0]['遗赠等级'], (2, 0, 2, 0, 2, 0))
        b.switch(0, 1, replacement=True)
        self.assertEqual(b.front(0).stage('atk'), 2)
        self.assertNotIn('遗赠等级', b.party[0])

    def test_2507_locks_only_when_enemy_owns_both(self):
        b, c = paired(4147, 38437)
        b.party[1]['寒月'] = 1
        trial_effects.hit(b, c)
        self.assertFalse(b.party[0].get('双月锁定'))
        b.party[1]['血月'] = 1
        trial_effects.hit(b, c)
        self.assertTrue(b.party[0]['双月锁定'])

    def test_1734_locked_purge_does_not_count_as_empty(self):
        b, c = paired(4553, 36846)
        v = c.target
        v.give('锁回合', 2)
        registry.trial_event(b, c.user, 'before_damage', c)
        self.assertEqual(c.multiplier, 1)
        v.effects.clear()
        registry.trial_event(b, c.user, 'before_damage', c)
        self.assertEqual(c.multiplier, 1.75)

    def test_1631_dead_uses_retained_timer_without_granting_additional_action(self):
        b, c = paired(4387, 27999)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        u.hp = 0
        registry.trial_event(b, u, 'defeated')
        self.assertEqual(v.hp, v.maxhp - v.maxhp // 3)
