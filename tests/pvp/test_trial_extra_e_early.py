"""Group E hit clauses, using their trial owners and actual SeerAPI arguments."""
from functools import partial
import unittest
from unittest.mock import patch

from pvp import trial_effects, trial_extra_e
from pvp.catalog import STAGES
from tests.pvp.test_trial_extra_e import cast, hit


fixture = partial(cast, target=2724, target_hp=2400, panel={'hp': 1201, 'spe': 201})


class EarlyHits(unittest.TestCase):
    def test_425_steals_only_the_selected_stats_that_can_be_lowered(self):
        for uid, sid in ((4187, 24413), (4219, 35067)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            v.stages['acc'] = -6
            with patch.object(b.rng, 'sample', return_value=['spe', 'acc']) as draw:
                self.assertTrue(hit(b, c, 425))
                draw.assert_called_once_with(STAGES, 2)
                self.assertEqual((u.up, u.stages['spe'], v.stages['spe']), (1, 2, -2))
                v.give('免弱化', 1)
                self.assertFalse(hit(b, c, 425))
                self.assertEqual((u.stages['spe'], v.stages['spe']), (2, -2))

    def test_473_uses_credited_damage_and_only_attack(self):
        b, c = fixture(3741, 14107)
        c.raw, c.damage = 900, 300
        self.assertFalse(hit(b, c, 473))
        c.damage = 299
        self.assertTrue(hit(b, c, 473))
        self.assertEqual((c.user.up, c.user.stages['atk']), (1, 2))
        c.user.give('禁止强化', 1)
        c.user.stages['atk'] = 0
        self.assertFalse(hit(b, c, 473))

    def test_495_status_gate_and_exact_probability_for_each_skill(self):
        for uid, sid, status, chance in ((3941, 33696, '害怕', .1), (4004, 33992, '麻痹', .1),
                                         (4126, 34597, '麻痹', .2), (4329, 35661, '害怕', .2),
                                         (4649, 37392, '烧伤', .3)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                v = c.target
                v.status['中毒'] = 2
                v.cover = 300
                with patch.object(b.rng, 'random', side_effect=(chance, chance-.001)) as draw:
                    self.assertFalse(hit(b, c, 495))
                    draw.assert_not_called()
                    v.status[status] = 2
                    self.assertFalse(hit(b, c, 495))
                    self.assertTrue(hit(b, c, 495))
                    self.assertEqual((v.hp, v.cover), (0, 300))
                    self.assertFalse(hit(b, c, 495))
                    self.assertEqual(draw.call_count, 2)

    def test_495_uses_the_normal_ko_and_revival_path(self):
        b, c = fixture(4329, 35661)
        v = c.target
        v.hp, v.status['害怕'], v.temp['无圣显'] = 5, 2, 1
        with patch.object(b.rng, 'random', return_value=0):
            self.assertTrue(hit(b, c, 495))
        self.assertEqual(v.hp, v.maxhp)
        self.assertFalse(v.status)

    def test_497_counts_uses_then_applies_enemy_advantage_to_the_capped_total(self):
        for uid, sid, base, enemy in ((5000, 17912, 100, '神秘'), (4647, 37380, 200, '火')):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            v.element = '普通'
            for uses, amount in ((1, base), (2, base+100), (6, 400)):
                u.uses[sid] = uses
                before = v.hp
                self.assertTrue(hit(b, c, 497))
                self.assertEqual(before-v.hp, amount)
            v.element, v.resist['固定'] = enemy, 25
            before = v.hp
            self.assertTrue(hit(b, c, 497))
            self.assertEqual(before-v.hp, 600)
            v.give('免固定', 1)
            self.assertFalse(hit(b, c, 497))

    def test_540_late_move_grants_critical_only_next_turn(self):
        b, c = fixture(3637, 32177)
        self.assertFalse(hit(b, c, 540))
        self.assertNotIn('必暴', c.user.effects)
        c.first = False
        self.assertTrue(hit(b, c, 540))
        self.assertEqual(c.user.value('必暴'), 0)
        c.user.turn += 1
        self.assertEqual(c.user.value('必暴'), 1)
        c.user.turn += 1
        self.assertEqual(c.user.value('必暴'), 0)

    def test_565_first_only_and_subject_to_heal_block(self):
        b, c = fixture(4677, 37555, first=False)
        c.user.hp = 30
        self.assertFalse(hit(b, c, 565))
        c.first = True
        self.assertTrue(hit(b, c, 565))
        c.user.give('禁疗', 1)
        self.assertFalse(hit(b, c, 565))
        self.assertEqual(c.user.hp, 330)

    def test_657_requires_actual_clearance_and_only_hits_once(self):
        b, c = fixture(4649, 37391)
        v = c.target
        v.stages['acc'] = -1
        self.assertFalse(hit(b, c, 657))
        v.stages.update(atk=1, spe=3)
        v.give('锁强化', 1)
        self.assertFalse(hit(b, c, 657))
        self.assertEqual(v.hp, v.maxhp)
        v.turn += 1
        v.cover = 50
        self.assertTrue(hit(b, c, 657))
        self.assertEqual((v.hp, v.up, v.stages['acc']), (2050, 0, -1))

    def test_773_swaps_current_hp_directly_with_cap_and_ledger(self):
        b, c = fixture(4677, 28810)
        u, v = c.user, c.target
        b.set_hp(u, 500, '测试')
        u.give('禁疗', 1)
        v.cover = 200
        self.assertTrue(hit(b, c, 773))
        self.assertEqual((u.hp, v.hp, v.cover), (1201, 500, 200))
        self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))
        for hp in (1201, 500, 0):
            u.hp = hp
            self.assertFalse(hit(b, c, 773))
            self.assertEqual((u.hp, v.hp), (hp, 500))

    def test_777_requires_a_clear_and_grants_only_next_turn_forced_order(self):
        for first in (True, False):
            b, c = fixture(3467, 31273, first=first)
            u, v = c.user, c.target
            self.assertFalse(hit(b, c, 777))
            v.stages.update(atk=2, spe=-1)
            v.give('锁强化', 1)
            self.assertFalse(hit(b, c, 777))
            self.assertNotIn('必先', u.effects)
            b.purge(v)
            self.assertTrue(hit(b, c, 777))
            self.assertEqual((v.up, v.down), (0, 1))
            priorities = b._priorities((31273, 17226))
            self.assertLess(*priorities)
            for turn in (1, 2, 3):
                u.turn = v.turn = b.turn = turn
                self.assertEqual(bool(u.value('必先')), turn == 2)
                self.assertFalse(u.value('必中') or u.value('必暴'))
                self.assertEqual(b._priorities((31273, 17226)), priorities)
                # Once registered, the engine must also consume the marker.
                if trial_extra_e in getattr(trial_effects, 'EXTRAS', ()):
                    self.assertEqual(b._order_actions((31273, 17226)), (0, 1) if turn == 2 else (1, 0))

    def test_813_doubles_each_drop_no_boost_copy_and_respects_stage_locks(self):
        for uid, sid in ((3491, 18385), (4186, 27496), (3237, 30131)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            u.stages.update(spa=-2, acc=-4, spe=1)
            u.give('锁弱化', 1)
            self.assertFalse(hit(b, c, 813))
            self.assertEqual((u.down, v.down), (2, 0))
            u.turn += 1
            self.assertTrue(hit(b, c, 813))
            self.assertEqual((u.down, u.up, v.up), (0, 1, 0))
            self.assertEqual((v.stages['spa'], v.stages['acc']), (-4, -6))
            self.assertFalse(hit(b, c, 813))
            u.stages['def'] = -1
            v.give('免弱化', 1)
            self.assertFalse(hit(b, c, 813))
            self.assertEqual((u.stages['def'], v.stages['def']), (0, 0))

    def test_869_counts_successful_triggers_not_uses_and_recalculates_speed(self):
        b, c = fixture(4126, 34599)
        u, v = c.user, c.target
        u.uses[c.id] = 4
        v.give('免百分比', 1)
        self.assertFalse(hit(b, c, 869))
        v.turn += 1
        for rate in (40, 50, 60, 70, 80, 90, 100, 100):
            u.stages['spe'] = 2 if rate == 50 else 0
            before = v.hp
            self.assertTrue(hit(b, c, 869))
            self.assertEqual(before-v.hp, u.stat('spe')*rate//100)

    def test_879_healing_requires_purging_a_removable_marker(self):
        for uid, sid in ((3541, 31536), (4636, 37321)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            u.hp = 1
            v.give('停动', 2, removable=False)
            self.assertFalse(hit(b, c, 879))
            v.give('先制', 2)
            v.give('锁回合', 1)
            self.assertFalse(hit(b, c, 879))
            self.assertEqual(u.hp, 1)
            v.turn += 1
            v.reset_turn()
            self.assertTrue(hit(b, c, 879))
            self.assertEqual((u.hp, v.value('先制'), v.value('停动')), (u.maxhp, 0, 1))

    def test_938_doubles_all_six_drops_only_when_first(self):
        for first in (True, False):
            b, c = fixture(3683, 32395, first=first)
            self.assertTrue(hit(b, c, 938))
            self.assertEqual(c.target.stages, dict.fromkeys(STAGES, -2 if first else -1))
            c.target.give('免弱化', 1)
            self.assertFalse(hit(b, c, 938))

    def test_980_first_only_seals_status_moves_in_this_turn(self):
        b, c = fixture(4765, 37907, first=False)
        v = c.target
        self.assertFalse(hit(b, c, 980))
        self.assertNotIn('封属', v.effects)
        c.first = True
        self.assertTrue(hit(b, c, 980))
        self.assertEqual((v.value('封属'), v.value('封攻')), (1, 0))
        self.assertFalse(b.execute(v, 12011, False).invalid)
        self.assertTrue(b.execute(v, 23977, False).invalid)
        v.turn += 1
        self.assertFalse(v.value('封属'))

    def test_985_seals_the_next_two_turns_only_after_steal(self):
        b, c = fixture(4126, 34594)
        u, v = c.user, c.target
        self.assertFalse(hit(b, c, 985))
        v.stages['def'] = 3
        u.give('禁止强化', 1)
        self.assertFalse(hit(b, c, 985))
        self.assertNotIn('封属', v.effects)
        u.turn += 1
        self.assertTrue(hit(b, c, 985))
        self.assertEqual((u.stages['def'], v.up), (3, 0))
        for expected in (0, 1, 1, 0):
            self.assertEqual(v.value('封属'), expected)
            v.turn += 1

    def test_1003_ice_failure_including_conversion_attempts_one_fallback(self):
        for mode in ('成功', '免异常', '弹控', '星赐', '免异常且免弱化'):
            with self.subTest(mode=mode):
                b, c = fixture(4942, 29444)
                u, v = c.user, c.target
                if mode == '星赐':
                    b.party[v.side]['星执'] = '冰封'
                elif mode != '成功':
                    for key in mode.split('且'):
                        v.give(key, 1)
                self.assertEqual(hit(b, c, 1003), mode != '免异常且免弱化')
                self.assertEqual(u.attempts, [('冰封', 1)])
                self.assertEqual('冰封' in v.status, mode == '成功')
                self.assertEqual('星赐' in v.status, mode == '星赐')
                self.assertEqual('冰封' in u.status, mode == '弹控')
                step = -1 if mode in ('免异常', '弹控', '星赐') else 0
                self.assertEqual(v.stages, dict.fromkeys(STAGES, step))

    def test_1020_only_enemy_positive_stages_prevent_doubling(self):
        for strength in (-1, 0, 1):
            b, c = fixture(4187, 27500)
            c.target.stages['acc'] = strength
            self.assertTrue(hit(b, c, 1020))
            self.assertEqual(c.user.stages, dict.fromkeys(STAGES, 1 if strength > 0 else 2))
            c.user.stages.update(dict.fromkeys(STAGES, 6))
            self.assertFalse(hit(b, c, 1020))

    def test_1061_copies_only_reversed_stages_and_clears_on_failed_reversal(self):
        for sid in (32666, 37806):
            b, c = fixture(3740, sid)
            u, v = c.user, c.target
            self.assertFalse(hit(b, c, 1061))
            v.stages.update(atk=2, spe=3, acc=-1)
            self.assertTrue(hit(b, c, 1061))
            self.assertEqual((v.stages['atk'], v.stages['spe'], v.stages['acc']), (-2, -3, -1))
            self.assertEqual((u.stages['atk'], u.stages['spe'], u.down), (2, 3, 0))
            v.stages['def'] = 1
            v.give('免弱化', 2)
            v.give('锁强化', 1)
            self.assertFalse(hit(b, c, 1061))
            self.assertEqual(v.stages['def'], 1)
            v.turn += 1
            self.assertTrue(hit(b, c, 1061))
            self.assertEqual((v.stages['def'], u.stages['def']), (0, 0))
