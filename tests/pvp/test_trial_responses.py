"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from pvp import registry, trial_effects
from tests.pvp.test_trial_watchers import cast
from tests.pvp.test_trial_spans import advance
from tests.pvp.test_trial_classic import paired


class Windows(unittest.TestCase):
    def test_one_lethal_only_when_first(self):
        b, c = paired(4450, 36296)
        u, v = c.user, c.target
        u.status['烧伤'] = 8
        b.change(u, -1)
        trial_effects.hit(b, c)
        b.damage(v, u, 5000, '真实')
        self.assertEqual(u.hp, u.maxhp)
        self.assertFalse(u.down or u.status)
        b.damage(v, u, 5000, '真实')
        self.assertEqual(u.hp, 0)

    def test_immune_and_guard_when_broken(self):
        b, c = paired(4716, 28957)
        u = c.user
        trial_effects.hit(b, c)
        self.assertEqual(u.shield, 350)
        u.hp -= 200
        b.clear_shield(u)
        self.assertEqual(u.hp, u.maxhp - 200 + min(200, u.maxhp // 3))
        u.hp -= 100
        before = u.hp
        u.shield = 10
        b.clear_shield(u)
        self.assertEqual(u.hp, before)

    def test_convert_only_first_packet(self):
        for owner, mid, kind, bar in ((4345, 27903, '攻击', 'shield'), (4496, 36546, '固定', 'cover')):
            b, c = paired(owner, mid)
            u, v = c.user, c.target
            trial_effects.hit(b, c)
            self.assertEqual(b.damage(v, u, 350, kind, cast=cast(v, u)), 0)
            self.assertEqual(getattr(u, bar), 300)
            setattr(u, bar, 0)
            self.assertEqual(b.damage(v, u, 120, kind, cast=cast(v, u)), 120)

    def test_lamp_burn_or_restore(self):
        b, c = paired(4620, 37211)
        u = c.user
        trial_effects.hit(b, c)
        self.assertIn('烧伤', u.status)
        u.hp = 30
        b.cleanse(u)
        self.assertEqual(u.hp, u.maxhp)
        u.hp = 30
        b.inflict(u, u, '烧伤')
        b.cleanse(u)
        self.assertEqual(u.hp, 30)

    def test_counter_after_opponent_use(self):
        b, c = paired(4509, 28314)
        trial_effects.hit(b, c)
        u, v = c.user, c.target
        a = cast(v, u)
        b.after_use(a)
        self.assertFalse(v.value('攻击失效'))
        advance(b)
        self.assertEqual(v.value('攻击失效'), 1)

    def test_activates_attack_type_only(self):
        b, c = paired(4496, 28282)
        trial_effects.hit(b, c)
        u, v = c.user, c.target
        registry.opponent_use(b, cast(v, u))
        advance(b)
        self.assertEqual(u.value('必暴'), 1)

    def test_free_pp_and_positive_cost(self):
        b, c = paired(4620, 37210)
        u = c.user
        trial_effects.hit(b, c)
        advance(b)
        old = u.pp[c.id]
        b.execute(u, c.id, True)
        self.assertEqual(u.pp[c.id], old)
        u.pp[c.id] = 0
        self.assertNotIn(c.id, b.actions(0))

    def test_window_ends_after_third_reversal(self):
        b, c = paired(4505, 28303)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        for i in range(4):
            v.stages['spe'] = 1
            u.close_turn()
            registry.after_turn(b, u)
            self.assertEqual(v.stage('spe'), -1 if i < 3 else 1)
            advance(b)

    def test_immediate_status_reflection_consumed_once(self):
        b, c = paired(4496, 36545)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        self.assertFalse(b.inflict(v, u, '中毒'))
        self.assertIn('中毒', v.status)
        self.assertTrue(b.inflict(v, u, '烧伤'))

    def test_delayed_attribute_priority(self):
        b, c = paired(4887, 29302, foe=3567)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        registry.after_turn(b, u)
        mid = cast(v, u, False).id
        p = b.priority(1, mid)
        advance(b)
        self.assertEqual(b.priority(1, mid), p - 2)

    def test_stacks_of_anti_heal_expire(self):
        b, c = paired(4671, 36820)
        u, v = c.user, c.target
        trial_effects.hit(b, c)
        u.hp = 0
        registry.trial_event(b, u, 'defeated')
        v.hp = 1
        for _ in range(3):
            self.assertEqual(b.heal(v, 500), 0)
        self.assertEqual(b.heal(v, 500), 500)

    def test_seerapi_pinned_new_clause_signatures(self):
        from tests.pvp.test_december_effects import supported
        from pvp import trial_responses

        for e, (_, seq, rows) in trial_responses.RULES.items():
            for mid, ar in rows.items():
                with self.subTest(mid=mid, e=e):
                    self.assertTrue(supported(mid, e))
                    self.assertFalse(supported(mid, e, 10))
                    self.assertIsNone(trial_responses.compile_clause(mid, e, ar + (1,)))
