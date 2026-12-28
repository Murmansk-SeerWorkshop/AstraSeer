"""The first C clauses that require the rules-5 event dispatcher."""
import unittest
from unittest.mock import patch

from pvp import registry, trial_effects, trial_extra_c as clauses
from pvp.state import Cast
from tests.pvp.test_trial_extra_c import fixture


class EndOfAction(unittest.TestCase):
    def test_523_attack_only_arms_the_boost_until_action_end(self):
        for version, muted, step in ((4, False, 0), (5, True, 0), (5, False, 1)):
            with self.subTest(version=version, muted=muted):
                b, c = fixture(3541, 15939, version=version)
                u = c.user
                u.give('必中', 1)
                u.charges['命中失效'] = int(muted)
                b.execute(u, c.id, True)
                self.assertFalse(u.up)
                b.purge(u)
                b.action_end(u)
                self.assertEqual((u.up, u.stages['spa']), (step, step))
                b.action_end(u)
                self.assertEqual(u.stages['spa'], step)

    def test_967_samples_target_defenses_at_action_end_once_and_respects_cover(self):
        b, c = fixture(4004, 33994, foe_hp=3000)
        u, v = c.user, c.target
        u.give('必中', 1)
        cast = b.execute(u, c.id, True)
        self.assertEqual(v.maxhp-v.hp, cast.damage)
        v.base.update({'def': 100, 'spd': 300})
        v.stages['def'] = 2
        v.cover, v.resist['百分比'] = 20, 20
        before = v.hp
        b.action_end(u)
        self.assertEqual((before-v.hp, v.cover), (120, 0))
        self.assertFalse(clauses.action_end(b, u, v, c.id, 967, (35,)))
        self.assertEqual(before-v.hp, 120)

    def test_967_never_transfers_pending_damage_to_another_entry(self):
        b, c = fixture(4004, 33994)
        self.assertTrue(clauses.hit(b, c, 967, (35,)))
        c.target.entries += 1
        self.assertFalse(clauses.action_end(b, c.user, c.target, c.id, 967, (35,)))
        self.assertEqual(c.target.hp, c.target.maxhp)


class ConditionalDamage(unittest.TestCase):
    def test_600_male_bonus_is_ordinary_additive_and_scoped_to_the_hit(self):
        b, c = fixture(3986, 33891, foe=3378, foe_hp=5000)
        u, v = c.user, c.target
        other = Cast(u, v, u.skills[33893], True)
        for cast, muted, expected in ((other, False, False), (c, True, False), (c, False, True)):
            cast.hit_muted = muted
            before = b.snapshot(), b.ledger.report(b), b.rng.getstate()
            for _ in range(2):
                self.assertEqual(registry.damage_bonus(b, cast), 0)
            self.assertIs(clauses.before_damage(b, u, v, c.id, 600, (1, 100, 50, 7), cast), expected)
            self.assertEqual(cast.multiplier, 2 if expected else 1)
            self.assertEqual((b.snapshot(), b.ledger.report(b), b.rng.getstate()), before)
        self.assertFalse(clauses.hit(b, c, 600, (1, 100, 50, 7)))

    @unittest.skipUnless('before_damage' in trial_effects.EXTRA_EVENTS, '需要技能伤害前回调')
    def test_600_adds_to_soul_and_star_without_scaling_the_floor_or_extra_rate(self):
        b, c = fixture(3986, 33891, foe=3378, foe_hp=5000)
        u = c.user
        u.give('增伤', 1, .5)
        u.give('必中', 1)
        result = b.execute(u, c.id, True)
        self.assertEqual(result.multiplier, 2.5)
        self.assertFalse(u.attempts)
        u.status['星赐'] = 3
        u.give('额外增伤', 1, .25)
        u.give('最低伤害', 1, 2500)
        result = b.execute(u, c.id, True)
        self.assertAlmostEqual(result.multiplier, 2.8 * 1.25)
        self.assertEqual(result.raw, 2500)

    def test_600_other_gender_only_rolls_for_fatigue_after_landing(self):
        b, c = fixture(3986, 33891)
        u, v = c.user, c.target
        args = (1, 100, 50, 7)
        with patch.object(b.rng, 'random', side_effect=[.5, .499]) as draw:
            self.assertFalse(clauses.before_damage(b, u, v, c.id, 600, args, c))
            c.missed = True
            self.assertFalse(clauses.hit(b, c, 600, args))
            draw.assert_not_called()
            c.missed = False
            self.assertFalse(clauses.hit(b, c, 600, args))
            self.assertTrue(clauses.hit(b, c, 600, args))
            self.assertEqual(draw.call_count, 2)
        self.assertIn('疲惫', v.status)

    def test_563_requires_later_special_attack_hp_loss_and_expires(self):
        b, c = fixture(4853, 29230, foe_hp=5000)
        u, v = c.user, c.target
        u.give('必中', 3)
        b.execute(u, c.id, True)
        attack = Cast(u, v, u.skills[38172], True, damage=100)
        self.assertFalse(clauses.after_attack(b, u, v, c.id, 563, (2,), attack))
        u.turn += 1
        attack.damage = 0
        self.assertFalse(clauses.after_attack(b, u, v, c.id, 563, (2,), attack))
        u.turn += 1
        landed = b.execute(u, 38172, True)
        self.assertGreater(landed.damage, 0)
        self.assertIn('烧伤', v.status)
        b.cleanse(v)
        u.turn += 1
        self.assertFalse(clauses.after_attack(b, u, v, c.id, 563, (2,), landed))
        self.assertFalse(v.status)


class OpponentReactions(unittest.TestCase):
    def test_690_enemy_clearing_on_its_own_move_seals_the_next_turn_once(self):
        b, c = fixture(4532, 28294, foe=3407, hp=8000, foe_hp=8000)
        u, v = c.user, c.target
        b.step(28294, 38408)
        self.assertNotIn('失强封属', u.effects)
        b.step(28383, 38408)
        self.assertGreater(u.up, 0)
        # Isolate 690 from 2093's new attribute priority penalty.
        u.charges.pop('格劳恩斯·属性限制', None)
        b.step(28383, 38407)
        self.assertEqual((u.up, v.value('封属')), (0, 1))
        reactions = [row for row in b.ledger.report(b)['rules']
                     if row.get('source_skill') == 28294 and row.get('seerapi') == [
                         dict(effect_id=690, args=[3])]]
        self.assertEqual(len(reactions), 1)
        log = b.step(28383, 29361)
        self.assertTrue(any('技能无效' in line for line in log))
        self.assertFalse(v.value('封属'))

    def test_690_without_enemy_use_or_action_end_seals_now_and_only_if_cleared(self):
        for uid, sid in ((13311, 23771), (4532, 28294), (4502, 28294)):
            with self.subTest(uid=uid, sid=sid):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                self.assertTrue(clauses.hit(b, c, 690, (3,)))
                u.turn += 1
                v.turn += 1
                self.assertFalse(clauses.boosts_cleared(b, u, v, sid, 690, (3,), {}))
                self.assertFalse(v.value('封属'))
                u.stages['acc'] = 1
                self.assertTrue(b.clear_stages(u))
                self.assertTrue(v.value('封属'))
                self.assertTrue(b.execute(v, 23977, False).invalid)
                v.turn += 1
                self.assertFalse(v.value('封属'))

    def test_724_uses_one_half_chance_per_landed_attack_including_zero_damage(self):
        b, c = fixture(4706, 28882)
        u, v = c.user, c.target
        v.acted = True
        u.hp = 350
        self.assertTrue(clauses.hit(b, c, 724, (4, 50, 1)))
        strike = Cast(v, u, v.skills[12011], True, hits=3, hit_muted=True)
        with patch.object(b.rng, 'random', side_effect=[.5, .499]) as draw:
            def react():
                return clauses.on_attack(b, u, v, c.id, 724, (4, 50, 1), strike)

            self.assertFalse(react())
            u.turn += 1
            strike.missed = True
            self.assertFalse(react())
            draw.assert_not_called()
            strike.missed = False
            self.assertFalse(react())
            self.assertEqual(u.hp, 350)
            self.assertTrue(react())
            self.assertEqual(u.hp, u.maxhp)
            self.assertTrue(b.purge(u))
            self.assertFalse(react())
            self.assertEqual(draw.call_count, 2)

    def test_764_reacts_to_attack_use_before_invalidation_and_never_lowers_cap(self):
        b, c = fixture(4947, 25783, foe_hp=1500)
        u, v = c.user, c.target
        self.assertTrue(clauses.hit(b, c, 764, (4, 3)))
        status = Cast(v, u, v.skills[23977], False)
        self.assertFalse(clauses.opponent_use(b, u, v, c.id, 764, (4, 3), status))
        v.give('封攻', 1)
        v.cover, v.resist['百分比'] = 20, 20
        self.assertTrue(b.execute(v, 12011, False).invalid)
        self.assertEqual((v.hp, v.maxhp, v.cover), (1120, 1500, 0))
        self.assertTrue(b.purge(u))
        b.execute(v, 12011, False)
        self.assertEqual(v.hp, 1120)
