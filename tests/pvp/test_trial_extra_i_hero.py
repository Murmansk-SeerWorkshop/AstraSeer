"""The three inherent moves of 4800 share a battle-start soul counter."""
import unittest

from pvp import Battle, trial_effects, trial_extra_i as clauses
from pvp.state import Cast
from tests.pvp.test_trial_extra_i import fixture


SLOTS = ((38086, 2345), (29149, 2346), (29150, 2347))


def active(b, c, eid, mid=None):
    return clauses.allow_zero_pp(b, c.user, c.target, c.id, eid, (), mid if mid is not None else c.id)


class HeroMoves(unittest.TestCase):
    def test_threshold_queries_are_pure_and_only_apply_to_their_own_slot(self):
        for sid, eid in SLOTS:
            b, c = fixture(4800, sid)
            u = c.user
            u.pp[sid] = 0
            for value, valid in ((None, False), (True, False), (3., False), (2, False), (3, True), (5, True)):
                u.memory['英雄之耀'] = value
                before = b.snapshot(), b.ledger.report(b), b.rng.getstate()
                for _ in range(2):
                    self.assertIs(active(b, c, eid), valid)
                    self.assertFalse(active(b, c, eid, 38088))
                    self.assertFalse(active(b, c, eid, float(sid)))
                    self.assertEqual(clauses.priority(b, u, sid, eid, ()), int(valid and eid == 2345))
                self.assertEqual((b.snapshot(), b.ledger.report(b), b.rng.getstate()), before)
            b.rules_version = 4
            self.assertFalse(active(b, c, eid))
            self.assertEqual(clauses.priority(b, u, sid, eid, ()), 0)

    def test_cleanse_and_purge_are_separate_inherent_use_effects(self):
        for sid, eid in SLOTS[1:]:
            b, c = fixture(4800, sid)
            u, v = c.user, c.target
            u.give('增伤', 2, .4)
            u.give('锁强化', 2, removable=False)
            u.status['烧伤'] = u.turn + 2
            args = b, u, v, sid, eid, ()
            self.assertFalse(clauses.use(*args, c))
            u.memory['英雄之耀'] = 3
            self.assertFalse(clauses.use(*args, Cast(u, v, u.skills[38088], True)))
            self.assertFalse(clauses.use(*args, Cast(u, v, c.move, True, bonus=True)))
            c.hit_muted = True
            self.assertTrue(clauses.use(*args, c))
            self.assertEqual(bool(u.status), eid != 2346)
            self.assertEqual(bool(u.value('增伤')), eid != 2347)
            self.assertTrue(u.value('锁强化'))
            self.assertFalse(clauses.use(*args, c))


@unittest.skipUnless(all(trial_effects.covered(s, rules_version=5)[0] for s, _ in SLOTS),
                     '需要技能的零 PP 查询与出招时点')
class HeroTeam(unittest.TestCase):
    def test_real_team_counts_and_empty_slots(self):
        for teammates, layers in (([2724, 4866], 2), ([2724, 4866, 4163], 3),
                                  ([2724, 4866, 4163, 4840], 4)):
            for sid, eid in SLOTS:
                b = Battle([4800, *teammates], [3507], seed=11,
                           rules_version=5, experimental=True, audit=True)
                u = b.front(0)
                self.assertEqual(u.memory['英雄之耀'], layers)
                u.pp[sid] = u.pp[38088] = 0
                before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
                for _ in range(2):
                    self.assertEqual(sid in b.actions(0), layers >= 3)
                    self.assertNotIn(38088, b.actions(0))
                    self.assertEqual(b.priority(0, 38086), 3 + int(layers >= 3))
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
                cast = b.execute(u, sid, True)
                self.assertEqual(cast is not None, layers >= 3)

    def test_control_prevents_use_but_seal_does_not_refund_pp_or_cancel_cleanup(self):
        for sid, eid in SLOTS[1:]:
            b = Battle([4800, 2724, 4866, 4163], [3507], seed=11,
                       rules_version=5, experimental=True, audit=True)
            u = b.front(0)
            u.pp[sid] = 3
            u.status['疲惫'] = u.turn + 2
            u.give('增伤', 2, .4)
            self.assertIsNone(b.execute(u, sid, True))
            self.assertEqual((u.pp[sid], u.value('增伤')), (3, .4))
            del u.status['疲惫']
            u.status['烧伤'] = u.turn + 2
            u.charges['封属'] = 1
            self.assertTrue(b.execute(u, sid, True).invalid)
            self.assertEqual(u.pp[sid], 2)
            self.assertEqual('烧伤' in u.status, eid != 2346)
            self.assertEqual(bool(u.value('增伤')), eid != 2347)
