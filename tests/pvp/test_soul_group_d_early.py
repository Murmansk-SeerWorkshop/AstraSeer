"""Rule 5 candidate hooks, exercised independently of central registration."""
import unittest
from itertools import permutations

from pvp import Battle, soul_group_d_early as souls
from pvp.advice import fork
from pvp.state import Cast
from pvp.terms import references


def duel(uid, foe=2724, *, allies=(), enemies=(), hp=1200):
    # Start before these callbacks are enabled, then exercise each exactly once.
    b = Battle([dict(uid=uid, panel={'hp': hp}), *allies], [foe, *enemies],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def advance(b):
    b.turn += 1
    for side in b.order:
        u = b.front(side)
        u.turn = b.turn
        u.reset_turn()


class EarlyMarks(unittest.TestCase):
    def test_data_and_owner(self):
        self.assertEqual(set(souls.MARKS), {1914, 1919, 1953, 1972, 1973, 1966})
        for sid, (uid, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(soul=sid):
                _, u, _ = duel(uid)
                self.assertEqual((u.soul, u.soul_eid, u.trial_only), (sid, eid, True))
                self.assertEqual(references()['souls'][str(sid)], [eid, list(args)])
                self.assertTrue(active and missing)

    def test_1914_no_baseline_equality_and_higher_hp(self):
        b, u, v = duel(4712, hp=1202)
        u.hp = 450
        souls.start(b, u, v)
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 450)
        self.assertFalse(b.immune(u, '异常'))
        advance(b)
        souls.start(b, u, v)
        b.purge(u)
        self.assertFalse(b.inflict(v, u, '害怕'))
        self.assertEqual(u.hp, 450)
        v.hp = 0
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 850)
        advance(b)
        souls.start(b, u, v)
        souls.after_turn(b, u, v)
        self.assertFalse(b.immune(u, '异常'))
        self.assertEqual(u.hp, 850)

    def test_1914_lower_hp_and_departure_cancel_recovery(self):
        b, u, v = duel(4712)
        souls.start(b, u, v)
        advance(b)
        u.hp = 100
        souls.start(b, u, v)
        self.assertTrue(b.immune(u, '异常'))
        u.reset_field()
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 100)
        advance(b)
        souls.start(b, u, v)
        self.assertFalse(b.immune(u, '异常'))

    def test_1919_guard_growth_and_first_positive_hit(self):
        b, u, v = duel(4717, allies=(dict(uid=4712, panel={'hp': 2000}),))
        souls.enter(b, u, v)
        souls.start(b, u, v)
        self.assertEqual((u.maxhp, u.hp), (1212, 1200))
        self.assertFalse(b.purge(u))
        blocked = b.execute(v, 12011, True)
        self.assertTrue(blocked.invalid and blocked.blocked)
        souls.opponent_used(b, u, blocked)
        self.assertTrue(u.value('免攻'))
        v.charges['穿免攻'] = 1
        c = b.execute(v, 12011, True)
        self.assertGreater(c.damage, 0)
        souls.opponent_used(b, u, c)
        self.assertFalse(u.value('免攻'))
        u.reset_field()
        advance(b)
        souls.enter(b, u, v)
        souls.start(b, u, v)
        self.assertFalse(u.value('免攻'))
        self.assertEqual(u.maxhp, 1090)
        self.assertTrue(all(n['residual'] == 0 for n in b.ledger.report(b)['net']))

    def test_1919_team_threshold_includes_equality_and_does_not_rearm(self):
        b, u, v = duel(4717, allies=(dict(uid=4761, panel={'hp': 1200}),))
        souls.enter(b, u, v)
        souls.start(b, u, v)
        self.assertEqual((u.maxhp, u.hp, u.value('免攻')), (1080, 1080, 0))
        advance(b)
        souls.start(b, u, v)
        self.assertEqual(u.maxhp, 972)
        b, u, v = duel(4717, hp=1)
        souls.start(b, u, v)
        self.assertEqual((u.hp, u.maxhp), (1, 1))

    def test_1953_type_checks_are_bidirectional(self):
        # The neutral case and a strong/weak pair do not supply both immunities.
        for foe, protected, factor in ((3425, True, 1), (4971, True, 4/3),
                                       (3516, False, 1), (4712, False, 8/7)):
            with self.subTest(foe=foe):
                b, u, v = duel(4749, foe)
                souls.start(b, u, v)
                self.assertEqual(b.immune(u, '异常'), protected)
                self.assertEqual(b.immune(u, '弱化'), protected)
                c = Cast(u, v, u.skills[37881], True, multiplier=2)
                souls.prepare(b, c)
                self.assertAlmostEqual(c.multiplier, 2 * factor)
                for mid, missed in ((29025, False), (37881, True)):
                    c = Cast(u, v, u.skills[mid], False, missed=missed)
                    souls.prepare(b, c)
                    self.assertEqual(c.multiplier, 1)

    def test_1953_finish_only_against_weaker_type(self):
        for foe, weaker in ((4712, True), (4971, False), (3516, False)):
            with self.subTest(foe=foe):
                b, u, v = duel(4749, foe)
                u.hp = 100
                v.pp[next(iter(v.pp))] = 0
                before = dict(v.pp)
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 500 if weaker else 100)
                self.assertEqual(v.pp, {k: max(0, n-int(weaker)) for k, n in before.items()})

    def test_1972_one_turn_reflection_and_type_branches(self):
        for foe, boost, reduction in ((4355, 0, 0), (4586, 1, 0), (4995, 0, .5), (4358, 1, .5)):
            with self.subTest(foe=foe):
                b, u, v = duel(4761, foe)
                souls.enter(b, u, v)
                b.pp(u, -2)
                before = dict(u.pp)
                souls.start(b, u, v)
                self.assertEqual(u.pp, {k: n+boost for k, n in before.items()})
                self.assertEqual(b.damage(v, u, 100, '攻击'), 100*(1-reduction))
                self.assertEqual(b.damage(v, u, 100, '固定'), 100)
                self.assertFalse(b.inflict(v, u, '麻痹'))
                self.assertIn('麻痹', v.status)
                for mid in u.skills:
                    self.assertEqual(souls.priority_bonus(b, u, mid), boost)
                advance(b)
                self.assertTrue(b.inflict(v, u, '麻痹'))
                self.assertEqual(souls.priority_bonus(b, u, 37928), 0)

    def test_1973_count_roster_traits_once_and_apply_curse(self):
        b, u, v = duel(4762, dict(uid=2724, traits=['瞬杀']),
                       enemies=(dict(uid=4712, traits={'瞬杀': 5}), 4765))
        souls.enter(b, u, v)
        souls.start(b, u, v)
        self.assertEqual(u.memory['魔王咒怨'], 2)
        self.assertAlmostEqual(u.temp['增伤'], .1)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 90)
        self.assertEqual(b.damage(v, u, 100, '百分比'), 100)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        self.assertEqual(u.memory['魔王咒怨'], 2)
        self.assertAlmostEqual(u.temp['增伤'], .1)

    def test_1972_recovery_requires_a_complete_log_of_no_attempts(self):
        for tried in ('none', 'outgoing', 'incoming', 'reset'):
            with self.subTest(tried=tried):
                b, u, v = duel(4761)
                souls.enter(b, u, v)
                u.hp = 200
                if tried == 'incoming':
                    b.inflict(v, u, '麻痹')
                elif tried == 'outgoing':
                    v.give('弹控', 1)
                    b.inflict(u, v, '麻痹')
                elif tried == 'reset':
                    u.reset_turn()
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 600 if tried == 'none' else 200)
                advance(b)
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 600 if tried == 'none' else 200)

    def test_1973_curse_attack_floor_roll_is_per_cast_before_shields(self):
        b, u, v = duel(4762)
        c = Cast(u, v, u.skills[37912], True)
        souls.prepare(b, c)
        self.assertEqual((c.floor, b.rng.draws), (0, []))
        u.memory['魔王咒怨'] = 2
        for invalid, missed in ((True, False), (False, True)):
            c = Cast(u, v, u.skills[37912], True, invalid=invalid, missed=missed)
            souls.prepare(b, c)
            self.assertEqual((c.floor, b.rng.draws), (0, []))
        for seed, success in ((31, True), (1, False)):
            b.rng.seed(seed)
            c = Cast(u, v, u.skills[37912], True, floor=80)
            souls.prepare(b, c)
            self.assertEqual(c.floor, v.maxhp if success else 80)
            self.assertEqual(c._formula['curse_floor']['probability'], .06)
        self.assertEqual(len(b.rng.draws), 2)

    def test_1973_knockout_checks_six_stats_and_independent_fork(self):
        b, u, v = duel(4762)
        souls.enter(b, u, v)
        before = dict(u.base)
        c = Cast(u, v, u.skills[37912], True)
        souls.verdict(b, c, False)
        self.assertEqual(u.memory['魔王咒怨'], 0)
        self.assertEqual(u.base, before)
        other = fork(b, 5)
        v.hp = 0
        souls.verdict(b, c, True)
        self.assertEqual(u.base, {k: n+35 for k, n in before.items()})
        self.assertEqual((u.maxhp, u.hp), (1235, 1200))
        self.assertEqual(u.memory['魔王咒怨'], 2)
        self.assertEqual(other.front(0).base, before)
        advance(b)
        souls.start(b, u, v)
        self.assertAlmostEqual(u.temp['增伤'], .1)

    def test_1966_only_paralysis_and_priority_query_is_pure(self):
        b, u, v = duel(4765)
        b.inflict(v, u, '害怕', 3)
        souls.start(b, u, v)
        self.assertEqual(souls.priority_bonus(b, u, 29043), 0)
        advance(b)
        b.inflict(v, u, '麻痹')
        souls.start(b, u, v)
        self.assertEqual(set(u.status), {'害怕'})
        before = (b.snapshot(), dict(u.temp), b.rng.getstate(), list(b.log))
        for mid in u.skills:
            self.assertEqual(souls.priority_bonus(b, u, mid), 1)
        self.assertEqual(souls.priority_bonus(b, u, 0), 0)
        self.assertEqual(before, (b.snapshot(), dict(u.temp), b.rng.getstate(), b.log))
        advance(b)
        souls.start(b, u, v)
        self.assertEqual(souls.priority_bonus(b, u, 37908), 0)

    def test_1914_count_selected_status_moves_even_when_no_cast_follows(self):
        b, u, v = duel(4712)
        for cmd in ('switch:1', 'wait', 37743):
            souls.selected(b, u, v, cmd, 12011)
        self.assertEqual(u.charges['虐龙古咒'], 0)
        v.give('必中', 5)
        b.change(v, 2)
        souls.selected(b, u, v, 28933, 12011)
        self.assertTrue(v.value('必中'))
        # This action was prevented by control. The next selection is still even.
        advance(b)
        souls.selected(b, u, v, 28937, 12011)
        souls.use(b, u, v, Cast(u, v, u.skills[28937], False))
        self.assertEqual((u.charges['虐龙古咒'], v.up, v.value('必中')), (2, 0, 1))
        advance(b)
        b.change(v, 1)
        souls.selected(b, u, v, 28934, 12011)
        souls.use(b, u, v, Cast(u, v, u.skills[28934], True))
        self.assertEqual((u.charges['虐龙古咒'], v.up, v.value('必中')), (3, 6, 0))
        u.reset_field()
        u.entries += 1
        souls.selected(b, u, v, 28936, 12011)
        self.assertEqual(u.charges['虐龙古咒'], 1)

    def test_1914_temporal_guards_on_cast_and_departure(self):
        b, u, v = duel(4712)
        v.give('必中', 2)
        c = Cast(u, v, u.skills[28933], True)
        souls.use(b, u, v, c)
        souls.selected(b, u, v, 28933, 12011)
        souls.use(b, u, v, Cast(u, v, u.skills[28933], False, bonus=True))
        u.entries += 1
        souls.use(b, u, v, c)
        self.assertTrue(v.value('必中'))

    def test_1919_hit_ends_immunity_once_before_post_use(self):
        b, u, v = duel(4717, allies=(dict(uid=4761, panel={'hp': 1400}),))
        souls.enter(b, u, v)
        c = Cast(v, u, v.skills[12011], True)
        souls.on_attack(b, u, v, c)
        self.assertTrue(u.value('免攻'))
        c.damage = 7
        souls.on_attack(b, u, v, c)
        self.assertFalse(u.value('免攻'))
        before = b.ledger.report(b)['rules']
        souls.opponent_used(b, u, c)
        self.assertEqual(before, b.ledger.report(b)['rules'])

    def test_1953_opponent_use_success_and_partial_stat_change(self):
        for floor in (False, True):
            with self.subTest(at_floor=floor):
                b, u, v = duel(4749)
                if floor:
                    v.stages['def'] = -6
                c = Cast(v, u, v.skills[23977], True)
                souls.opponent_use(b, u, v, c)
                self.assertEqual((v.stages['def'], v.stages['spe']), (-6 if floor else -1, -1))
                self.assertEqual(v.stages['spd'], 0)
                attack = Cast(u, v, u.skills[37883], False)
                self.assertEqual(souls.priority_bonus(b, u, 29025), 0)
                self.assertIsNone(souls.damage_bonus(b, u, v, attack))
                advance(b)
                self.assertEqual([souls.priority_bonus(b, u, mid) for mid in u.skills], [1]*5)
                self.assertEqual(souls.damage_bonus(b, u, v, attack), 1)
                self.assertIsNone(souls.damage_bonus(b, u, v, Cast(u, v, u.skills[29025], True)))
                advance(b)
                self.assertEqual(souls.priority_bonus(b, u, 37883), 0)
                self.assertIsNone(souls.damage_bonus(b, u, v, attack))

    def test_1953_failed_debuff_evades_then_cleanses_only_after_purge(self):
        for locked in (True, False):
            b, u, v = duel(4749)
            b.inflict(v, u, '害怕')
            v.give('免弱化', 3)
            if locked:
                v.give('锁回合', 1)
            souls.opponent_use(b, u, v, Cast(v, u, v.skills[12011], True))
            self.assertTrue(u.value('闪避攻击'))
            self.assertIn('害怕', u.status)
            self.assertTrue(v.value('免弱化'))
            souls.finish(b, u, v)
            self.assertEqual('害怕' in u.status, locked)
            self.assertEqual(bool(v.value('免弱化')), locked)
            advance(b)
            self.assertFalse(u.value('闪避攻击'))
            self.assertEqual(souls.priority_bonus(b, u, 29026), 0)

    def test_1972_opening_and_bench_entry_track_actual_reflection(self):
        for attempted, chance, expected in ((False, 0, 600), (True, 0, 600), (True, 1, 200)):
            with self.subTest(attempted=attempted, chance=chance):
                b, u, v = duel(4761)
                souls.enter(b, u, v)
                if attempted:
                    b.inflict(v, u, '害怕', chance=chance)
                u.reset_turn()  # Opening and replacements pass through Battle.start.
                souls.start(b, u, v)
                u.hp = 200
                souls.finish(b, u, v)
                self.assertEqual(u.hp, expected)
                self.assertEqual('害怕' in v.status, bool(chance))
                self.assertNotIn('害怕', u.status)
                advance(b)
                souls.start(b, u, v)
                souls.finish(b, u, v)
                self.assertEqual(u.hp, expected)

    def test_1972_immunity_notice_survives_turn_reset_but_not_next_entry(self):
        b, u, v = duel(4761)
        souls.enter(b, u, v)
        u.hp = 100
        souls.status_immunity(b, u, v, '害怕')
        u.reset_turn()
        souls.start(b, u, v)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 100)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        souls.finish(b, u, v)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 500)

    def test_1973_bench_initialization_counts_traits_once_and_no_active_bonus(self):
        b, ally, v = duel(4712, dict(uid=2724, traits=['瞬杀']),
                          allies=(4762,), enemies=(dict(uid=4761, traits={'瞬杀': 5}),))
        u = b.teams[0][1]
        souls.initialize(b, u, v)
        souls.initialize(b, u, v)
        self.assertEqual(u.memory['魔王咒怨'], 2)
        self.assertFalse(u.temp['增伤'] or u.value('减伤'))
        b.switch(ally.side, 1)
        self.assertEqual(u.memory['魔王咒怨'], 2)
        self.assertAlmostEqual(u.temp['增伤'], .1)
        self.assertAlmostEqual(u.value('减伤'), .1)

    def test_1973_verdict_refreshes_immunity_on_crossing_ten(self):
        b, u, v = duel(4762)
        u.memory['魔王咒怨'] = 8
        souls.start(b, u, v)
        c = Cast(u, v, u.skills[37912], True)
        self.assertFalse(u.value('免控制类异常'))
        v.hp = 0
        souls.verdict(b, c, True)
        self.assertEqual(u.memory['魔王咒怨'], 10)
        self.assertTrue(u.value('免控制类异常'))
        self.assertAlmostEqual(u.temp['增伤'], .5)

    def test_1973_full_hp_purges_and_does_not_enable_heal(self):
        b, u, v = duel(4762)
        v.give('必中', 2)
        b.change(v, 1)
        u.shield, u.cover = 100, 50
        souls.opponent_use(b, u, v, Cast(v, u, v.skills[23977], True))
        self.assertFalse(v.value('必中') or v.up)
        b.damage(v, u, 200, '攻击')
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.shield, u.cover), (1100, 0, 50))

    def test_1973_wounded_gains_both_then_heals_only_remaining_barriers(self):
        b, u, v = duel(4762)
        u.hp, u.shield, u.cover = 699, 20, 35
        v.give('必中', 2)
        souls.opponent_use(b, u, v, Cast(v, u, v.skills[12011], True))
        self.assertTrue(v.value('必中'))
        self.assertEqual((u.shield, u.cover), (270, 285))
        self.assertEqual(b.damage(v, u, 300, '攻击'), 30)
        self.assertEqual(b.damage(v, u, 60, '固定'), 0)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.shield, u.cover), (894, 0, 225))
        advance(b)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 894)

    def test_1973_control_immunity_is_specific_and_starts_at_ten(self):
        for n in (9, 10, 11):
            b, u, v = duel(4762)
            u.memory['魔王咒怨'] = n
            souls.start(b, u, v)
            b.purge(u)
            self.assertEqual(bool(u.value('免控制类异常')), n >= 10)
            self.assertFalse(b.immune(u, '异常'))
            self.assertTrue(b.inflict(v, u, '中毒'))
            if hasattr(b, '_conditional_immunity'):  # e02fa2f and later
                self.assertEqual(b.inflict(v, u, '麻痹'), n < 10)

    def test_1973_defeat_only_at_final_retirement(self):
        for mode in ('defeat', 'alive', 'sacrifice', 'silent', 'vanished'):
            with self.subTest(mode=mode):
                b, u, v = duel(4762, dict(uid=2724, panel={'hp': 1001}))
                if mode != 'alive':
                    u.hp, u.out = 0, True
                if mode == 'sacrifice':
                    u.temp['主动退场'] = 1
                if mode == 'silent':
                    u.temp['不触发遗愿'] = 1
                if mode == 'vanished':
                    u.memory['消逝'] = 1
                souls.defeated(b, u, v)
                self.assertEqual(v.hp, 650 if mode == 'defeat' else 1001)
                self.assertEqual(v.maxhp, v.hp)

    def test_1966_light_only_new_eligible_slots_and_ignore_fifth(self):
        b, u, v = duel(4765)
        b.pp(u, -3)
        before = dict(u.pp)
        v.give('免异常', 1)
        for mid in (37908, 29044, 29044):
            souls.use(b, u, v, Cast(u, v, u.skills[mid], True))
        self.assertNotIn('麻痹', v.status)
        self.assertEqual((u.memory['雷辰'], u.memory['雷辰连线']), (1, 100))
        self.assertEqual(u.pp, {k: n+1 for k, n in before.items()})
        v.effects.clear()
        souls.use(b, u, v, Cast(u, v, u.skills[37907], True))
        self.assertIn('麻痹', v.status)
        self.assertEqual((u.memory['雷辰'], u.memory['雷辰连线']), (2, 2100))
        # A name containing 雷 in the middle does not qualify.
        b = Battle([dict(uid=4765, moves=[10168, 20085, 10171, 37906])], [2724],
                   experimental=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        souls.use(b, u, v, Cast(u, v, u.skills[10168], True))
        self.assertEqual(u.memory['雷辰'], 0)

    def test_1966_sign_118_all_permutations_and_awakening_window(self):
        # Four complete encodings in sign/118. Each decimal digit denotes
        # the order in which the corresponding slot was lit (units = slot 1).
        winners = {(4, 1, 3, 2), (3, 4, 2, 1), (1, 2, 4, 3), (2, 3, 1, 4)}
        for order in permutations((1, 2, 3, 4)):
            with self.subTest(order=order):
                b, u, v = duel(4765)
                u.hp = 350
                for slot in order:
                    mid = tuple(u.skills)[slot-1]
                    souls.use(b, u, v, Cast(u, v, u.skills[mid], True))
                self.assertFalse(u.value('觉醒'))
                self.assertEqual(u.hp, 350 if order in winners else u.maxhp)
                b.inflict(v, u, '中毒')
                b.change(u, -1)
                souls.after_turn(b, u, v)
                self.assertEqual(u.memory['雷辰'], 4 if order in winners else 0)
                self.assertEqual(bool(u.status or u.down), order not in winners)
                for n in range(1, 5):
                    advance(b)
                    souls.start(b, u, v)
                    self.assertEqual(bool(u.value('觉醒')), order in winners and n <= 3)
                self.assertEqual((u.memory['雷辰'], u.memory['雷辰连线']), (0, 0))

    def test_1966_full_progress_resets_on_departure_and_incomplete_persists(self):
        for n in (2, 4):
            with self.subTest(lights=n):
                b, u, v = duel(4765)
                for slot in (1, 2, 4, 3)[:n]:
                    mid = tuple(u.skills)[slot-1]
                    souls.use(b, u, v, Cast(u, v, u.skills[mid], True))
                souls.after_turn(b, u, v)
                advance(b)
                self.assertEqual(bool(u.value('觉醒')), n == 4)
                souls.leave(b, u, v, '主动')
                u.reset_field()
                u.entries += 1
                souls.enter(b, u, v)
                self.assertEqual((u.memory['雷辰'], u.memory['雷辰连线']), (2, 21) if n == 2 else (0, 0))
                self.assertFalse(u.memory['觉醒截止'] or u.value('觉醒'))

    def test_1966_declared_use_refills_spent_pp_even_on_seal_and_reflection(self):
        b, u, v = duel(4765)
        v.give('弹控', 1)
        u.give('封属', 1)
        mid = 29044
        before = dict(u.pp)
        u.spend_pp(mid)
        self.assertEqual(u.pp[mid], before[mid]-1)
        souls.use(b, u, v, Cast(u, v, u.skills[mid], True))
        self.assertEqual(u.pp, before)
        self.assertIn('麻痹', u.status)
        self.assertNotIn('麻痹', v.status)
        u.spend_pp(mid)
        souls.use(b, u, v, Cast(u, v, u.skills[mid], True))
        self.assertEqual(u.pp[mid], before[mid]-1)
