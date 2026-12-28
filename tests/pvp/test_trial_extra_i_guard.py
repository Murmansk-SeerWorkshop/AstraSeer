"""37087 grants one whole-attack immunity when the move itself is invalid."""
import unittest

from pvp import Battle, trial_effects, trial_extra_i as clauses
from pvp.catalog import STAGES
from pvp.terms import references
from pvp.trial_extra_i_common import key
from tests.pvp.test_trial_extra_i import fixture, opposing


SID, EID = 37087, 2006
MARKER = key(SID, EID)


class Guard(unittest.TestCase):
    def test_only_an_invalid_real_use_arms_even_when_hit_effects_are_muted(self):
        self.assertEqual(references()['skills'][str(SID)][3], [EID, []])
        self.assertEqual(clauses.compile_clause(SID, EID, ()),
                         ('invalid', 'opponent_use', 'opponent_used'))
        for version in range(1, 5):
            b, c = fixture(4599, SID, version=version)
            c.invalid = True
            self.assertFalse(clauses.invalid(b, c, EID, ()))
        b, c = fixture(4599, SID)
        c.hit_muted = True
        self.assertFalse(clauses.invalid(b, c, EID, ()))
        c.missed = True
        self.assertFalse(clauses.invalid(b, c, EID, ()))
        c.missed, c.invalid, c.bonus = False, True, True
        self.assertFalse(clauses.invalid(b, c, EID, ()))
        c.bonus = False
        self.assertFalse(c.user.charges['免攻'])
        self.assertTrue(clauses.invalid(b, c, EID, ()))
        self.assertEqual((c.user.charges['免攻'], c.user.charges[MARKER]), (1, SID))

    def test_only_the_attack_that_spent_this_charge_can_raise_the_foes_stages(self):
        b, c = fixture(4599, SID)
        u, v = c.user, c.target
        row = b, u, v, SID, EID, ()
        u.charges['免攻'] = 1
        attack = opposing(c)
        clauses.opponent_use(*row, attack)
        u.spend('免攻')
        attack.invalid = attack.blocked = True
        self.assertFalse(clauses.opponent_used(*row, attack))
        c.invalid = True
        self.assertTrue(clauses.invalid(b, c, EID, ()))
        for other in (opposing(c, attack=False), opposing(c, pierce=True), opposing(c)):
            clauses.opponent_use(*row, other)
            other.invalid = other.blocked = not other.pierce
            self.assertFalse(clauses.opponent_used(*row, other))
        attack = opposing(c)
        clauses.opponent_use(*row, attack)
        self.assertTrue(u.spend('免攻'))
        attack.invalid = attack.blocked = True
        self.assertFalse(clauses.opponent_used(*row, opposing(c, invalid=True, blocked=True)))
        self.assertTrue(clauses.opponent_used(*row, attack))
        self.assertFalse(clauses.opponent_used(*row, attack))
        self.assertNotIn(MARKER, u.charges)
        self.assertFalse(u.up)
        self.assertEqual(v.stages, dict.fromkeys(STAGES, 1))

    def test_forbidden_boost_still_exhausts_the_grant(self):
        b, c = fixture(4599, SID)
        u, v = c.user, c.target
        c.invalid = True
        self.assertTrue(clauses.invalid(b, c, EID, ()))
        v.give('禁止强化', 1)
        attack = opposing(c)
        clauses.opponent_use(b, u, v, SID, EID, (), attack)
        self.assertTrue(u.spend('免攻'))
        attack.invalid = attack.blocked = True
        self.assertFalse(clauses.opponent_used(b, u, v, SID, EID, (), attack))
        self.assertNotIn(MARKER, u.charges)
        self.assertFalse(v.up)


@unittest.skipUnless(trial_effects.covered(SID, rules_version=5)[3], '需要固有条的对手用招响应')
class GuardIntegration(unittest.TestCase):
    def test_muted_invalid_source_works_in_either_action_order(self):
        for first in (True, False):
            b = Battle([4599], [dict(uid=2724, panel={'hp': 8000})], seed=11,
                       experimental=True, rules_version=5)
            u, v = b.front(0), b.front(1)
            u.charges['技能无效'] = u.charges['命中失效'] = 1
            if first:
                u.give('先制', 1, 5)
            b.step(SID, 17226)
            if not first:
                self.assertEqual((u.charges['免攻'], u.charges[MARKER]), (1, SID))
                self.assertFalse(v.up)
                b.step(37083, 17226)
            self.assertFalse(u.charges['免攻'] or u.charges[MARKER])
            self.assertEqual(v.stages, dict.fromkeys(STAGES, 1))

    def test_timed_immunity_and_pierce_leave_the_charge_for_one_whole_multihit(self):
        b, c = fixture(4599, SID, foe=4422, hp=8000, foe_hp=8000)
        u, v = c.user, c.target
        u.give('封攻', 1)
        self.assertTrue(b.execute(u, SID, True).invalid)
        u.give('免攻', 1)
        self.assertTrue(b.execute(v, 36147, True).blocked)
        del u.effects['免攻']
        v.charges['穿免攻'] = 1
        attack = b.execute(v, 36147, True)
        self.assertTrue(attack.pierce and attack.hits > 1)
        self.assertEqual((u.charges['免攻'], u.charges[MARKER]), (1, SID))
        before = v.stages.copy()  # 36147 can grant its own boosts on hit.
        self.assertTrue(b.execute(v, 36147, True).invalid)
        self.assertEqual(v.stages, {s: before[s] + 1 for s in STAGES})
        self.assertFalse(u.charges['免攻'] or u.charges[MARKER])
