"""Hand-calculated checks at the boundaries between skill terms and species hooks."""
import unittest
from unittest.mock import patch

from pvp import Battle, ancient, ice, monica, radiance, sand, wuwei
from pvp.state import Cast


def duel(uid, *, other=4422, hp=1200, foe_hp=1200, **options):
    b = Battle([dict(uid=uid, panel={'hp': hp}, **options)],
               [dict(uid=other, panel={'hp': foe_hp})], seed=4)
    return b, b.front(0), b.front(1)


def cast(u, v, sid, **kwargs):
    return Cast(u, v, u.skills[sid], True, **kwargs)


class PeakB(unittest.TestCase):
    def test_laws_grant_independent_status_and_off_type_rolls(self):
        b, u, v = duel(3711, other=4766)
        u.memory['宁界之律'] = 1
        self.assertEqual(b.priority(0, 38317), u.skills[38317].priority+1)
        self.assertEqual(b.priority(0, 26358), u.skills[26358].priority)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 92)
        off_type = cast(v, u, 37910)
        with patch.object(b.rng, 'random', return_value=.249):
            self.assertFalse(b.inflict(v, u, '中毒'))
            self.assertTrue(monica.blocked(b, off_type))
        with patch.object(b.rng, 'random', return_value=.25):
            self.assertTrue(b.inflict(v, u, '中毒'))
            self.assertFalse(monica.blocked(b, off_type))
        b, u, v = duel(3711)
        self.assertFalse(monica.blocked(b, cast(v, u, 36141)))

    def test_five_laws_freeze_and_protect_bench_hp_and_pp_only(self):
        b = Battle([3711, 4422], [4422])
        u, v = b.front(0), b.front(1)
        bench = b.teams[0][1]
        self.assertEqual(b.damage(v, bench, 10, '真实'), 10)
        monica.give(u, 1, True)
        monica.give(u, -2, True)
        self.assertEqual(u.memory['宁界之律'], 5)
        before = (bench.hp, dict(bench.pp))
        self.assertEqual(b.damage(v, bench, 10, '真实'), 0)
        self.assertEqual(b.pp(bench, -2), 0)
        self.assertEqual((bench.hp, bench.pp), before)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 60)
        self.assertLess(b.pp(u, -1), 0)

    def test_shelter_scales_per_empty_slot_and_saves_one_clear(self):
        b, u, v = duel(4422, other=4354)
        u.memory['琼华之庇'] = 1
        u.pp[28090] = u.pp[28091] = 0
        self.assertEqual(b.damage(v, u, 100, '攻击'), 92)
        self.assertAlmostEqual(b.execute(u, 36141, True).multiplier, 1.16)
        b.pp(u, -99, [36141])
        self.assertEqual((u.pp[36141], u.memory['琼华之庇']), (1, 0))
        self.assertEqual(b.priority(1, 35788), 0)
        v.turn += 1
        self.assertEqual(b.priority(1, 35788), 0)
        v.turn += 1
        self.assertGreater(b.priority(1, 35788), 0)

    def test_monica_locks_only_attribute_hit_effects(self):
        b, u, v = duel(3711)
        b.resolve_hit(cast(u, v, 38318))
        self.assertEqual(v.effects['属性命中失效'].stop, v.turn+2)
        self.assertFalse(v.value('封属'))
        before = v.pp[28091]
        action = b.execute(v, 28091, False)
        self.assertFalse(action.invalid)
        self.assertTrue(action.hit_muted)
        self.assertEqual(v.pp[28091], before-1)
        self.assertFalse(v.value('狂浪'))
        self.assertFalse(b.execute(v, 36141, False).hit_muted)

    def test_monica_muted_fifth_does_not_consume_laws(self):
        b, u, v = duel(3711)
        c = cast(u, v, 38319, hit_muted=True)
        monica.verdict(b, c, True)
        self.assertEqual(u.memory['宁界之律'], 4)
        self.assertNotIn('圣语空心', b.party[1])
        c.bypass = True
        monica.verdict(b, c, True)
        self.assertEqual(u.memory['宁界之律'], 2)
        self.assertEqual(b.party[1]['圣语空心'], b.turn+2)

    def test_sand_attack_bonus_stacks_additively_and_respects_mute(self):
        for adverse, expected in ((False, 2.), (True, 2.5)):
            b, u, v = duel(4354)
            u.give('增伤', 2, .5)
            if adverse:
                v.status['中毒'] = 2
            u.charges.clear()
            u.give('必中', 2)
            c = b.execute(u, 38118, True)
            self.assertEqual(c.multiplier, expected)
        b, u, v = duel(4354)
        u.charges.clear()
        u.charges['命中失效'] = 1
        self.assertEqual(b.execute(u, 38118, True).multiplier, 1.)

    def test_sand_observed_optional_skill_and_suppressed_fifth(self):
        b, u, v = duel(4354, moves=[35788, 27922, 27924, 38118])
        b.resolve_hit(cast(u, v, 27922))
        self.assertEqual(sorted(x for x in u.stages.values() if x), [2, 2])
        self.assertEqual(u.effects['反暴'].stop, u.turn+3)
        u.hp -= 200
        c = cast(u, v, 38348, hit_muted=True, damage=221)
        sand.verdict(b, c, True)
        sand.verdict(b, c, False)
        self.assertNotIn('下一攻击无效', b.party[1])
        self.assertEqual(u.hp, 1000)
        c.hit_muted = False
        sand.verdict(b, c, False)
        self.assertEqual(u.hp, 1110)

    def test_old_dust_adds_and_new_dust_multiplies_on_a_muted_hit(self):
        for soul, key, expected in ((1578, '黯天之尘', 2.3), (2079, '黯穹之尘', 2.7)):
            with self.subTest(soul=soul):
                b, u, v = duel(4354, soul=soul)
                u.give('增伤', 3, .5)
                u.give('必中', 3)
                u.charges[key] = u.charges['命中失效'] = 1
                c = b.execute(u, 35788, True)
                self.assertTrue(c.hit_muted)
                self.assertFalse(c.invalid or c.missed)
                self.assertAlmostEqual(c.multiplier, expected)
                self.assertFalse(u.charges[key])

    def test_new_dust_is_consumed_before_fifth_grants_another(self):
        b, u, v = duel(4354)
        self.assertTrue(u.charges['黯穹之尘'])
        b.execute(u, 38348, True)
        self.assertEqual(u.charges['黯穹之尘'], 1)

    def test_radiance_muted_hit_cannot_heal_bench_or_gain_stacks(self):
        b = Battle([3311, 3432], [4422])
        u, v = b.front(0), b.front(1)
        bench = b.teams[0][1]
        bench.hp = 1
        c = cast(u, v, 38634, hit_muted=True)
        radiance.verdict(b, c, False)
        radiance.verdict(b, c, True)
        self.assertEqual((bench.hp, u.memory['神途之熠']), (1, 0))
        c.hit_muted = False
        radiance.verdict(b, c, False)
        self.assertEqual(bench.hp, 71)

    def test_radiance_per_stat_damage_and_duration_index(self):
        b, u, v = duel(3311)
        u.stages['spe'] = 3
        v.stages['acc'] = -2
        v.stages['def'] = 1
        b.resolve_hit(cast(u, v, 38634))
        self.assertEqual(v.hp, 1200-3*70)
        self.assertEqual(u.effects['吸血'].stop, u.turn+3)
        self.assertEqual(u.value('吸血'), .7)

    def test_ancient_muted_fifth_does_not_alter_cap(self):
        b, u, v = duel(3524)
        v.memory['荒古之慑'] = 3
        c = cast(u, v, 38076, hit_muted=True)
        ancient.verdict(b, c, True)
        self.assertEqual(u.maxhp, 1200)
        c.hit_muted = False
        ancient.verdict(b, c, True)
        self.assertEqual(u.maxhp, 1335)

    def test_ancient_drain_uses_base_on_first_use_and_caps_after_three(self):
        b, u, v = duel(3524, foe_hp=4000)
        for expected in (250, 350, 450, 450):
            before = v.hp
            b.execute(u, 25892, True)
            self.assertEqual(before-v.hp, expected)

    def test_ice_hit_effects_follow_conditions_and_preserve_old_moves(self):
        b, u, v = duel(3432)
        b.resolve_hit(cast(u, v, 38551))
        self.assertEqual(b.party[1]['没夜之月'], 2)
        self.assertEqual(u.effects['闪避攻击'].stop, u.turn+3)
        v.give('免异常', 1)
        b.resolve_hit(cast(u, v, 25652))
        self.assertEqual(v.hp, 800)
        b.resolve_hit(cast(u, v, 29465))
        self.assertEqual(u.effects['最低伤害'].value, 400)
        self.assertIn('没夜之月', b.party[0])
        b, u, v = duel(3432, advanced=False, soul=748)
        with patch.object(ice, 'params', wraps=ice.params) as lookup:
            v.give('增伤', 2)
            b.resolve_hit(cast(u, v, 31086))
            b.resolve_hit(cast(u, v, 25653))
            b.resolve_hit(cast(u, v, 31090))
        self.assertEqual({call.args[0] for call in lookup.call_args_list}, {31086, 25653})
        self.assertEqual(b.party[0]['免异常次数'], 1)
        self.assertFalse(u.value('闪避攻击'))
        self.assertTrue(u.value('煞白之影'))

    def test_original_ice_drain_first_use_and_cap(self):
        b, u, v = duel(3432, advanced=False, soul=748)
        for uses, expected in enumerate((240, 360, 480, 480), 1):
            u.uses[31091] = uses
            v.hp = v.maxhp
            b.resolve_hit(cast(u, v, 31091))
            self.assertEqual(v.maxhp-v.hp, expected)

    def test_original_monica_blessing_threshold_and_suppressed_fifth(self):
        b, u, v = duel(3711, advanced=False, soul=987)
        u.memory['自然祝福'] = 0
        b.resolve_hit(cast(u, v, 32516, damage=250))
        self.assertEqual(u.memory['自然祝福'], 1)
        b.resolve_hit(cast(u, v, 32516, damage=251))
        self.assertEqual(u.memory['自然祝福'], 3)
        c = cast(u, v, 32519, hit_muted=True)
        monica.verdict(b, c, True)
        self.assertEqual(u.memory['自然祝福'], 3)
        c.hit_muted = False
        monica.verdict(b, c, True)
        self.assertEqual(u.memory['自然祝福'], 2)
        b.resolve_hit(cast(u, v, 26359))
        self.assertEqual((u.stages['atk'], u.memory['自然祝福']), (2, 4))
        u.stages['spe'] = -1
        b.resolve_hit(cast(u, v, 32518))
        self.assertEqual(u.effects['免弱化'].stop, u.turn+3)
        self.assertEqual(sum(n == 0 for n in v.pp.values()), 4)

    def test_forest_barrier_and_delayed_effects(self):
        b, u, v = duel(3613)
        b.resolve_hit(cast(u, v, 37193))
        self.assertEqual((u.cover, v.hp), (300, 900))
        u.pp[37193] = 0
        b.damage(v, u, 300, '固定')
        self.assertEqual(u.pp[37193], 5)
        b.resolve_hit(cast(u, v, 28646))
        self.assertEqual(u.effects['繁荫回气'].stop, u.turn+3)
        b.trigger('end', u, v)
        self.assertEqual(u.pp[37193], 6)
        b.resolve_hit(cast(u, v, 26131))
        self.assertEqual(u.value('芳馨'), 3)
        self.assertEqual(u.value('用招回复'), 0)
        self.assertEqual(u.effects['失强吸取'].stop, u.turn+3)

    def test_zero_pp_soul_keeps_forced_effects_and_uses_counter_threshold(self):
        b, u, v = duel(4661)
        v.hp = 320
        v.status['中毒'] = 2
        b.resolve_hit(cast(u, v, 37460))
        self.assertEqual(v.hp, 320)
        self.assertIn('臣服', v.status)
        v.hp = 299
        b.resolve_hit(cast(u, v, 37460))
        self.assertEqual(v.hp, 0)

    def test_sand_old_kit_not_bound_to_upgraded_damage(self):
        b, u, v = duel(4354, soul=1578, advanced=False)
        with patch.object(sand, 'params', wraps=sand.params) as lookup:
            b.resolve_hit(cast(u, v, 35792))
            v.give('增伤', 2)
            b.resolve_hit(cast(u, v, 35793))
        self.assertEqual({call.args[0] for call in lookup.call_args_list}, {35792, 35793})
        self.assertEqual(v.hp, 950)
        self.assertIn('石化', v.status)
        self.assertNotIn('臣服', v.status)
        self.assertEqual((u.charges['黯天之尘'], u.charges['黯穹之尘']), (1, 0))

    def test_wuwei_passive_consumes_only_its_own_skill_pp(self):
        b, u, v = duel(4661)
        v.temp['使用技能'] = True
        u.hp -= 1
        before = dict(u.pp)
        wuwei.battle_end(b, u, v)
        self.assertEqual(u.pp, {**before, 37459: 0})
        self.assertEqual(v.effects['降先制'].start, v.turn+1)
        self.assertNotIn('禁换', v.effects)
