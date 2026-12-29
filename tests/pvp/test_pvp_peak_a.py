"""Reviewed trigger classes, effect magnitudes and legacy moves of seven peak kits."""
import unittest

from pvp import Battle
from pvp.state import Cast
from pvp import chaos, warriors


def duel(uid, *, moves=None, **options):
    left = dict(uid=uid, panel={'hp': 3000}, **options)
    if moves is not None:
        left['moves'] = moves
    b = Battle([left], [dict(uid=3432, soul=748, panel={'hp': 9000})], seed=9)
    return b, b.front(0), b.front(1)


class TriggerTags(unittest.TestCase):
    def test_hit_muting_applies_through_the_verdict_window(self):
        # All these skills have an on-hit reward or penalty when no KO occurred.
        for uid, sid in [(3586, 38119), (3586, 31897), (3788, 32912),
                         (3414, 30995), (3291, 30380), (4946, 38537), (4946, 38538)]:
            with self.subTest(sid=sid):
                b, u, v = duel(uid)
                u.memory['雷辰'] = 1
                u.pp[sid] -= 1
                c = Cast(u, v, u.skills[sid], True, hit_muted=True)
                before = b.snapshot()
                b.verdict(c)
                self.assertEqual(b.snapshot(), before)

    def test_star_rage_distinguishes_muted_hit_invalid_skill_and_inherent(self):
        b, u, v = duel(3291)
        u.charges['命中失效'] = u.charges['怒概率'] = 1
        c = b.execute(u, 30380, True)
        self.assertTrue(c.hit_muted)
        self.assertFalse(c.invalid)
        self.assertEqual(u.memory['星皇之怒'], 0)
        u.give('必暴', 1)
        u.charges['命中失效'] = u.charges['怒概率'] = 1
        c = b.execute(u, 30381, True)
        self.assertTrue(c.crit and c.hit_muted)
        self.assertEqual((u.memory['星皇之怒'], u.charges['怒威力']), (1, 2))
        u.give('封攻', 1)
        u.charges['怒概率'] = 1
        c = b.execute(u, 30380, True)
        self.assertTrue(c.invalid)
        self.assertEqual(u.memory['星皇之怒'], 2)

    def test_chaos_power_is_on_hit_and_bypass_can_restore_it(self):
        b, u, v = duel(3414)
        for sid, multiplier in ((30992, 3), (30994, 2)):
            with self.subTest(sid=sid):
                c = Cast(u, v, u.skills[sid], True, hit_muted=True)
                b.chance = lambda p: p >= .30
                chaos.power(b, c)
                self.assertEqual(c.multiplier, 1)
                c.bypass = True
                chaos.power(b, c)
                self.assertEqual(c.multiplier, multiplier)


class SkillValues(unittest.TestCase):
    def test_gaia_low_hp_double_is_exclusive_to_the_new_move(self):
        for sid, expected in [(29046, 2300), (29052, 1300)]:
            with self.subTest(sid=sid):
                b, u, v = duel(4766, moves=[37909, 29045, sid, 37910])
                u.hp = 300
                b.execute(u, sid, True)
                self.assertEqual(u.hp, expected)
                self.assertEqual(v.maxhp-v.hp, (expected-300)+v.maxhp//6)
                self.assertEqual(u.effects['先制'].value, 2)
                self.assertEqual(u.charges['衍化强化'], int(sid == 29046))

    def test_incaros_blood_shield_break_then_low_hp_threshold(self):
        for hp in [1499, 1500]:
            b, u, v = duel(3586)
            u.hp = hp
            b.execute(u, 26057, True)
            self.assertEqual((u.hp, u.shield), (hp+1500, 400))
            self.assertEqual(b.clear_shield(u), 400)
            self.assertEqual(v.maxhp-v.hp, 400+1500*int(hp < 1500))
            self.assertIn('流血', v.status)

    def test_guardian_strict_damage_threshold_and_failed_control(self):
        for damage in (299, 300, 301):
            with self.subTest(damage=damage):
                b, u, v = duel(3788)
                v.give('免异常', 2)
                b.resolve_hit(Cast(u, v, u.skills[32911], True, damage=damage))
                self.assertEqual(u.charges['翻倍'], int(damage < 300))
                self.assertEqual(v.maxhp-v.hp, (v.maxhp//3)*int(damage > 300))

    def test_serpent_fifth_counts_previous_uses_then_caps(self):
        b, u, v = duel(3673)
        for index, percent in enumerate((20, 30, 40, 40), 1):
            u.uses[32341] = index
            before = v.hp
            b.resolve_hit(Cast(u, v, u.skills[32341], True))
            self.assertEqual(before-v.hp, (u.stat('spa')+u.stat('spe'))*percent//100)

    def test_chaos_new_boost_adds_damage_without_changing_the_old_move(self):
        for sid in (25341, 25605):
            b, u, v = duel(3414, moves=[30992, 25604, sid, 30994])
            u.hp = 1
            b.execute(u, sid, True)
            self.assertEqual(u.hp, u.maxhp)
            self.assertEqual(v.maxhp-v.hp, u.maxhp-1 if sid == 25605 else 0)
            self.assertEqual(set(u.stages.values()), {1})
            self.assertEqual(u.effects['额外增伤'].value, 1.5)

    def test_thunder_isolation_includes_cast_turn_and_the_next_two(self):
        b, u, v = duel(4946)
        b.resolve_hit(Cast(u, v, u.skills[38538], True))
        self.assertEqual([p['隔绝'] for p in b.party], [b.turn+2]*2)
        self.assertEqual(v.maxhp-v.hp, v.maxhp//3)


class SoulWindows(unittest.TestCase):
    def test_gaia_does_not_finish_a_track_by_retracing_the_same_edge(self):
        b, u, _ = duel(4766)
        u.pp[37911] = 0
        for reverse in (False, True, False, True):
            u.marks['逆转'] = reverse
            warriors.advance(b, u)
        self.assertEqual((u.marks['武道'], u.pp[37911]), ('血', 0))
        for expected in ('天', '邪', '血'):
            warriors.advance(b, u)
            self.assertEqual(u.marks['武道'], expected)
        self.assertEqual(u.pp[37911], u.skills[37911].pp)

    def test_gaia_reentry_resets_the_path_but_not_the_ten_turn_budget(self):
        b = Battle([4766, 4946], [4422])
        b.start()
        u, v = b.front(0), b.front(1)
        u.field_turns = 10
        warriors.guard(b, Cast(v, u, v.skills[36141], True, raw=300))
        self.assertEqual(u.marks['武道'], '邪')
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual((u.field_turns, u.marks['武道']), (11, '血'))
        c = Cast(v, u, v.skills[36141], True, raw=300)
        warriors.guard(b, c)
        self.assertFalse(c.blocked)

    def test_four_lights_awaken_after_conditions_even_if_battle_end_was_skipped(self):
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted):
                b, u, v = duel(4946)
                u.memory['雷辰'] = 4
                b.inflict(v, u, '沉默', turns=2)
                b.end_phase(interrupted=interrupted)
                self.assertEqual(u.hp, u.maxhp-u.maxhp//8)
                self.assertNotIn('沉默', u.status)
                self.assertEqual(u.effects['觉醒'].start, b.turn+1)

    def test_expired_awakening_lights_cannot_be_recycled_by_mirror_match(self):
        for host in (0, 1):
            b = Battle([4946], [4946], host=host)
            u, v = b.front(0), b.front(1)
            v.memory['雷辰'] = 4
            b.end_phase()
            b.turn = v.memory['觉醒截止']
            b.start()
            self.assertEqual((u.memory['雷辰'], v.memory['雷辰']), (0, 0))

    def test_switch_ending_awakening_also_resets_its_lights(self):
        b = Battle([4946, 3673], [4422])
        u = b.front(0)
        u.memory['雷辰'] = 4
        b.end_phase()
        b.turn += 1
        b.start()
        self.assertTrue(u.value('觉醒'))
        b.switch(0, 1)
        self.assertEqual((u.value('觉醒'), u.memory['雷辰'], u.memory['觉醒截止']), (0, 0, 0))


class OriginalLoadouts(unittest.TestCase):
    def test_radiance_attack_stage_waits_for_action_end_and_fires_once(self):
        for sid in (30469, 38635):
            with self.subTest(sid=sid):
                b, u, v = duel(3311, advanced=sid == 38635)
                if sid == 38635:
                    u.memory['神途之熠'] = 7
                b.resolve_hit(Cast(u, v, u.skills[sid], True))
                before = u.stages['atk']
                if sid == 30469:
                    self.assertEqual(before, 0)
                self.assertEqual(v.effects['禁疗'].stop, v.turn+3)
                b.action_end(u)
                b.action_end(u)
                self.assertEqual(u.stages['atk'], before+1)

    def test_original_fifth_muted_ko_and_non_ko_rewards(self):
        for uid, sid, opts in ((3311, 30469, dict(advanced=False)),
                               (3311, 38635, dict(advanced=True)), (3524, 31570, dict(soul=832))):
            with self.subTest(sid=sid):
                b, u, v = duel(uid, **opts)
                if sid == 38635:
                    u.memory['神途之熠'] = 7
                u.hp = 1000
                c = Cast(u, v, u.skills[sid], True, hit_muted=True)
                b.verdict(c)
                self.assertNotIn('必暴', u.effects)
                v.hp = 0
                b.verdict(c)
                self.assertEqual(u.hp, 1000)
                self.assertNotIn('下一攻击无效', b.party[1])
                c.hit_muted = False
                b.verdict(c)
                if sid == 31570:
                    self.assertEqual(u.hp, u.maxhp)
                else:
                    self.assertEqual(b.party[1]['下一攻击无效'], 1)

    def test_radiance_old_duration_index_and_periodic_boost(self):
        b, u, v = duel(3311, advanced=False)
        u.hp = 100
        b.execute(u, 25338, True)
        self.assertEqual(u.hp, 500)
        self.assertEqual(u.effects['攻击疲惫'].stop, u.turn+4)
        self.assertEqual(u.value('攻击疲惫'), .7)
        self.assertEqual(u.effects['命中封属'].stop, u.turn+3)
        b.execute(u, 25339, True)
        self.assertEqual((u.hp, u.effects['归真'].stop), (1500, u.turn+5))
        self.assertEqual(set(u.stages.values()), {1})
        b.end_phase()
        self.assertEqual((u.stages['atk'], u.stages['spe'], u.stages['acc']), (2, 2, 1))

    def test_radiance_pp_slots_and_extra_damage_both_need_the_right_gate(self):
        for attacked in (False, True):
            b, u, v = duel(3311, advanced=False)
            u.temp['被攻击'] = int(attacked)
            b.resolve_hit(Cast(u, v, u.skills[30468], True))
            self.assertEqual(sum(n == 0 for n in v.pp.values()), 2+attacked)
            if attacked:
                v.give('先制', 2)
            b.resolve_hit(Cast(u, v, u.skills[30466], True))
            self.assertEqual('额外增伤' in u.effects, attacked)
            self.assertEqual(u.effects['免异常'].stop, u.turn+3)

    def test_old_forest_uses_its_own_cover_life_and_infection(self):
        b, u, v = duel(3613, soul=909)
        b.resolve_hit(Cast(u, v, u.skills[32042], True))
        self.assertEqual((u.cover, u.up, v.down), (400, 2, 2))
        self.assertEqual(sum(u.stages.values()), 4)
        b.resolve_hit(Cast(u, v, u.skills[26130], True))
        self.assertEqual(u.effects['生命长河'].stop, u.turn+3)
        self.assertEqual((u.value('青萝'), u.effects['免弱化'].stop), (3, u.turn+4))
        v.give('免攻', 3)
        b.resolve_hit(Cast(u, v, u.skills[32045], True))
        self.assertIn('感染', v.status)

    def test_old_forest_doubles_below_half_and_steals_double(self):
        for hp, amount in ((1499, 1500), (1500, 750)):
            b, u, v = duel(3613, soul=909)
            u.hp = hp
            b.change(v, 1, ('spe',))
            b.resolve_hit(Cast(u, v, u.skills[32044], True))
            self.assertEqual((u.hp-hp, v.maxhp-v.hp), (amount, amount))
            self.assertEqual((u.stages['spe'], v.effects['降先制'].value), (2, 3))

    def test_life_river_failed_infection_mutes_only_status_hit_effects(self):
        b, u, v = duel(3613, soul=909)
        b.execute(u, 26130, True)
        v.give('免异常', 1)
        b.on_attacked(v, u, 0)
        self.assertFalse(v.value('属性命中失效'))
        self.assertEqual(v.effects['属性命中失效'].stop, b.turn+3)
        b.turn += 1
        b.start()
        c = b.execute(v, 25653, True)
        self.assertTrue(c.hit_muted)
        self.assertFalse(c.invalid)
        self.assertEqual(v.up, 0)

    def test_old_ancient_heal_below_one_third_applies_fixed_damage(self):
        for hp in (999, 1000):
            b, u, v = duel(3524, soul=832)
            u.hp = hp
            b.resolve_hit(Cast(u, v, u.skills[25893], True))
            self.assertEqual(u.hp, u.maxhp)
            self.assertEqual(v.maxhp-v.hp, u.maxhp if hp < 1000 else 0)
            self.assertEqual(u.effects['弹控'].stop, u.turn+5)

    def test_old_ancient_steal_and_purge_are_separate(self):
        b, u, v = duel(3524, soul=832)
        b.change(v, 1, ('atk',))
        b.resolve_hit(Cast(u, v, u.skills[31565], True))
        self.assertEqual((u.stages['atk'], v.effects['封属'].start), (1, v.turn+1))
        self.assertEqual((u.effects['先制'].value, u.effects['先制'].stop), (2, u.turn+3))
        v.give('增伤', 2)
        b.resolve_hit(Cast(u, v, u.skills[31569], True, damage=300))
        self.assertEqual((u.up, u.stages['atk']), (6, 2))
        self.assertEqual(u.attempts, [])


if __name__ == '__main__':
    unittest.main()
