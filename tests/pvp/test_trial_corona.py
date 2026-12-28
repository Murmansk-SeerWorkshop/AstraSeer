"""Rule 11. Conditional loadout interactions and signature checks."""

import unittest
from pvp import registry, trial_effects
from tests.pvp.test_trial_classic import paired, supported
from tests.pvp.test_trial_watchers import cast
from tests.pvp.test_trial_spans import advance


class RosterClauses(unittest.TestCase):
    def test_singularities(self):
        b, c = paired(4450, 28167)
        u, v = c.user, c.target
        registry.opponent_use(b, cast(v, u))
        self.assertEqual(u.memory['未来奇点'], 1)
        self.assertNotIn(v.memory['解析技能'], b.actions(1))
        old = u.stage('spe')
        trial_effects.hit(b, c)
        self.assertEqual(u.memory['未来奇点'], 2)
        self.assertEqual(u.stage('spe') - old, 2)
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertEqual(u.memory['未来奇点'], 1)
        b.change(v, 1)
        v.give('必先', 2)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertFalse(v.up or v.value('必先'))
        registry.leave(b, u, reason='主动')
        self.assertFalse(v.memory['解析技能'])

    def test_frost(self):
        b, c = paired(3886, 37809)
        u = c.user
        b.party[1]['肃霜之禁'] = 118
        trial_effects.prepare(b, c)
        self.assertEqual(c.hits, 110)
        b.change(u, 1)
        trial_effects.prepare(b, c)
        self.assertEqual(c.hits, 220)
        b, c = paired(3886, 37810)
        trial_effects.hit(b, c)
        self.assertGreater(b.party[1]['肃霜之禁'], 0)
        b, c = paired(3886, 37811)
        c.user.memory['寂杀之魄'] = 3
        trial_effects.prepare(b, c)
        self.assertTrue(c.ignore_shield and c.project_attack)

    def test_seasonal_fire_and_sun(self):
        b, c = paired(4627, 28674)
        u, v = c.user, c.target
        u.status['烧伤'], v.status['烧伤'] = b.turn + 3, b.turn + 2
        trial_effects.hit(b, c)
        self.assertNotIn('烧伤', u.status)
        self.assertNotIn('烧伤', v.status)
        self.assertEqual(b.party[0]['佑灵灼火'], 3)
        advance(b)
        self.assertEqual(u.value('增伤'), 1)
        b, c = paired(4219, 38042)
        c.user.charges.clear()
        trial_effects.hit(b, c)
        self.assertTrue(c.user.charges['灼阳之焰'])

    def test_lotus(self):
        b, c = paired(4872, 38274)
        u, v = c.user, c.target
        u.charges.clear()
        u.charges['怀生菩怜态'] = 1
        trial_effects.verdict(b, c, False)
        self.assertEqual(u.charges['百天浮世络'], 3)
        self.assertFalse(u.charges['怀生菩怜态'])
        self.assertTrue(v.value('封属'))

    def test_carry_2190_and_sole_enchant(self):
        b, c = paired(4001, 29245)
        self.assertTrue(supported(29245, 2190))
        self.assertFalse(supported(29245, 2190, 10))
        u, v = c.user, c.target
        strike = cast(v, u)
        strike.crit = True
        before = v.hp
        self.assertEqual(b.damage(v, u, 120, '攻击', cast=strike), 0)
        self.assertEqual(v.hp, before)

    def test_oscar_protections(self):
        b, c = paired(3425, 38525)
        u = c.user
        u.status['烧伤'] = u.turn + 3
        u.status['冻伤'] = u.turn + 2
        registry.trial_event(b, u, 'turn_end')
        self.assertFalse(u.status)
        advance(b)
        self.assertEqual(u.value('加护先制'), 2)

    def test_1889_invalid(self):
        b, c = paired(4450, 28166)
        v = c.target
        c.invalid = True
        before = v.hp
        trial_effects.used(b, c)
        self.assertEqual(before - v.hp, 400)
        self.assertIn('疲惫', v.status)

    def test_shield_and_charges(self):
        b, c = paired(4002, 27061)
        u, v = c.user, c.target
        v.shield = 423
        trial_effects.hit(b, c)
        self.assertEqual((u.shield, v.shield), (423 + 300, 0))  # 1754 also grants 300.
        b, c = paired(4002, 33984, panel={'hp': 900})
        u, v = c.user, c.target
        before = v.hp
        trial_effects.hit(b, c)
        self.assertEqual((u.hp, before - v.hp), (450, 300))

    def test_shield_overflow(self):
        b, c = paired(3763, 29020, panel={'hp': 1000})
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        u.hp, u.shield = 812, 0
        before = v.hp
        registry.trial_event(b, u, 'used', c)
        self.assertEqual((before - v.hp, u.hp, u.shield), (188, 1000, 312))
