"""H 组 1172～2021 的多阶段试验回归。"""
import unittest
from unittest.mock import patch

from pvp import trial_extra_h_middle as h
from pvp.catalog import loadout
from pvp.state import Cast
from pvp.terms import references, trigger_tag
from pvp.trial_effects import covered
from tests.pvp.test_trial_extra_h import isolated_battle


def fixture(uid, sid, *, allies=()):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[3] = sid
    owner = dict(uid=uid, moves=moves, panel={'hp': 1200})
    b = isolated_battle([owner, *allies], [dict(uid=4422, panel={'hp': 1500})], seed=7)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], True)


def args(c, eid):
    return h.CLAUSES[eid][2][c.id]


def launch(b, c, eid):
    return h.hit(b, c, eid, args(c, eid))


def event(b, c, eid, callback, *payload):
    return callback(b, c.user, c.target, c.id, eid, args(c, eid), *payload)


class MiddleListeners(unittest.TestCase):
    def test_signatures_and_legacy_rules(self):
        for eid, (tag, phases, sources) in h.CLAUSES.items():
            self.assertEqual(trigger_tag(eid), tag)
            self.assertTrue(all(callable(getattr(h, p)) for p in phases))
            for sid, numbers in sources.items():
                slot = references()['skills'][str(sid)].index([eid, list(numbers)])
                for version in range(1, 5):
                    self.assertFalse(covered(sid, rules_version=version)[slot])
        for missing in (1172, 1393, 1454, 1708, 1725, 1839):
            self.assertNotIn(missing, h.CLAUSES)

    def test_1226_reduces_direct_damage_only_then_checks_actual_loss(self):
        for uid, sid, amount in ((3425, 25635, 300), (4853, 29230, 200), (4902, 29349, 300)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            u.hp = 500
            def adjust(kind, n):
                return event(b, c, 1226, h.incoming_damage, kind, n, None)
            self.assertEqual(adjust('攻击', 400), 400)
            self.assertFalse(event(b, c, 1226, h.turn_end))
            self.assertTrue(launch(b, c, 1226))
            for kind in ('固定', '百分比', '真实'):
                self.assertEqual(adjust(kind, 400), 400)
            self.assertEqual(adjust('攻击', 400), 400-amount)
            self.assertEqual(adjust('攻击', 50), 0)
            b.damage(v, u, 10, '固定')
            u.shield = 1
            self.assertEqual(b.damage(v, u, amount+1, '攻击'), 0)
            self.assertEqual(u.shield, 0)
            self.assertTrue(event(b, c, 1226, h.turn_end))
            self.assertEqual((u.hp, v.hp), (490+amount, 1500-amount))
            u.turn += 1
            u.reset_turn()
            self.assertEqual(b.damage(v, u, amount+1, '攻击'), 1)
            self.assertFalse(event(b, c, 1226, h.turn_end))
            u.turn += 2
            self.assertEqual(adjust('攻击', 400), 400)

    def test_1226_late_cast_delays_only_if_direct_damage_already_prevents_reward(self):
        for earlier in (0, 1):
            b, c = fixture(3425, 25635)
            c.target.acted = True
            b.damage(c.target, c.user, earlier, '攻击')
            launch(b, c, 1226)
            self.assertEqual(event(b, c, 1226, h.turn_end), not earlier)
            c.user.turn += 3
            self.assertEqual(event(b, c, 1226, h.incoming_damage, '攻击', 350, None),
                             50 if earlier else 350)
            b.purge(c.user)
            self.assertEqual(event(b, c, 1226, h.incoming_damage, '攻击', 350, None), 350)

    def test_1240_requires_final_nonko_then_spends_on_the_next_skill_including_status(self):
        b, c = fixture(5000, 31143)
        u, v = c.user, c.target
        self.assertFalse(h.verdict(b, c, 1240, (1, 3), True))
        self.assertFalse(event(b, c, 1240, h.used, c))
        self.assertTrue(h.verdict(b, c, 1240, (1, 3), False))
        b.purge(u)
        follow = Cast(u, v, u.skills[25678], False, bonus=True)
        self.assertFalse(event(b, c, 1240, h.used, follow))
        follow.bonus = False
        self.assertTrue(event(b, c, 1240, h.used, follow))
        self.assertEqual(v.hp, 1100)
        self.assertFalse(event(b, c, 1240, h.used, c))

    def test_1294_clear_every_target_before_two_statuses_and_no_empty_fallback(self):
        for uid, sid in ((4697, 28906), (3532, 31614), (3532, 38064), (4921, 38451)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            v.cover = 310
            before = b.rng.getstate()
            self.assertFalse(launch(b, c, 1294))
            self.assertEqual(before, b.rng.getstate())
            self.assertFalse(event(b, c, 1294, h.turn_end))
            for p in (u, v):
                p.stages.update(atk=2, spa=-1)
                p.shield = 99
            v.charges['免异常'] = 1
            with patch.object(b.rng, 'sample', return_value=['疲惫', '中毒']):
                self.assertTrue(launch(b, c, 1294))
            for p in (u, v):
                self.assertEqual((p.up, p.down, p.shield), (0, 0, 0))
            self.assertEqual((v.cover, set(v.status)), (310, {'中毒'}))
            self.assertFalse(event(b, c, 1294, h.turn_end))

    def test_1294_both_failed_grants_one_matching_end_of_turn_drain(self):
        b, c = fixture(3532, 31614)
        u, v = c.user, c.target
        u.hp, v.shield = 300, 10
        v.give('免异常', 1)
        launch(b, c, 1294)
        self.assertEqual((len(u.attempts), v.hp), (2, 1500))
        self.assertFalse(h.turn_end(b, u, v, 38064, 1294, ()))
        b.purge(u)
        self.assertTrue(event(b, c, 1294, h.turn_end))
        self.assertEqual((u.hp, v.hp), (800, 1000))
        self.assertFalse(event(b, c, 1294, h.turn_end))

    def test_1378_only_fallback_pulses_for_three_turns_and_can_be_purged(self):
        for roll in (.499, .50):
            b, c = fixture(4554, 28442)
            u = c.user
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertTrue(launch(b, c, 1378))
                draw.assert_called_once_with()
            self.assertEqual(set(u.stages.values()), {2 if roll < .5 else 1})
            for t in range(4):
                self.assertEqual(event(b, c, 1378, h.turn_end), roll == .5 and t < 3)
                u.turn += 1
            if roll == .5:
                self.assertEqual(tuple(u.stages.values()), (4, 1, 1, 1, 4, 4))
                with patch.object(b.rng, 'random', return_value=.5):
                    launch(b, c, 1378)
                b.purge(u)
                self.assertFalse(event(b, c, 1378, h.turn_end))

    def test_1378_if_the_boost_is_blocked_the_timed_fallback_survives(self):
        b, c = fixture(4554, 28442)
        c.user.give('禁止强化', 1)
        with patch.object(b.rng, 'random', return_value=0):
            launch(b, c, 1378)
        self.assertFalse(event(b, c, 1378, h.turn_end))
        c.user.turn += 1
        self.assertTrue(event(b, c, 1378, h.turn_end))
        self.assertEqual(c.user.up, 3)

    def test_1303_and_1785_check_full_before_drain_and_heal_every_living_reserve(self):
        for uid, sid, eid in ((3550, 25899, 1303), (4706, 28885, 1303), (4761, 29056, 1785)):
            b, c = fixture(uid, sid, allies=(2724, 4468, 4125))
            u, v = c.user, c.target
            a, d, out = b.teams[0][1:]
            a.hp, d.hp, out.hp = 100, 100, 0
            self.assertFalse(event(b, c, eid, h.used, c))
            u.hp = 1100
            launch(b, c, eid)
            self.assertTrue(event(b, c, eid, h.used, c))
            self.assertEqual((u.hp, v.hp, a.hp, d.hp, out.hp), (1200, 1000, 100, 100, 0))
            event(b, c, eid, h.used, c)
            self.assertEqual((a.hp, d.hp, out.hp), (200, 200, 0))
            for hp in (599, 600):
                u.hp, v.hp = hp, 1500
                event(b, c, eid, h.used, c)
                self.assertEqual(v.hp, 500 if hp == 599 and eid == 1303 else 1000)
            b.purge(u)
            self.assertFalse(event(b, c, eid, h.used, c))

    def test_1842_compares_absolute_hp_and_drains_only_actual_damage(self):
        b, c = fixture(4712, 28936)
        u, v = c.user, c.target
        launch(b, c, 1842)
        for hp, expected in ((800, 250), (799, 350)):
            u.hp, v.hp, v.cover = hp, 800, 10
            self.assertTrue(event(b, c, 1842, h.used, c))
            self.assertEqual((u.hp, v.hp), (hp+expected-10, 810-expected))
        v.give('免固定', 1)
        self.assertFalse(event(b, c, 1842, h.used, c))

    def test_1849_clears_either_side_then_counts_only_later_landed_attacks(self):
        for uid, sid, count in ((4468, 36390, 1), (4861, 38228, 2)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            u.stages['atk'] = 2
            u.give('锁强化', 1)
            self.assertFalse(launch(b, c, 1849))
            v.stages['acc'] = -1
            self.assertTrue(launch(b, c, 1849))
            self.assertEqual((u.up, v.down), (1, 0))
            self.assertFalse(event(b, c, 1849, h.used, c))
            status = next(m for m in u.skills.values() if not m.attack)
            self.assertFalse(event(b, c, 1849, h.used, Cast(u, v, status, False)))
            self.assertFalse(event(b, c, 1849, h.used, Cast(u, v, c.move, False, missed=True)))
            for _ in range(count):
                self.assertTrue(event(b, c, 1849, h.used, Cast(u, v, c.move, False)))
            self.assertFalse(event(b, c, 1849, h.used, Cast(u, v, c.move, False)))
            self.assertEqual(v.hp, 1500-500*count)

    def test_1849_recast_consumes_the_old_grant_before_replacing_it(self):
        b, c = fixture(4468, 36390)
        u, v = c.user, c.target
        for expected in (False, True):
            use = Cast(u, v, c.move, True)
            v.stages['spe'] = 2
            self.assertTrue(launch(b, use, 1849))
            self.assertEqual(event(b, c, 1849, h.used, use), expected)
        self.assertTrue(event(b, c, 1849, h.used, Cast(u, v, c.move, False)))
        self.assertEqual(v.hp, 500)

    def test_1849_and_timed_effects_do_not_follow_a_departed_source(self):
        for uid, sid, eid in ((4468, 36390, 1849), (4697, 28907, 2021)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            v.stages['acc'] = -1
            launch(b, c, eid)
            event(b, c, eid, h.used, c)
            u.reset_field()
            u.entries += 1
            u.hp = 500
            self.assertFalse(event(b, c, eid, h.used, c))
            self.assertFalse(event(b, c, eid, h.used, Cast(u, v, c.move, True)))
            self.assertEqual((u.hp, v.hp), (500, 1500))

    def test_1855_checks_current_stages_and_keeps_heal_independent_of_damage(self):
        b, c = fixture(4933, 29426)
        u, v = c.user, c.target
        launch(b, c, 1855)
        u.hp, u.stages['spe'] = 200, 1
        event(b, c, 1855, h.used, c)
        self.assertEqual((u.hp, v.hp), (800, 1500))
        b.clear_stages(u)
        u.give('禁疗', 1)
        self.assertTrue(event(b, c, 1855, h.used, c))
        self.assertEqual((u.hp, v.hp), (800, 1000))

    def test_2021_low_hp_replaces_heal_and_regular_uses_include_misses(self):
        b, c = fixture(4697, 28907)
        u, v = c.user, c.target
        launch(b, c, 2021)
        for index, flag in enumerate(('missed', 'invalid', 'hit_muted', 'first')):
            u.hp, v.hp = (599 if index % 2 else 600), 1500
            follow = Cast(u, v, u.skills[37683], False)
            setattr(follow, flag, True)
            self.assertTrue(event(b, c, 2021, h.used, follow))
            self.assertEqual((u.hp, v.hp), (949, 1150) if index % 2 else (950, 1500))
            u.turn += 1
        self.assertFalse(event(b, c, 2021, h.used, c))
