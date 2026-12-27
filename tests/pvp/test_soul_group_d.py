"""D-group entry contract and negative cases independent of central registration."""
import unittest

from pvp import Battle, soul_group_d as group
from pvp.catalog import DEFAULT
from pvp.soul_terms import _verified
from pvp.state import Cast
from pvp.trial import roster


class SoulGroupD(unittest.TestCase):
    def test_exact_scope_and_pinned_eids(self):
        expected = {1914, 1919, 1953, 1972, 1973, 1966, 2009, 2033, 2038, 2046,
                    2059, 2089, 2105, 2097, 2117, 2128, 2141, 2147, 2172, 2144, 753, 2162}
        self.assertEqual(set(group.MARKS), expected)
        self.assertEqual(sum(len(module.MARKS) for module in group._GROUPS), len(expected))
        for soul, (uid, eid, args, active, missing) in group.MARKS.items():
            with self.subTest(soul=soul):
                self.assertNotIn(uid, DEFAULT)
                self.assertIn(soul, {s['id'] for s in roster()[uid]['souls']})
                self.assertEqual(_verified(soul, eid, args), args)
                self.assertTrue(active.strip() and missing.strip())

    def test_priority_is_a_pure_integer_for_all_slots(self):
        for soul, (uid, *_) in group.MARKS.items():
            with self.subTest(soul=soul):
                b = Battle([dict(uid=uid, soul=soul)], [4866], experimental=True,
                           rules_version=4, audit=True)
                b.rules_version = 5
                u, v = b.front(0), b.front(1)
                group.enter(b, u, v)
                group.start(b, u, v)
                before = b.snapshot(), dict(u.temp), b.rng.getstate(), list(b.log)
                for mid in u.skills:
                    bonus = group.priority_bonus(b, u, mid)
                    self.assertIs(type(bonus), int)
                    self.assertEqual(group.priority_bonus(b, u, mid), bonus)
                self.assertEqual(group.priority_bonus(b, u, -1), 0)
                self.assertEqual(before, (b.snapshot(), dict(u.temp), b.rng.getstate(), b.log))

    def test_old_versions_other_mark_bench_dead_or_wrong_owner_do_not_dispatch(self):
        for version in range(1, 5):
            b = Battle([4902, 4872], [4866], experimental=True, rules_version=version)
            before = b.snapshot(), b.rng.getstate()
            group.after_turn(b, b.front(0), b.front(1))
            self.assertEqual(before, (b.snapshot(), b.rng.getstate()))
        b.rules_version = 5
        group.enter(b, b.teams[0][1], b.front(1))
        self.assertEqual(before, (b.snapshot(), b.rng.getstate()))
        u, v = b.front(0), b.front(1)
        for attr, wrong in [('soul', 1999), ('soul_eid', 123), ('uid', 4872), ('hp', 0)]:
            saved = getattr(u, attr)
            setattr(u, attr, wrong)
            group.after_turn(b, u, v)
            setattr(u, attr, saved)
            self.assertEqual(before, (b.snapshot(), b.rng.getstate()))
        standard = Battle([4950], [3311], rules_version=5)
        before = standard.snapshot(), standard.rng.getstate()
        group.enter(standard, standard.front(0), standard.front(1))
        self.assertEqual(before, (standard.snapshot(), standard.rng.getstate()))

    def test_stale_cast_cannot_grant_attack_immunity_on_a_new_entry(self):
        b = Battle([13311, 4872], [4866], experimental=True, rules_version=4)
        b.rules_version = 5
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[38624], True)
        group.prepare(b, c)
        c.damage = v.hp
        b.switch(0, 1)
        b.switch(0, 0)
        group.after_attack(b, c)
        self.assertFalse(u.charges['免攻'])
        c = Cast(u, v, u.skills[38624], True)
        group.prepare(b, c)
        c.damage = b.damage(u, v, v.hp, '攻击', cast=c)
        group.after_attack(b, c)
        self.assertEqual(u.charges['免攻'], 1)

    def test_2475_needs_per_damage_inputs_not_turn_or_cast_totals(self):
        # Same loss and same last hit. The two new handlers receive an event
        # for every positive packet, including the second copy of the same hit.
        for soul, args in ((2052, (0, 1, 1)), (2101, (1, 1, 1))):
            self.assertNotIn(soul, group.MARKS)
            self.assertEqual(_verified(soul, 2475, args), args)
            results = []
            for hits in ((120, 60), (60, 60, 60)):
                b = Battle([dict(uid=4866, soul=soul)], [2724], experimental=True,
                           rules_version=4, audit=False)
                b.rules_version = 5
                u, v = b.front(0), b.front(1)
                self.assertEqual(u.soul_eid, 2475)
                for amount in hits:
                    b.damage(v, u, amount, '固定')
                self.assertEqual(u.temp['埃斯宾诺受伤次数'], len(hits))
                self.assertEqual(u.temp['受到伤害'], 90)
                results.append((b.snapshot(), dict(v.temp)))
            self.assertEqual(*results)
