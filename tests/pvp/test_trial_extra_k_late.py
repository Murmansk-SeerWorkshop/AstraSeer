"""Assigned K clauses on the actual default trial moves of 3407, 4942 and 4947."""
import unittest

from pvp import trial_extra_k_late as late
from pvp.terms import references
from tests.pvp.test_trial_extra_k import cast


def fixture(uid, sid, *, reserves=(), foe=2724):
    return cast(uid, sid, target=foe, target_hp=2000, allies=reserves, foes=(3406,))


def hit(b, c, eid):
    args, = (tuple(a) for e, a in references()['skills'][str(c.id)] if e == eid)
    return late.hit(b, c, eid, args)


class TrialKThunder(unittest.TestCase):
    def test_2478_strict_hp_immunity_conversion_and_late_control(self):
        b, c = fixture(3407, 38407, foe=4422)
        u, v = c.user, c.target
        v.hp = u.hp
        self.assertFalse(hit(b, c, 2478))
        self.assertFalse(u.attempts)
        v.hp += 1
        v.charges['免异常'] = 1
        self.assertFalse(hit(b, c, 2478))
        b.party[v.side]['星执'] = '麻痹'
        self.assertFalse(hit(b, c, 2478))
        self.assertIn('星赐', v.status)
        b.party[v.side].pop('星执')
        v.acted = True
        self.assertTrue(hit(b, c, 2478))
        self.assertEqual(v.status['麻痹'], v.turn + 2)
        self.assertFalse(hit(b, c, 2478))

    def test_38408_priority_is_pure_and_damage_uses_each_phases_status_count(self):
        b, c = fixture(3407, 38408)
        u, v = c.user, c.target
        self.assertEqual(late.priority(b, u, c.id, 2484, ()), 0)
        self.assertFalse(late.prepare(b, c, 2486, (1, 100)))
        self.assertFalse(hit(b, c, 2483))
        v.status.update(冻伤=3, 雷解=4)
        before, rng = b.snapshot(), b.rng.getstate()
        for _ in range(2):
            self.assertEqual(late.priority(b, u, c.id, 2484, ()), 2)
            self.assertEqual(late.priority(b, u, 38407, 2484, ()), 0)
        self.assertEqual((b.snapshot(), b.rng.getstate()), (before, rng))
        c.multiplier = 1.5
        self.assertTrue(late.prepare(b, c, 2486, (1, 100)))
        self.assertEqual(c.multiplier, 4.5)
        # A status applied on hit only changes the subsequent hit terms.
        v.status['麻痹'] = 2
        v.resist['百分比'] = 50
        self.assertTrue(hit(b, c, 2483))
        self.assertEqual((v.hp, c.multiplier), (1100, 4.5))
        v.cover = 900
        self.assertFalse(hit(b, c, 2483))
        self.assertEqual((v.hp, v.cover), (1100, 0))

    def test_2480_no_status_restores_all_moves_including_the_cost_and_fifth(self):
        b, c = fixture(3407, 38408)
        u, v = c.user, c.target
        self.assertFalse(hit(b, c, 2480))
        maximum = u.pp.copy()
        u.spend_pp(c.id)
        b.pp(u, -5, (38407, 38409))
        v.status['星哲'] = 2
        self.assertFalse(hit(b, c, 2480))
        v.status.clear()
        self.assertTrue(hit(b, c, 2480))
        self.assertEqual(u.pp, {k: n - (2 if k in (38407, 38409) else 0) for k, n in maximum.items()})

    def test_2487_shares_the_two_soul_counters_only_on_a_non_ko_verdict(self):
        b, c = fixture(3407, 38409)
        u = c.user
        self.assertEqual(u.soul, 2093)
        for a, d in ((3, 1), (0, 3), (1, 0), (3, 3), (0, 0)):
            with self.subTest(left=a, right=d):
                u.charges['九劫之痕'], u.charges['百炼之炎'] = a, d
                u.charges['免异常'] = 2
                before = u.charges.copy()
                self.assertFalse(late.verdict(b, c, 2487, (), True))
                self.assertEqual(u.charges, before)
                self.assertIs(late.verdict(b, c, 2487, (), False), a != d)
                average = (a+d)//2
                self.assertEqual((u.charges['九劫之痕'], u.charges['百炼之炎'],
                                  u.charges['免异常']), (average, average, 2))


class TrialKIceAndFight(unittest.TestCase):
    def test_2532_cumulative_lost_bench_hp_per_260_direct_loss_and_all_reserves(self):
        bench = [dict(uid=uid, panel={'hp': 1800}) for uid in (4000, 3524)]
        b, c = fixture(4942, 29444, reserves=bench)
        u, p, q = b.teams[0]
        v = c.target
        b.damage(v, u, 300, '固定')
        b.damage(v, p, 259, '固定')
        self.assertFalse(hit(b, c, 2532))
        b.damage(v, q, 260, '固定')
        v.shield, v.cover = 100, 300
        self.assertTrue(hit(b, c, 2532))
        self.assertEqual((v.hp, v.shield, v.cover), (1740, 100, 300))
        self.assertEqual((u.hp, p.hp, q.hp), (900, 1800, 1800))
        b.damage(v, q, 1, '固定')
        self.assertEqual(b.party[0]['场下受伤'], 520)
        self.assertTrue(hit(b, c, 2532))
        self.assertEqual((v.hp, q.hp), (1220, 1800))

    def test_2532_cannot_restore_more_than_taken_or_revive_a_reserve(self):
        b, c = fixture(4942, 29444, reserves=(4000, 3524))
        _, p, q = b.teams[0]
        p.hp, q.hp, c.target.hp = 1, 0, 43
        b.party[0]['场下受伤'] = 5000
        self.assertTrue(hit(b, c, 2532))
        self.assertEqual((c.target.hp, p.hp, q.hp), (0, 44, 0))
        self.assertFalse(hit(b, c, 2532))

    def test_2567_uses_the_2141_ice_marker_refresh_and_expiry(self):
        b, c = fixture(4942, 29445)
        u = c.user
        self.assertEqual(u.soul, 2141)
        self.assertFalse(u.value('冰呪'))
        self.assertTrue(hit(b, c, 2567))
        self.assertEqual((u.value('冰呪'), u.effects['冰呪'].stop), (1, 4))
        b.purge(u)
        u.turn = 3
        self.assertTrue(u.value('冰呪'))
        self.assertTrue(hit(b, c, 2567))
        self.assertEqual(u.effects['冰呪'].stop, 6)
        u.turn = 6
        self.assertFalse(u.value('冰呪'))

    def test_2568_requires_a_positive_reversal_and_spends_on_one_attribute_move(self):
        b, c = fixture(4942, 38522)
        u, v = c.user, c.target
        self.assertFalse(hit(b, c, 2568))
        u.stages['atk'] = -2
        u.give('锁弱化', 1)
        self.assertFalse(hit(b, c, 2568))
        self.assertEqual(u.stages['atk'], -2)
        b.purge(u)
        u.give('禁止强化', 1)
        self.assertFalse(hit(b, c, 2568))
        self.assertFalse(v.charges['封属'])
        b.purge(u)
        u.stages.update(atk=-2, spe=-3, spd=1)
        self.assertTrue(hit(b, c, 2568))
        self.assertEqual((u.stages['atk'], u.stages['spe'], u.stages['spd']), (2, 3, 1))
        self.assertFalse(b.execute(v, 17226, False).invalid)
        self.assertEqual(v.charges['封属'], 1)
        self.assertTrue(b.execute(v, 23977, False).invalid)
        self.assertFalse(v.charges['封属'])

    def test_2574_both_teams_block_bench_targeting_for_three_turns(self):
        b, c = fixture(4947, 38541, reserves=(4000,))
        for side in (0, 1):
            self.assertTrue(b.bench_target(b.teams[side][1], b.front(side)))
        self.assertTrue(hit(b, c, 2574))
        for b.turn in (1, 3, 4):
            for side in (0, 1):
                for team in b.teams:
                    self.assertIs(b.bench_target(team[1], b.front(side)), b.turn == 4)
