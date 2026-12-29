"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from unittest.mock import patch
from pvp import registry, trial_souls, trial_passives as trial
from tests.pvp.test_trial_watchers import battle, cast
from tests.pvp.test_trial_spans import advance


class PlumeTiming(unittest.TestCase):
    def test_sword_critical_damage_is_not_attack_or_recoil(self):
        b, u, v = battle(3631)
        u.hp -= 300
        c = cast(v, u)
        c.crit = True
        self.assertEqual(b.damage(v, u, 131, '攻击', cast=c), 0)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(v.maxhp - v.hp, 431)
        b.change(u, 1)
        v.give('免异常', 1)
        v.give('测试', 3)
        b.steal(v, u)
        self.assertFalse(v.value('测试'))
        self.assertTrue(b.party[v.side]['己方下次攻击必暴'])

    def test_atk_only_when_curse_failed(self):
        b, u, v = battle(3567)
        b.trigger('start', u)
        self.assertTrue(v.down)
        c = cast(u, v)
        b.trigger('use', u, c)
        self.assertEqual(registry.damage_bonus(b, c), 1)
        b.trigger('battle_end', u)
        self.assertEqual(v.hp, v.maxhp)
        b.clear_stages(v, False)
        b.trigger('use', u, c)
        b.trigger('battle_end', u)
        self.assertEqual(v.maxhp - v.hp, v.maxhp // 3)

    def test_threshold_split_and_reserve(self):
        b, u, v = battle(4507)
        self.assertTrue(b.immune(u, '异常'))
        c = cast(u, v)
        c.damage = 250
        b.after_use(c)
        self.assertEqual(b.priority(0, c.id), c.move.priority)
        advance(b)
        self.assertEqual(b.priority(0, c.id), c.move.priority + 1)
        b.after_use(c)
        self.assertEqual(v.maxhp - v.hp, 250)

    def test_full_pp_checked_once_per_turn(self):
        b, u, v = battle(4574)
        x, y = list(u.pp)[:2]
        u.pp[y] -= 1
        b.trigger('start', u)
        u.pp[x] -= 1
        self.assertEqual(trial_souls.priority_bonus(b, u, x), 1)
        self.assertFalse(trial.invoke(b, u, 'skip_pp_cost', x))
        self.assertTrue(trial.invoke(b, u, 'skip_pp_cost', y))

    def test_elder_shields_leave_and_recharge(self):
        b, u, v = battle(4716)
        self.assertEqual(b.damage(v, u, 140, '固定'), 70)
        self.assertEqual(b.damage(v, u, 180, '百分比'), 70)
        u.shield = u.cover = 55
        x, y = list(u.pp)[:2]
        u.pp[x] = u.pp[y] = 0
        b.switch(0, 1)
        self.assertEqual(u.maxhp - u.hp, 30)
        for _ in range(3):
            trial.team_after_turn(b, 0)
        self.assertEqual(u.pp[x], 2)
        self.assertEqual(u.pp[y], 2)

    def test_elder_offering_and_overclock_floor(self):
        b, u, v = battle(4716)
        c = cast(u, v)
        u.pp[c.id] = 2
        with patch.object(b, 'chance', return_value=True):
            b.after_use(c)
        self.assertEqual(u.pp[c.id], 1)
        self.assertIn('麻痹', u.status)
        u.hp = 40
        b.trigger('after_turn', u)
        self.assertEqual(u.hp, 1)
        self.assertEqual(set(u.status), {'超频'})

    def test_vincent_blocks_purge_and_burns(self):
        b, u, v = battle(4589)
        self.assertTrue('烧伤' in v.status)
        b.change(u, 2)
        self.assertFalse(b.steal(v, u))
        u.hp -= 50
        u.status['烧伤'] = u.turn + 3
        self.assertEqual(b.damage(v, u, 180, '攻击', cast=cast(v, u)), 0)
        self.assertEqual(u.hp, u.maxhp)

    def test_ring_pp_sum(self):
        b, u, v = battle(4517, rules_version=11)
        b.trigger('start', u)
        self.assertEqual(u.shield, 5 * (len(u.pp) + len(v.pp)))
        self.assertEqual(u.shield, u.cover)
        b.trigger('battle_end', u)
        self.assertTrue(v.value('禁疗'))
        self.assertEqual(u.stage('spe'), 1)

    def test_maple_ailments(self):
        b, u, v = battle(4635)
        self.assertEqual({'流血', '寄生'}, set(u.status))
        self.assertEqual(b.damage(v, u, 100, '固定'), 60)
        u.status.update(烧伤=u.turn + 2, 失明=u.turn + 2)
        b.trigger('battle_end', u)
        self.assertFalse(u.status)
        advance(b)
        mid = next(iter(u.pp))
        u.pp[mid] = 0
        self.assertTrue(b.free_pp(u, mid))

    def test_armor_stage_and_guard(self):
        b, u, v = battle(4834)
        b.trigger('start', u)
        self.assertTrue(u.value('必暴'))
        c = cast(u, v)
        c.crit = c.invalid = True
        b.after_use(c)
        self.assertEqual(v.maxhp - v.hp, (v.maxhp // 3) * 2)
        self.assertTrue(b.party[1]['下一攻击无效'])

    def test_queen_first_party_swap_only(self):
        b, u, v = battle(4345)
        registry.opponent_use(b, cast(v, u))
        b.trigger('battle_end', u)
        self.assertEqual(u.shield, u.maxhp // 3)
        b.change(u, 2, ('spe',))
        u.shield = 601
        b.switch(0, 1)
        self.assertEqual(b.front(0).stage('spe'), 2)

    def test_wind_no_cost_but_no_zero_cast(self):
        b, u, v = battle(4376)
        mid = next(iter(u.pp))
        self.assertTrue(trial.invoke(b, u, 'skip_pp_cost', mid))
        u.pp[mid] = 0
        self.assertNotIn(mid, b.actions(0))
        b.change(u, -1)
        self.assertFalse(u.down)
        c = cast(u, v)
        b.trigger('use', u, c)
        b.trigger('battle_end', u)
        self.assertEqual(v.maxhp - v.hp, 100)
        advance(b)
        b.trigger('use', u, c)
        self.assertIn('睡眠', v.status)

    def test_tiger_does_not_stack_on_preview(self):
        b, u, v = battle(4663)
        c = cast(u, v)
        b.trigger('use', u, c)
        for _ in range(3):
            self.assertAlmostEqual(registry.damage_bonus(b, c), 0.4)
        b.trigger('use', u, c)
        self.assertAlmostEqual(registry.damage_bonus(b, c), 0.8)
