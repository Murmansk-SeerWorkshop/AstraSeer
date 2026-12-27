"""Rule 5 candidate hooks, exercised independently of central registration."""
import unittest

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
