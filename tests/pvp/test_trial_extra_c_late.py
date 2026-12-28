"""C-group trial clauses spanning more than one battle phase."""
import unittest
from unittest.mock import patch

from pvp import registry, trial_effects, trial_extra_c as clauses, trial_souls
from pvp.catalog import loadout
from pvp.state import Cast
from tests.pvp.clause_fixture import clause_battle
from tests.pvp.test_trial_extra_c import apply, fixture


class UseResponses(unittest.TestCase):
    def test_1039_reads_hp_after_the_soul_drain_when_healing(self):
        b, c = fixture(3437, 25573)
        if not trial_souls.get_hook(b, c.user, 'use'):
            self.skipTest('需要魂印 1209 的出招吸取')
        c.user.hp = 599
        b.execute(c.user, c.id, True)
        # The 200-point drain crosses half. Recover one third instead of all.
        self.assertEqual((c.target.hp, c.user.hp), (1000, 1199))

    def test_1039_tests_hp_before_recovery_on_this_and_later_uses(self):
        for uid, sid in ((3437, 25573), (4911, 25563)):
            with self.subTest(uid=uid, sid=sid):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                v.cover = 200  # Absorb 1209's separate pre-use drain.
                u.hp = 599
                b.execute(u, sid, True)
                self.assertEqual(u.hp, 1200)
                other = next(move for mid, move in u.skills.items() if mid != sid)
                u.turn += 3
                u.hp = 600
                cast = Cast(u, v, other, True)
                self.assertTrue(clauses.used(b, u, v, sid, 1039, (4, 3, 2), cast))
                self.assertEqual(u.hp, 1000)
                u.turn += 1
                self.assertFalse(clauses.used(b, u, v, sid, 1039, (4, 3, 2), cast))

    def test_1039_refreshes_once_even_with_both_sources_equipped(self):
        moves = [m.id for m in loadout(3437, experimental=True)]
        # Keep 25665 as the follow-up. 25666 has its own recovery (1065).
        moves[:3] = [25563, 25573, 25665]
        b = clause_battle([dict(uid=3437, moves=moves, panel={'hp': 1200})], [2724],
                          experimental=True, seed=11, rules_version=5)
        u = b.front(0)
        b.front(1).cover = 1000
        for sid in moves[:2]:
            u.hp = 600
            b.execute(u, sid, True)
            self.assertEqual(u.hp, 1000)
            u.turn += 1
        # The second source outlasts the first by one turn.
        u.turn += 2
        u.hp = 600
        b.execute(u, moves[2], True)
        self.assertEqual(u.hp, 1000)
        u.turn += 1
        u.hp = 600
        b.execute(u, moves[2], True)
        self.assertEqual(u.hp, 600)

    def test_1039_needs_a_successful_activation_and_respects_heal_block(self):
        b, c = fixture(3437, 25563)
        u = c.user
        c.target.cover = 1000
        u.hp = 500
        u.give('属性命中失效', 1)
        b.execute(u, c.id, True)
        u.turn += 1
        b.execute(u, 25665, True)
        self.assertEqual(u.hp, 500)
        u.give('禁疗', 1)
        b.execute(u, c.id, True)
        self.assertEqual(u.hp, 500)
        u.turn += 1
        b.execute(u, 25665, True)
        self.assertEqual(u.hp, 1200)

    def test_1151_reacts_to_use_before_attack_invalidation_and_can_be_purged(self):
        for uid, sid in ((3741, 26429), (3847, 26687)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                b.execute(u, sid, True)
                b.execute(v, 23977, False)
                self.assertFalse(u.up)
                v.give('封攻', 1)
                self.assertTrue(b.execute(v, 17226, False).invalid)
                self.assertEqual(set(u.stages.values()), {1})
                self.assertTrue(b.purge(u))
                self.assertTrue(b.execute(v, 17226, False).invalid)
                self.assertEqual(set(u.stages.values()), {1})

    def test_1151_second_move_starts_next_turn_and_rejects_bonus_cast(self):
        b, c = fixture(3847, 26687, first=False)
        u, v = c.user, c.target
        v.acted = True
        self.assertTrue(clauses.hit(b, c, 1151, (3, 1)))
        attack = Cast(v, u, v.skills[17226], True)
        args = b, u, v, c.id, 1151, (3, 1), attack
        self.assertFalse(clauses.opponent_use(*args))
        u.turn += 3
        attack.bonus = True
        self.assertFalse(clauses.opponent_use(*args))
        attack.bonus = False
        self.assertTrue(clauses.opponent_use(*args))
        u.turn += 1
        self.assertFalse(clauses.opponent_use(*args))

    def test_1266_status_after_use_invalidates_exactly_one_attack(self):
        b, c = fixture(4947, 25783)
        u, v = c.user, c.target
        b.execute(u, c.id, True)
        attack = Cast(v, u, v.skills[17226], False)
        self.assertFalse(clauses.opponent_used(b, u, v, c.id, 1266, (4, 1), attack))
        self.assertFalse(v.charges['封攻'])
        self.assertFalse(b.execute(v, 23977, False).invalid)
        self.assertEqual(v.charges['封攻'], 1)
        self.assertTrue(b.execute(v, 17226, True).invalid)
        self.assertFalse(v.charges['封攻'])
        self.assertFalse(b.execute(v, 17226, True).invalid)


class ReleaseSnapshot(unittest.TestCase):
    def test_1653_complete_tenths_of_original_target_maxhp_only(self):
        for hp, cap, expected in ((149, 1500, 0), (150, 1500, 30), (599, 1500, 90),
                                  (600, 1500, 120), (600, 1501, 90), (1501, 1501, 300)):
            with self.subTest(hp=hp, cap=cap):
                b, c = fixture(4765, 37917, hp=900, foe_hp=2000)
                c.target_hp_at_use, c.target_maxhp_at_use = hp, cap
                c.target.hp = 1100
                self.assertEqual(clauses.hit(b, c, 1653, (10, 30)), bool(expected))
                self.assertEqual(c.target.hp, 1100 - expected)

    def test_1653_rejects_incomplete_snapshot_and_non_hits_without_using_live_hp(self):
        for version, flag in ((4, None), (5, 'hit_muted'), (5, 'missed'), (5, 'invalid'),
                              (5, 'bonus'), (5, None)):
            with self.subTest(version=version, flag=flag):
                b, c = fixture(4765, 37917, version=version)
                c.target_hp_at_use, c.target_maxhp_at_use = 600, 1500
                if flag:
                    setattr(c, flag, True)
                elif version == 5:
                    c.target_hp_at_use = None
                self.assertFalse(clauses.hit(b, c, 1653, (10, 30)))
                self.assertEqual(c.target.hp, c.target.maxhp)
        self.assertIsNone(clauses.compile_clause(37917, 1653, (10, 31)))
        self.assertIsNone(clauses.compile_clause(34796, 1653, (10, 30)))

    def test_1653_propagates_fixed_damage_through_resistance_and_cover(self):
        b, c = fixture(4765, 37917)
        c.target_hp_at_use, c.target_maxhp_at_use = 600, 1500
        c.target.resist['固定'], c.target.cover = 25, 20
        self.assertTrue(clauses.hit(b, c, 1653, (10, 30)))
        self.assertEqual((c.target.hp, c.target.cover), (1130, 0))

    def test_1653_real_1269_recovery_between_release_and_hit_does_not_raise_bonus(self):
        b, c = fixture(4765, 37917, foe=3788, hp=1500, foe_hp=1500)
        u, v = c.user, c.target
        v.hp = 600
        v.give('免攻击', 1)
        u.give('必中', 1)
        b.execute(v, 26542, True)
        attack = b.execute(u, c.id, False)
        self.assertEqual((u.hp, attack.damage), (1000, 0))
        if not hasattr(attack, 'target_hp_at_use'):
            self.skipTest('引擎尚未接出招体力快照')
        self.assertEqual((attack.target_hp_at_use, attack.target_maxhp_at_use), (600, 1500))
        fixed = [e for e in b.ledger.report(b)['events'] if e['kind'] == '固定' and e['skill'] == c.id]
        # 辛 can share damage. Compare the request before its reduction.
        self.assertEqual([(e['before'], e['raw']) for e in fixed], [(1100, 120)])


class BranchingAttacks(unittest.TestCase):
    def test_later_segments_never_draw_another_branch_or_multiply_again(self):
        for uid, sid, eid in ((3437, 30910, 1176), (4532, 36747, 1673), (4586, 37000, 1701)):
            b, c = fixture(uid, sid)
            c.segment = 1
            with patch.object(b.rng, 'random') as draw:
                self.assertFalse(apply(b, c, eid))
                draw.assert_not_called()
            self.assertEqual((c.floor, c.multiplier), (0, 1))

    def test_1176_one_draw_per_cast_and_fixed_damage_only_on_failure(self):
        for sid, percent, multiplier in ((30910, 30, 2), (30930, 25, 4)):
            args = percent, multiplier, 300
            for success in (True, False):
                with self.subTest(sid=sid, success=success):
                    b, c = fixture(3437, sid)
                    roll = percent/100 - (.001 if success else 0)
                    with patch.object(b.rng, 'random', return_value=roll) as draw:
                        self.assertFalse(clauses.hit(b, c, 1176, args))
                        self.assertEqual(apply(b, c, 1176), success)
                        self.assertFalse(apply(b, c, 1176))
                        self.assertEqual(c.multiplier, multiplier if success else 1)
                        self.assertEqual(clauses.hit(b, c, 1176, args), not success)
                        self.assertFalse(clauses.hit(b, c, 1176, args))
                        draw.assert_called_once_with()
                    self.assertEqual(c.target.hp, 1200 if success else 900)

    @unittest.skipUnless('before_damage' in trial_effects.EXTRA_EVENTS, '需要技能伤害前回调')
    def test_forced_execution_skips_strike_but_can_still_apply_the_hit_branch(self):
        for uid, sid, roll, hp in ((3437, 30910, .05, 1200), (3437, 30910, .99, 900),
                                   (4532, 36747, .05, 0), (4532, 36747, .99, 1200)):
            with self.subTest(sid=sid, roll=roll):
                b, c = fixture(uid, sid)
                if uid == 3437:
                    c.target.cover = 200
                c.user.give('觉醒', 1)
                c.user.give('封攻', 1)
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    cast = b.execute(c.user, sid, True)
                    draw.assert_called_once_with()
                self.assertTrue(cast.bypass and cast.invalid)
                self.assertEqual((cast.damage, cast.floor, c.target.hp), (0, 0, hp))

    def test_1313_miss_kills_user_and_cancels_next_sure_move_even_after_replacement(self):
        moves = [m.id for m in loadout(3541, experimental=True)]
        moves[0] = 31662
        b = clause_battle([dict(uid=3541, moves=moves), 2724], [2724],
                          experimental=True, seed=11, rules_version=5)
        u, v = b.front(0), b.front(1)
        v.give('闪避攻击', 1)
        self.assertTrue(b.execute(u, 31662, True).missed)
        self.assertEqual((u.hp, v.hp, v.charges['技能无效']), (0, v.maxhp, 1))
        b.switch(0, 1, replacement=True)
        self.assertTrue(v.skills[23977].sure)
        self.assertTrue(b.execute(v, 23977, False).invalid)
        self.assertFalse(b.execute(v, 23977, False).invalid)

    def test_1313_hit_and_miss_are_exclusive_and_suppression_skips_both(self):
        for flag in ('hit', 'invalid', 'hit_muted', 'bypass'):
            with self.subTest(flag=flag):
                b, c = fixture(3541, 31662)
                u, v = c.user, c.target
                if flag == 'hit':
                    u.give('必中', 1)
                    b.execute(u, c.id, True)
                else:
                    c.missed = True
                    setattr(c, flag, True)
                    self.assertFalse(clauses.missed(b, u, v, c.id, 1313, (500,), c))
                    clauses.hit(b, c, 1313, (500,))
                self.assertEqual(v.hp, 700 if flag in ('hit', 'bypass') else 1200)
                self.assertEqual((u.hp, v.charges['技能无效']), (1200, 0))

        b, c = fixture(3541, 31662)
        c.target.give('闪避攻击', 1)
        c.user.charges['命中失效'] = 1
        result = b.execute(c.user, c.id, True)
        self.assertTrue(result.missed and result.hit_muted)
        self.assertEqual((c.user.hp, c.target.hp, c.target.charges['技能无效']), (1200, 1200, 0))

    @unittest.skipUnless('before_damage' in trial_effects.EXTRA_EVENTS, '需要技能伤害前回调')
    def test_1673_six_percent_ko_or_floor_before_attack_defenses(self):
        for defense, hp in (('免攻击', 1200), ('攻击转化', 1066), ('盾', 634), ('无', 534)):
            with self.subTest(defense=defense):
                b, c = fixture(4532, 36747)
                u, v = c.user, c.target
                u.give('必中', 1)
                if defense == '盾':
                    v.shield = 100
                elif defense != '无':
                    v.give(defense, 1)
                    if defense == '攻击转化':
                        v.hp = 400
                with patch.object(b.rng, 'random', return_value=.06):
                    cast = b.execute(u, c.id, True)
                self.assertEqual((cast.floor, cast.raw, v.hp), (666, 666, hp))
        for blocked in (True, False):
            b, c = fixture(4532, 36747)
            c.user.give('必中', 1)
            c.user.give('必暴', 1)
            if blocked:
                c.target.give('免暴', 1)
            with patch.object(b.rng, 'random', return_value=.0599):
                cast = b.execute(c.user, c.id, True)
            self.assertEqual((cast.invalid, cast.floor, c.target.hp), (blocked, 0, 1200 if blocked else 0))

    def test_old_rules_and_suppression_never_draw_either_attack_branch(self):
        for version, muted in ((4, False), (5, True)):
            for uid, sid, eid, args in ((3437, 30910, 1176, (30, 2, 300)), (4532, 36747, 1673, (6, 666))):
                b, c = fixture(uid, sid, version=version)
                c.hit_muted = muted
                with patch.object(b.rng, 'random') as draw:
                    self.assertFalse(apply(b, c, eid))
                    self.assertFalse(clauses.hit(b, c, eid, args))
                    draw.assert_not_called()


class EndOfTurn(unittest.TestCase):
    def test_1396_uses_current_owner_ratio_and_enemy_maxhp_on_each_pulse(self):
        b, c = fixture(3886, 26780, foe_hp=1500)
        u, v = c.user, c.target
        u.hp = 600
        b.execute(u, c.id, True)
        self.assertEqual((u.hp, v.hp), (600, 1500))
        registry.turn_end(b, u)
        self.assertEqual((u.hp, v.hp), (1100, 1000))
        u.hp = 300
        u.turn += 3
        registry.turn_end(b, u)
        self.assertEqual((u.hp, v.hp), (1050, 250))
        u.turn += 1
        registry.turn_end(b, u)
        self.assertEqual((u.hp, v.hp), (1050, 250))

    def test_1428_immediate_and_timed_drops_are_independent(self):
        for immune in (False, True):
            b, c = fixture(4126, 27346)
            u, v = c.user, c.target
            if immune:
                v.give('免弱化', 1)
            b.execute(u, c.id, True)
            initial = 0 if immune else -1
            self.assertEqual(set(v.stages.values()), {initial})
            for _ in range(4):
                registry.turn_end(b, u)
                u.turn += 1
                v.turn += 1
            for stat, stage in v.stages.items():
                pulses = 3 - int(immune) if stat in ('spe', 'acc') else 0
                self.assertEqual(stage, initial - pulses)
