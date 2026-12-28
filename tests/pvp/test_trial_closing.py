"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from unittest.mock import patch
from pvp import registry
from tests.pvp.test_trial_watchers import battle, cast
from tests.pvp.test_trial_spans import advance


from pvp import items


class ClosingTiming(unittest.TestCase):
    def test_potion_guard_only_blocks_hp(self):
        b, u, v = battle(4932, inventory=items.practice_inventory())
        v.hp -= 500
        mid = next(iter(v.pp))
        v.pp[mid] = 0
        items.use(b, v, 'item:300701')
        self.assertEqual(v.maxhp - v.hp, 500)
        self.assertEqual(v.pp[mid], 3)
        b.trigger('battle_end', u)
        self.assertEqual(v.maxhp - v.hp, 800)

    def test_417_immune_debit_minimum_and_expiry(self):
        b, u, v = battle(4828)
        for _ in range(6):
            self.assertFalse(b.inflict(v, u, '害怕'))
        self.assertEqual(b.party[0]['和平对抗'], 1)
        b.teams[0][1].hp = 80
        b.finish_conditions(with_hooks=True)
        self.assertEqual(b.teams[0][1].hp, 1)
        self.assertEqual(u.maxhp - u.hp, 300)
        self.assertEqual(u.shield, 300)
        self.assertEqual(u.cover, 300)
        self.assertEqual(list(v.pp.values()).count(0), 2)
        self.assertEqual(v.maxhp, v.hp)

    def test_simultaneous_end_and_robot(self):
        b, u, v = battle(4828, 4829)
        self.assertEqual(b.damage(v, u, 80, '攻击', cast=cast(v, u)), 0)
        for team in b.party:
            team['和平对抗'] = 1
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(v.hp, v.maxhp)

    def test_reactive_voice_living_only(self):
        b, u, v = battle(dict(uid=4496, panel={'hp': 1100}))
        self.assertEqual(b.damage(v, u, 300, '攻击', cast=cast(v, u)), 300)
        self.assertEqual(v.maxhp - v.hp, v.maxhp // 3)
        self.assertEqual(b.damage(v, u, 200, '百分比'), 0)
        self.assertEqual(b.damage(v, u, 300, '固定'), 300)
        self.assertEqual(b.damage(v, u, 320, '攻击', cast=cast(v, u)), 0)
        u.hp = 300
        old = v.hp
        b.damage(v, u, 300, '攻击', cast=cast(v, u))
        self.assertEqual(v.hp, old)

    def test_star_odd_and_even(self):
        b, u, v = battle(4682)
        u.hp = 501
        b.trigger('start', u)
        c = cast(u, v)
        self.assertEqual(registry.damage_bonus(b, c), 0.5)
        b.after_use(c)
        self.assertEqual(v.maxhp - v.hp, v.maxhp // 3)
        b.trigger('opponent_used', u, cast(v, u))
        self.assertIn(0, v.pp.values())
        advance(b)
        u.hp = 400
        b.trigger('start', u)
        self.assertTrue(v.value('攻击命中失效'))

    def test_star_soul_low_lethal_flush(self):
        b, u, v = battle(3430)
        u.hp = u.maxhp // 5
        u.status['中毒'] = u.turn + 4
        b.trigger('start', u)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 20)
        b.after_use(cast(u, v))
        self.assertFalse(v.hp)
        self.assertFalse(sum(u.pp.values()))
        advance(b)
        self.assertTrue(u.value('星域免物理'))

    def test_tolles_caps_with_opposing_priority(self):
        b, u, v = battle(4887)
        u.hp = 800
        v.temp['精灵先制'] = 3
        c = cast(v, u)
        self.assertTrue(all(b.priority(0, mid) <= 0 for mid in u.pp))
        loss = b.damage(v, u, 3000, '攻击', cast=c)
        self.assertEqual(loss, u.maxhp * 35 // 100)
        self.assertEqual(u.hp, min(u.maxhp, 800 - loss + 330))
        d = cast(u, v)
        b.trigger('use', u, d)
        self.assertEqual(d.floor, v.maxhp * 55 // 100)
        b.damage(u, v, 100, '攻击', cast=d)
        self.assertEqual(v.maxhp - v.hp, 100 + 275)

    def test_old_illusion(self):
        b, u, v = battle(3460)
        for loss in (65, 50, 35, 35):
            b.trigger('start', u)
            self.assertEqual(b.damage(v, u, 100, '攻击'), loss)
            advance(b)
        c = cast(u, v)
        c.crit = True
        c.damage = 100
        old = u.hp
        b.after_use(c)
        self.assertEqual(u.hp - old, 100)

    def test_600_pp_clear_old_target_accumulates_debt(self):
        b, u, v = battle(3592)
        self.assertEqual(b.party[0]['奈落伏尸'], 6)
        u.hp -= 200
        b.pp(v, -99)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(v.maxhp - v.hp, v.maxhp // 6)
        self.assertEqual(b.party[0]['奈落伏尸'], 5)
        b.switch(1, 1)
        p = b.front(1)
        self.assertEqual(p.hp, max(0, p.maxhp - v.maxhp // 6))

    def test_set_panel_equal(self):
        b, u, v = battle(4924)
        self.assertEqual(u.maxhp, v.maxhp)
        self.assertEqual(u.hp, v.maxhp)
        self.assertEqual(u.base['def'], v.maxhp)
        self.assertEqual(u.base['spe'], v.maxhp)

    def test_siren_increasing_flat_stats(self):
        b, u, v = battle(4938)
        old = u.base['spe']
        with patch.object(b, 'chance', return_value=False):
            for _ in range(51):
                b.trigger('start', u)
        self.assertEqual(u.base['spe'], old + 1275)

    def test_meteor_rolls_once_per_category(self):
        b, u, v = battle(4945)
        b.trigger('use', u, cast(u, v))
        b.trigger('use', u, cast(u, v))
        b.trigger('use', u, cast(u, v, False))
        u.hp -= 300
        with patch.object(b, 'chance', return_value=True):
            b.trigger('battle_end', u)
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(v.maxhp - v.hp, 500)

    def test_599_wont_spend_hat_until_switch_locked(self):
        b, u, v = battle(4969)
        b.after_use(cast(u, v))
        self.assertEqual(registry.damage_bonus(b, cast(u, v)), 0.25)
        b.switch(0, 1)
        p = b.front(0)
        self.assertEqual(b.party[0]['帽子'], 2)
        self.assertEqual(b.damage(v, p, 40, '攻击', cast=cast(v, p)), 40)
        p.give('禁换', 1)
        self.assertEqual(b.damage(v, p, 40, '攻击', cast=cast(v, p)), 0)
        self.assertEqual(b.party[0]['帽子'], 1)
        self.assertEqual(b.damage(v, p, 40, '固定'), 40)

    def test_286_hunt_mark_temp_cap_and_current_hp_barriers(self):
        b, u, v = battle(4745, bench=3383)
        self.assertEqual((v.maxhp, v.hp, v.shield, v.cover), (2000, 2000, 2000, 2000))
        self.assertFalse(b.inflict(v, u, '烧伤'))
        b.clear_cover(v)
        self.assertTrue(b.inflict(v, u, '烧伤'))
        b.finish_conditions(with_hooks=True)
        self.assertEqual(v.maxhp, 5000)
        self.assertEqual(v.hp, 2000)
