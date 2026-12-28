"""Use and after-use reactions with real opposing skill categories."""
import unittest
from unittest.mock import patch

from pvp import trial_extra_i as clauses
from pvp.state import CONTROL
from pvp.terms import references
from tests.pvp.test_trial_extra_i import apply, fixture, opposing


def respond(b, c, eid, attack, *, phase='opponent_used', **flags):
    args, = (tuple(a) for e, a in references()['skills'][str(c.id)] if e == eid)
    return getattr(clauses, phase)(b, c.user, c.target, c.id, eid, args, opposing(c, attack, **flags))


class OpponentUse(unittest.TestCase):
    def test_703_max_hp_is_the_basis_not_the_target_of_the_reduction(self):
        for uid, sid in ((3507, 25036), (3954, 26950)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid, foe_hp=1202)
                v = c.target
                v.hp, v.cover, v.resist['百分比'] = 700, 50, 25
                self.assertTrue(apply(b, c, 703))
                self.assertFalse(respond(b, c, 703, True, phase='opponent_use'))
                self.assertTrue(respond(b, c, 703, False, phase='opponent_use', invalid=True))
                self.assertEqual((v.hp, v.maxhp, v.cover), (450, 1202, 0))
                self.assertTrue(b.purge(c.user))
                self.assertFalse(respond(b, c, 703, False, phase='opponent_use'))
                self.assertEqual(v.hp, 450)

    def test_800_next_two_turns_only_and_806_separate_on_same_move(self):
        for sid, duration in ((24701, 3), (29345, 4)):
            with self.subTest(sid=sid):
                b, c = fixture(4444, sid)
                u, v = c.user, c.target
                self.assertTrue(apply(b, c, 800))
                if sid == 24701:
                    self.assertTrue(apply(b, c, 806))
                    self.assertTrue(respond(b, c, 806, True))
                    self.assertEqual(u.up, 6)
                self.assertFalse(respond(b, c, 800, True, phase='opponent_use'))
                u.turn += duration-1
                self.assertTrue(respond(b, c, 800, False, phase='opponent_use'))
                self.assertFalse(u.value('承伤上限'))
                for expected in (250, 250, 301):
                    u.turn += 1
                    self.assertFalse(respond(b, c, 800, False, phase='opponent_use'))
                    self.assertEqual(b.damage(v, u, 301, '攻击'), expected)

    def test_944_current_owner_defenses_once_per_attack_before_hit(self):
        for uid, sid, loss in ((3724, 26390, 175), (3541, 29016, 200)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                u.base.update({'def': 100, 'spd': 300})
                self.assertTrue(apply(b, c, 944))
                u.stages['def'] = 2
                self.assertFalse(respond(b, c, 944, False, phase='opponent_use'))
                self.assertTrue(respond(b, c, 944, True, phase='opponent_use', hits=4, missed=True))
                self.assertEqual(v.hp, 1200-loss)
                v.give('免百分比', 1)
                self.assertFalse(respond(b, c, 944, True, phase='opponent_use'))
                self.assertEqual(v.hp, 1200-loss)

    def test_1140_attack_only_and_paralysis_survives_next_turn(self):
        b, c = fixture(4358, 27933)
        self.assertTrue(apply(b, c, 1140))
        self.assertFalse(respond(b, c, 1140, False, phase='opponent_use'))
        self.assertTrue(respond(b, c, 1140, True, phase='opponent_use'))
        self.assertEqual(c.target.status['麻痹'], c.target.turn+2)
        b.cleanse(c.target)
        c.target.give('免异常', 1)
        self.assertFalse(respond(b, c, 1140, True, phase='opponent_use'))
        self.assertFalse(c.target.status)

    def test_1269_drain_actual_loss_even_if_attack_misses(self):
        b, c = fixture(3724, 28380, foe_hp=1500)
        u, v = c.user, c.target
        u.hp, v.cover = 100, 90
        self.assertTrue(apply(b, c, 1269))
        self.assertFalse(respond(b, c, 1269, False, phase='opponent_use'))
        self.assertTrue(respond(b, c, 1269, True, phase='opponent_use', missed=True))
        self.assertEqual((u.hp, v.hp, v.cover), (510, 1090, 0))
        v.hp = 55
        self.assertTrue(respond(b, c, 1269, True, phase='opponent_use'))
        self.assertEqual((u.hp, v.hp), (565, 0))

    def test_1311_all_six_stages_only_on_status_moves_unless_immune(self):
        b, c = fixture(4853, 29215)
        self.assertTrue(apply(b, c, 1311))
        self.assertFalse(respond(b, c, 1311, True, phase='opponent_use'))
        self.assertTrue(respond(b, c, 1311, False, phase='opponent_use'))
        self.assertEqual(c.target.down, 6)
        c.target.give('免弱化', 1)
        self.assertFalse(respond(b, c, 1311, False, phase='opponent_use'))
        self.assertEqual(set(c.target.stages.values()), {-1})


class OpponentUsed(unittest.TestCase):
    def test_469_actual_chance_and_ailment_after_status_move(self):
        for uid, sid, status in ((13311, 23685, '疲惫'), (3378, 25501, '疲惫'),
                                 (3407, 25584, '麻痹'), (4126, 27346, '害怕')):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                self.assertTrue(apply(b, c, 469))
                with patch.object(b.rng, 'random', side_effect=[.6, .599]) as draw:
                    self.assertFalse(respond(b, c, 469, True))
                    draw.assert_not_called()
                    if sid == 23685:
                        self.assertFalse(respond(b, c, 469, False))
                    self.assertTrue(respond(b, c, 469, False))
                    self.assertEqual(draw.call_count, 2 if sid == 23685 else 0)
                self.assertEqual(c.target.status[status], c.target.turn+2)

    def test_806_wait_if_opponent_already_acted_and_count_uses_not_segments(self):
        for sid in (25572, 25665):
            with self.subTest(sid=sid):
                b, c = fixture(3437, sid, first=False)
                c.target.acted = True
                self.assertTrue(apply(b, c, 806))
                self.assertFalse(respond(b, c, 806, True))
                c.user.turn += 1
                self.assertFalse(respond(b, c, 806, False))
                for flags in ({'hits': 3}, {'invalid': True}, {'missed': True}):
                    self.assertTrue(respond(b, c, 806, True, **flags))
                    c.user.turn += 1
                self.assertFalse(respond(b, c, 806, True))
                self.assertEqual(set(c.user.stages.values()), {3})

    def test_1077_fallback_blocks_only_status_hit_effects_after_failure(self):
        for sid, name in ((25872, '害怕'), (29102, '石化')):
            with self.subTest(sid=sid):
                b, c = fixture(3516, sid)
                v = c.target
                self.assertTrue(apply(b, c, 1077))
                self.assertFalse(respond(b, c, 1077, False))
                self.assertTrue(respond(b, c, 1077, True))
                self.assertIn(name, v.status)
                self.assertNotIn('属性命中失效', v.effects)
                b.cleanse(v)
                b.party[v.side]['星执'] = name
                self.assertTrue(respond(b, c, 1077, True))
                self.assertIn('星赐', v.status)
                self.assertNotIn('封属', v.effects)
                for expected in (0, 1, 1, 0):
                    self.assertEqual(v.value('属性命中失效'), expected)
                    v.turn += 1

    def test_1348_sample_twice_and_only_purge_if_neither_applies(self):
        for immunity in (0, 1, 2):
            with self.subTest(immunity=immunity):
                b, c = fixture(3724 if immunity else 4712, 28380 if immunity else 28935)
                v = c.target
                v.charges['免异常'] = immunity
                v.give('先制', 3)
                self.assertTrue(apply(b, c, 1348))
                with patch.object(b.rng, 'sample', return_value=['麻痹', '害怕']) as draw:
                    self.assertFalse(respond(b, c, 1348, True))
                    draw.assert_not_called()
                    self.assertTrue(respond(b, c, 1348, False))
                    draw.assert_called_once_with(CONTROL, 2)
                self.assertEqual((len(v.status), v.value('先制')), (2-immunity, int(immunity < 2)))

    def test_1372_failed_burn_purges_unless_locked(self):
        b, c = fixture(4853, 38173)
        v = c.target
        self.assertTrue(c.move.fifth)
        v.give('先制', 3)
        self.assertTrue(apply(b, c, 1372))
        self.assertFalse(respond(b, c, 1372, False))
        self.assertTrue(respond(b, c, 1372, True))
        self.assertIn('焚烬', v.status)
        self.assertTrue(v.value('先制'))
        v.charges['免异常'] = 2
        v.give('锁回合', 1)
        self.assertFalse(respond(b, c, 1372, True))
        self.assertTrue(v.value('先制'))
        v.turn += 1
        self.assertTrue(respond(b, c, 1372, True))
        self.assertFalse(v.value('先制'))

    def test_2099_damage_uses_requested_heal_even_when_prevented(self):
        b, c = fixture(4586, 28534, hp=900)
        u, v = c.user, c.target
        u.hp = 800
        self.assertTrue(apply(b, c, 2099))
        self.assertFalse(respond(b, c, 2099, True))
        self.assertTrue(respond(b, c, 2099, False))
        self.assertEqual((u.hp, v.hp), (900, 900))
        u.hp = 100
        u.give('禁疗', 1)
        v.resist['百分比'] = 50
        self.assertTrue(respond(b, c, 2099, False))
        self.assertEqual((u.hp, v.hp), (100, 750))
