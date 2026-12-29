"""Outcome conditions, grants and denial windows, rule 11."""

import unittest

from pvp import registry, trial_effects, trial_passives
from pvp.state import Cast
from tests.pvp.test_trial_classic import paired, supported
from tests.pvp.test_trial_spans import advance


class OutcomeClauses(unittest.TestCase):
    def test_successor_fire(self):
        b, c = paired(4887, 29301)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        self.assertFalse(u.hp)
        self.assertTrue(v.status)
        reserve = b.teams[0][1]
        trial_passives.enter(b, reserve)
        self.assertEqual((reserve.value('增伤'), reserve.value('先制')), (0.5, 1))
        self.assertFalse(b.party[0].get('奉献强化'))

    def test_last_hp_and_fear(self):
        for uid, mid, status in [(3512, 31507, '瘫痪'), (2724, 17227, '害怕')]:
            b, c = paired(uid, mid)
            u, v = c.user, c.target
            u.hp, v.hp = 150, 151
            trial_effects.hit(b, c)
            self.assertEqual((u.hp, v.hp), (0, 1))
            self.assertIn(status, v.status)
            b, c = paired(uid, mid)
            u, v = c.user, c.target
            v.hp = u.hp
            before = u.hp
            trial_effects.hit(b, c)
            self.assertEqual((u.hp, v.hp), (before, before))

    def test_1142_and_1121(self):
        b, c = paired(4709, 28928)
        u, v = c.user, c.target
        u.hp = 315
        trial_effects.hit(b, c)
        before = v.hp
        registry.trial_event(b, u, 'turn_end')
        self.assertEqual((u.hp, before - v.hp), (1, 157))
        b, c = paired(4321, 27840)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        self.assertEqual(b.damage(v, u, 123, '固定'), 0)
        self.assertEqual(b.damage(v, u, 120, '百分比'), 120)

    def test_successive_skill_priority(self):
        b, c = paired(4658, 37433)
        u = c.user
        c.damage = 201
        move = next(m for m in u.skills if m != c.id and u.skills[m].attack)
        baseline = b.priority(0, move)
        trial_effects.hit(b, c)
        for _ in range(2):
            self.assertEqual(b.priority(0, move), baseline + 2)
            self.assertEqual(b.priority(0, move), baseline + 2)
            b.execute(u, move, True)
            advance(b)
        self.assertEqual(b.priority(0, move), baseline)

    def test_paired_stat_and_guard(self):
        b, c = paired(3840, 33173)
        u = c.user
        u.stages['atk'] = 2
        u.stages['spe'] = 1
        trial_effects.hit(b, c)
        self.assertEqual(u.shield, 100)
        b, c = paired(4629, 37259)
        u, v = c.user, c.target
        v.stages['atk'] = 2
        trial_effects.hit(b, c)
        self.assertFalse(v.up)
        self.assertEqual(u.stage('atk'), 2)
        # 2156 now grants a fallback shield if the target had none.
        self.assertEqual(b.clear_shield(u), 300)
        strike = Cast(v, u, v.skills[10008], True)
        for _ in range(2):
            self.assertEqual(b.damage(v, u, 100, '攻击', cast=strike), 30)
        self.assertEqual(b.damage(v, u, 100, '攻击', cast=Cast(v, u, v.skills[10008], True)), 100)

    def test_failed_status_compensation_and_purge(self):
        b, c = paired(3791, 38370)
        u, v = c.user, c.target
        c.damage = 281
        v.give('免异常', 1)
        trial_effects.hit(b, c)
        self.assertNotIn('烈焰诅咒', v.status)
        advance(b)
        registry.trial_event(b, u, 'used', c)
        self.assertIn('虚弱诅咒', v.status)

    def test_1235_sure_uses_right_pp_count(self):
        from pvp.move_rules import check_evasion

        b, c = paired(3766, 29023)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        check_evasion(b, Cast(v, u, v.skills[10008], True), True)
        self.assertEqual(sum(n == 0 for n in v.pp.values()), 2)

    def test_1069_reverse_and_1156_verdict(self):
        b, c = paired(4947, 38541)
        u = c.user
        u.hp = 40
        u.pp[c.id] = 0
        trial_effects.verdict(b, c, False)
        self.assertEqual(u.hp, 40)
        c.target.hp = 0
        trial_effects.verdict(b, c, True)
        self.assertEqual(u.hp, u.maxhp)
        self.assertGreater(u.pp[c.id], 0)

    def test_108(self):
        b, c = paired(3383, 30821)
        u = c.user
        mid = next(k for k, m in u.skills.items() if m.attack)
        base = b.priority(0, mid)
        trial_effects.hit(b, c)
        self.assertEqual(b.priority(0, mid), base)
        advance(b)
        self.assertEqual(b.priority(0, mid), base + 1)

    def test_old_version(self):
        for sid, eid in [
            (29301, 1059),
            (37259, 1287),
            (29023, 1235),
            (31507, 1277),
            (17227, 755),
            (30821, 1184),
        ]:
            self.assertTrue(supported(sid, eid))
            self.assertFalse(supported(sid, eid, 10))
