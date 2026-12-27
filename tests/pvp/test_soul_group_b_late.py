"""Rule 5 trial callbacks, using native casts and state without registering hooks."""
import unittest
from unittest.mock import patch

from pvp import Battle, soul_group_b_late as souls
from pvp.soul_terms import _verified
from pvp.state import Cast, RESTRICT


def fixture(mark, *, allies=(), foe=2724):
    # Keep opening effects on both sides independent of later rule-5 registration.
    uid = souls.MARKS[mark][0]
    left = [dict(uid=uid, soul=mark, panel={'hp': 1200}), 2724, *allies]
    b = Battle(left, [dict(uid=foe, panel={'hp': 3000})], experimental=True, audit=True, rules_version=4)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, attack=True, **flags):
    return Cast(u, v, next(m for m in u.skills.values() if m.attack == attack), True, **flags)


def advance(u):
    u.turn += 1
    u.reset_turn()


class LateSoulTests(unittest.TestCase):
    def test_all_bindings_and_unrelated_soul(self):
        self.assertEqual(set(souls.MARKS), {1356, 2051, 1357, 1389, 1409, 2028, 1410, 1438, 1992})
        for mark, (uid, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(mark=mark):
                _, u, _ = fixture(mark)
                self.assertEqual((u.uid, u.soul_eid), (uid, eid))
                self.assertEqual(_verified(mark, eid, args), args)
                self.assertTrue(active and missing)
        b, u, v = fixture(1389)
        u.soul = 1690   # Existing soul of 4163 must never receive 1389.
        u.stages['atk'] = 1
        c = cast(u, v, damage=100)
        before = b.snapshot(), b.rng.getstate()
        souls.enter(b, u, v)
        souls.start(b, u, v)
        souls.prepare(b, c)
        souls.after_attack(b, c)
        souls.used(b, c)
        souls.opponent_used(b, u, cast(v, u))
        souls.finish(b, u, v)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_1356_2051_abnormal_shield_and_one_pp_clear(self):
        for mark in (1356, 2051):
            for owner in (None, 'self', 'opponent'):
                with self.subTest(mark=mark, owner=owner):
                    b, u, v = fixture(mark)
                    if owner:
                        (u if owner == 'self' else v).status['冻伤'] = 2
                    souls.start(b, u, v)
                    self.assertEqual(u.shield, 400 if owner else 0)
                    self.assertEqual(sum(n == 0 for n in v.pp.values()), int(bool(owner) and mark == 1356))

    def test_1356_2051_priority_tracks_previous_use_through_prepare_only(self):
        for mark in (1356, 2051):
            b, u, v = fixture(mark)
            attack, status = cast(u, v), cast(u, v, False)
            self.assertEqual(souls.priority_bonus(b, u, attack.id), 0)
            u.last_move = attack.id   # engine sets this before prepare
            souls.prepare(b, attack)
            self.assertEqual(u.temp['增伤'], 0)
            souls.used(b, attack)
            state = b.snapshot(), b.rng.getstate()
            self.assertEqual([souls.priority_bonus(b, u, c.id) for c in (attack, status, attack)], [1, 0, 1])
            self.assertEqual((b.snapshot(), b.rng.getstate()), state)
            with patch.object(b.rng, 'randint', return_value=100) as draw:
                souls.prepare(b, attack)
                self.assertEqual(u.temp['增伤'], 1 if mark == 1356 else .5)
                self.assertEqual(draw.call_count, int(mark == 1356))
            souls.used(b, attack)
            self.assertEqual(u.temp['增伤'], 0)
            u.reset_field()
            self.assertEqual(souls.priority_bonus(b, u, attack.id), 0)

    def test_1356_2051_change_type_heal_and_status_failures(self):
        for mark in (1356, 2051):
            b, u, v = fixture(mark)
            souls.used(b, cast(u, v, missed=True))
            self.assertEqual(u.attempts, [])
            v.give('免异常', 1)
            u.hp = 1100
            souls.used(b, cast(u, v, False, invalid=True))
            self.assertEqual(u.hp, 1200)
            self.assertEqual(v.hp, 2600 if mark == 1356 else 1900)
            self.assertEqual(len(u.attempts), 1)
            if mark == 2051:
                self.assertNotIn(u.attempts[0][0], RESTRICT)
            souls.finish(b, u, v)
            self.assertEqual(v.hp, 1600 if mark == 1356 else 1900)

    def test_1356_success_does_not_schedule_end_drain(self):
        b, u, v = fixture(1356)
        souls.used(b, cast(u, v))
        souls.used(b, cast(u, v))
        self.assertEqual(len(v.status), 1)
        souls.finish(b, u, v)
        self.assertEqual(v.hp, 3000)

    def test_2051_first_use_layers_and_pp_threshold(self):
        b, u, v = fixture(2051)
        move = cast(u, v)
        for _ in range(6):
            souls.used(b, move)
            u.reset_field()
        self.assertEqual(u.memory['旧日之晷'], 5)
        u.hp = 200
        u.pp[move.id] -= 11
        souls.start(b, u, v)
        self.assertEqual(u.hp, 200)
        advance(u)
        u.pp[move.id] -= 1
        souls.start(b, u, v)
        self.assertEqual((u.hp, u.pp[move.id]), (u.maxhp, move.move.pp))

    def test_2051_abnormal_at_start_vs_shield_at_finish_and_stay(self):
        b, u, v = fixture(2051)
        u.hp = 200
        souls.start(b, u, v)
        u.shield, v.shield = 200, 150
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 550)
        self.assertIn('衰弱', v.status)
        souls.used(b, cast(u, v))
        advance(u)
        souls.start(b, u, v)
        b.cleanse(v)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 550)
        self.assertEqual(v.status, {})

    def test_1357_paralysis_is_sampled_twice_at_different_phases(self):
        b, u, v = fixture(1357)
        v.status['麻痹'] = 2
        souls.start(b, u, v)
        souls.finish(b, u, v)
        self.assertEqual(u.value('魂印先制'), 0)
        b.cleanse(v)
        for c in (cast(u, v, invalid=True), cast(u, v, missed=True),
                  cast(u, v, hit_muted=True), cast(u, v, False)):
            souls.used(b, c)
        self.assertEqual(v.hp, 3000)
        souls.used(b, cast(u, v, damage=0))
        self.assertEqual(v.hp, 2000)
        souls.finish(b, u, v)
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 0)
        advance(u)
        self.assertEqual([souls.priority_bonus(b, u, i) for i in u.skills], [1]*5)
        souls.used(b, cast(u, v, damage=20))
        self.assertEqual(v.hp, 2000)
        advance(u)
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 0)

    def test_1389_sum_positive_levels_only_and_shield_fallback(self):
        for shield, chance, immune, damage, bonus in (
                (0, .1, False, 75, 0), (1, .49, False, 90, 0),
                (1, .5, False, 90, 1), (1, .1, True, 90, 1)):
            b, u, v = fixture(1389)
            u.stages.update(atk=2, spe=1, spa=-2)
            u.shield = shield
            if immune:
                v.give('免异常', 1)
            with patch.object(b.rng, 'random', return_value=chance) as draw:
                souls.after_attack(b, cast(u, v))
                souls.after_attack(b, cast(u, v, damage=100))
                self.assertEqual(draw.call_count, shield)
            self.assertEqual((v.hp, u.stages['atk']), (3000-damage, 2+bonus))
            self.assertEqual('石化' in v.status, bool(shield and not bonus))

    def test_1389_status_conversion_is_failure_and_ko_stops_followup(self):
        b, u, v = fixture(1389)
        u.shield = 10
        b.party[v.side]['星执'] = '石化'
        with patch.object(b.rng, 'random', return_value=.1):
            souls.after_attack(b, cast(u, v, damage=1))
            self.assertEqual((u.up, list(v.status)), (6, ['星赐']))
            v.hp = 1
            souls.after_attack(b, cast(u, v, damage=1))
        self.assertEqual((v.hp, len(u.attempts)), (0, 1))

    def test_1409_entry_survivors_and_damage_reduction(self):
        for mode, shield, loss in (('alive', 350, 100), ('fallen', 250, 75), ('vanished', 250, 100)):
            b, u, v = fixture(1409)
            ally = b.teams[0][1]
            if mode != 'alive':
                ally.hp, ally.out = 0, True
                ally.memory['消逝'] = int(mode == 'vanished')
            souls.enter(b, u, v)
            self.assertEqual(u.shield, shield)
            self.assertFalse(b.purge(u))
            for kind in ('固定', '百分比'):
                self.assertEqual(b.damage(v, u, 100, kind), loss)

    def test_1409_hit_counter_or_pp_and_status_recovery(self):
        for abnormal, roll, fixed, pp in ((False, .49, 300, 0), (False, .5, 0, 2), (True, .1, 0, 0)):
            b, u, v = fixture(1409)
            u.hp = 300
            if abnormal:
                u.status['疲惫'] = 2
            souls.start(b, u, v)
            b.cleanse(u)
            with patch.object(b.rng, 'random', return_value=roll), patch.object(b.rng, 'randint', side_effect=max):
                for c in (cast(v, u, invalid=True), cast(v, u, missed=True),
                          cast(v, u, hit_muted=True), cast(v, u, False), cast(v, u)):
                    souls.opponent_used(b, u, c)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (700 if abnormal else 300, 3000-fixed))
            self.assertEqual(v.pp, {i: max(0, m.pp-pp) for i, m in v.skills.items()})

    def test_2028_dragon_or_life_state_counts_once_without_playable_extras(self):
        b, u, v = fixture(2028, allies=(4586, 4126, 3022))
        _, other, dragon, fallen, vanished = b.teams[0]
        dragon.hp = fallen.hp = vanished.hp = 0
        vanished.memory['消逝'] = 1
        souls.enter(b, u, v)
        self.assertEqual((u.shield, len(b.teams[0])), (500, 5))
        c = cast(u, v)
        souls.prepare(b, c)
        self.assertAlmostEqual(u.temp['增伤'], .5)
        souls.used(b, c)
        for c in (cast(u, v, False), cast(u, v, invalid=True)):
            souls.prepare(b, c)
            self.assertEqual(u.temp['增伤'], 0)
        other.hp = 0
        c = cast(u, v)
        souls.prepare(b, c)
        self.assertAlmostEqual(u.temp['增伤'], .6)

    def test_ordinary_bonus_adds_to_existing_increase_across_segments_then_resets(self):
        for mark in (1356, 2051, 2028):
            with self.subTest(mark=mark):
                b, u, v = fixture(mark)
                u.give('增伤', 1, .2)
                u.temp['增伤'] = .1
                souls.used(b, cast(u, v))
                first = cast(u, v, power=100)
                with patch.object(b.rng, 'randint', return_value=50):
                    souls.prepare(b, first)
                for segment in (first, cast(u, v, power=100)):
                    b.strike(segment)
                    self.assertAlmostEqual(segment.multiplier, 1.6 if mark == 2028 else 1.8)
                souls.used(b, first)
                self.assertEqual((u.value('增伤'), u.temp['增伤']), (.2, .1))

    def test_interrupted_bonus_does_not_leak_on_same_turn_reentry(self):
        b, u, v = fixture(2028)
        u.temp['增伤'] = .2
        souls.prepare(b, cast(u, v))
        self.assertEqual(u.temp['增伤'], .5)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        self.assertEqual(u.temp['增伤'], .2)

    def test_1410_steal_only_if_an_opposing_boost_exists(self):
        for boost, locked in ((0, False), (2, False), (2, True)):
            b, u, v = fixture(1410)
            u.status['烧伤'] = 2
            v.stages['atk'] = boost
            if locked:
                v.give('锁强化', 1)
            souls.start(b, u, v)
            self.assertEqual(u.stages['atk'], 0 if locked else boost)
            self.assertEqual(len(v.status), 0 if boost else 2)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_1410_strict_damage_threshold_after_reduction(self):
        b, u, v = fixture(1410)
        souls.start(b, u, v)
        for raw in (600, 602):
            c = cast(v, u)
            c.damage = b.damage(v, u, raw, '攻击', cast=c)
            self.assertEqual(c.damage, raw//2)
            souls.opponent_used(b, u, c)
            self.assertEqual('失明' in v.status, raw > 600)
        advance(u)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_1438_1992_burn_priority_and_distinct_stage_floors(self):
        for mark, expected in ((1438, 2), (1992, -1)):
            b, u, v = fixture(mark)
            v.stages.update(atk=3, spe=-2, spa=-6)
            v.status['烧伤'] = 2
            v.give('必中', 1)
            souls.finish(b, u, v)
            self.assertEqual((v.stages['atk'], v.stages['spe'], v.stages['spa']), (expected, -3, -6))
            self.assertEqual(v.value('必中'), 1)
            advance(u)
            self.assertEqual([souls.priority_bonus(b, u, i) for i in u.skills], [1]*5)

    def test_1438_1992_purge_success_vs_protection_and_actual_heal(self):
        for mark in (1438, 1992):
            b, u, v = fixture(mark)
            u.hp = 1150
            v.give('必中', 1)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp, v.value('必中')), (1150, 3000, 0))
            v.give('锁回合', 1)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (1200, 2950 if mark == 1992 else 2600))

    def test_1992_pp_fifth_first_only_after_failed_purge_and_partial_recovery(self):
        for initial in (100, 1000):
            b, u, v = fixture(1992, foe=4126)
            u.hp = initial
            v.pp.update(dict(zip(v.pp, (7, 1, 0, 3, 4))))
            before = list(v.pp.values())
            souls.finish(b, u, v)
            self.assertEqual(list(v.pp.values()), [3, 0, 0, 2, 3] if initial == 100 else before)
        b, u, v = fixture(1992)
        u.hp = 100
        before = v.pp.copy()
        souls.finish(b, u, v)
        self.assertEqual(v.pp, before)

    def test_1992_blessing_consumed_by_hit_only(self):
        b, u, v = fixture(1992)
        souls.enter(b, u, v)
        for c in (cast(u, v, False), cast(u, v, missed=True), cast(u, v, invalid=True)):
            self.assertEqual(souls.priority_bonus(b, u, c.id), int(c.move.attack))
            souls.prepare(b, c)
            souls.used(b, c)
            self.assertFalse(c.crit)
            self.assertEqual(u.up, 0)
        c = cast(u, v)
        souls.prepare(b, c)
        self.assertTrue(c.crit)
        souls.used(b, cast(u, v, hit_muted=True))
        self.assertEqual(u.up, 0)
        souls.used(b, c)
        self.assertEqual(set(u.stages.values()), {1})
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)

    def test_no_effect_on_defeated_or_departed_targets(self):
        for mark in (1357, 1389, 1992):
            b, u, v = fixture(mark)
            u.stages['atk'] = 2
            v.status['麻痹'] = 2
            souls.start(b, u, v)
            c = cast(u, v, damage=100)
            v.entries += 1
            souls.used(b, c)
            souls.after_attack(b, c)
            self.assertEqual(v.hp, 3000)
            u.hp, v.hp = 100, 0
            souls.finish(b, u, v)
            self.assertEqual(u.hp, 100)
