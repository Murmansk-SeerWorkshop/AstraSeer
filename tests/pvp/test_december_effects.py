"""Rule 11. Exercise actual learnsets and the recorded, ordered SeerAPI rows."""

import unittest

from pvp import Battle, trial_effects as effects
from pvp.state import Cast
from pvp.terms import references


def fixture(uid, sid, *, version=11, target=12, first=True, **spec):
    b = Battle([dict(uid=uid, **spec)], [target], seed=33, experimental=True, audit=True, rules_version=version)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], first)


def supported(sid, eid, version=11):
    rows = references()['skills'][str(sid)]
    flags = effects.covered(sid, rules_version=version)
    return flags[next(i for i, row in enumerate(rows) if row[0] == eid)]


class ReviewedBindings(unittest.TestCase):
    def test_alternate_1397_strict_threshold_and_no_retroactive_change(self):
        for version, below, step in ((11, False, 1), (11, True, 2), (10, True, 0)):
            b, c = fixture(4147, 27396, version=version)
            u = c.user
            u.hp = (u.maxhp + 1) // 2 - below
            effects.hit(b, c)
            self.assertEqual(set(u.stages.values()), {step}, (version, below))

    def test_1159_only_grants_a_guard_on_successful_steal(self):
        for raised in (0, 2):
            b, c = fixture(3506, 37278)
            c.target.stages['spd'] = raised
            effects.hit(b, c)
            self.assertEqual(c.user.charges['免异常'], int(bool(raised)))
            self.assertEqual(c.target.stages['spd'], 0)

    def test_cover_uses_the_live_parameter(self):
        b, c = fixture(4338, 35713)
        initial = c.user.cover
        effects.hit(b, c)
        self.assertEqual(c.user.cover, initial + 250)

    def test_2000_queries_priority_and_accuracy_separately(self):
        b, c = fixture(4511, 37339)
        u, v = c.user, c.target
        # 1725 grants both fronts +1 on entry. Exercise 2000 against an unboosted target first.
        self.assertTrue(v.up)
        b.clear_stages(v)
        self.assertEqual(effects.priority_bonus(b, u, c.id), 0)
        v.stages['spe'] = 1
        self.assertEqual(effects.priority_bonus(b, u, c.id), 1)
        self.assertTrue(effects.sure_hit(b, u, c.id))
        v.stages['spe'] = 0
        self.assertFalse(effects.sure_hit(b, u, c.id))

    def test_738_new_source_uses_its_own_timer(self):
        b, c = fixture(3430, 29448)
        effects.hit(b, c)
        self.assertEqual(c.user.value('属性技反制'), 29448)
        self.assertIn((29448, 738), [(mid, h.eid) for mid, h in effects.listeners(c.user, 'opponent_used', 11)])
        self.assertFalse(supported(29448, 738, 10))

    def test_897_only_grants_when_foe_survives(self):
        for ko in (False, True):
            b, c = fixture(3488, 38463)
            if ko:
                c.target.hp = 0
            effects.verdict(b, c, ko)
            self.assertEqual(c.user.charges['减半'], int(not ko))


class NativeParameters(unittest.TestCase):
    def test_multilevel_recurring_boost(self):
        b, c = fixture(4750, 29014)
        u = c.user
        effects.hit(b, c)
        before = u.stages.copy()
        effects.turn_end(b, u, c.target)
        self.assertEqual([u.stages[k] - before[k] for k in u.stages], [0, 2, 2, 2, 1, 1])

    def test_new_attacks_use_own_armor_tags(self):
        from pvp import registry

        for uid, sid, eid in ((4657, 38296, 697), (4865, 38244, 2327), (4511, 37339, 494)):
            b, c = fixture(uid, sid)
            self.assertTrue(registry.trial_attack_has(c, eid, rules_version=11))
            self.assertFalse(registry.trial_attack_has(c, eid, rules_version=10))
        for sid, eid in (
            (29371, 697),
            (36391, 1767),
            (38625, 1962),
            (37742, 883),
            (38275, 1963),
            (37124, 1767),
        ):
            self.assertFalse(supported(sid, eid))

    def test_only_dynamic_attack_reaches_the_alive_gap_bonus(self):
        for sid in (28886, 37763):
            self.assertTrue(supported(sid, 2237))
            self.assertFalse(supported(sid, 2237, 10))

    def test_purge_marks_actual_source_and_only_triggers_once(self):
        b, c = fixture(3763, 29020)
        u, v = c.user, c.target
        effects.hit(b, c)
        self.assertEqual(u.value('消回合反制'), c.id)
        u.attempts.clear()
        b.purge(u)
        b.purge(u)
        self.assertEqual(u.attempts.count(('束缚', 1)), 1)
        self.assertIn('束缚', v.status)

    def test_1959_burn_and_multiplier_are_exclusive(self):
        from pvp import registry

        for removed in (False, True):
            b, c = fixture(4671, 37528)
            if removed:
                c.target.give('必暴', 2)
            self.assertEqual(registry.before_damage(b, c), 1 if removed else 2)
            self.assertEqual('烧伤' in c.target.status, removed)

    def test_2105_removes_only_the_first_eligible_reserve(self):
        b = Battle([3516], [12, 2724, 2987], experimental=True, seed=33)
        u, v = b.front(0), b.front(1)
        x, y = b.teams[1][1:]
        x.hp = y.hp = 0
        x.out = y.out = True
        effects.verdict(b, Cast(u, v, u.skills[38009], True), False)
        self.assertEqual((x.maxhp, x.memory['消逝'], y.memory['消逝']), (0, 1, 0))

    def test_rolled_power_uses_5_percent_and_factor_5(self):
        from unittest.mock import patch

        for roll, expected in ((0.049, 5), (0.05, 1)):
            b, c = fixture(3665, 32297)
            with patch.object(b.rng, 'random', return_value=roll):
                effects.prepare(b, c)
            self.assertEqual(c.multiplier, expected)
            effects.hit(b, c)
            self.assertEqual(bool(c.target.value('封属')), expected == 1)


class ParameterCoverage(unittest.TestCase):
    def test_exact_signatures_have_their_own_dispatch_and_old_replay_fence(self):
        from pvp.trial_bindings import _EXTENSIONS
        from pvp.trial_signatures import SIGNATURES
        from pvp.terms import trigger_tag

        table = references()['skills']
        for eid, sources in [*SIGNATURES.items(), *((k, row[1]) for k, row in _EXTENSIONS.items())]:
            for sid, args in sources.items():
                self.assertIn([eid, list(args)], table[str(sid)])
                self.assertTrue(supported(sid, eid), (sid, eid))
                self.assertFalse(supported(sid, eid, 10), (sid, eid))
                if eid in _EXTENSIONS:
                    i = table[str(sid)].index([eid, list(args)])
                    self.assertIsNone(effects._extra(sid, i, eid, args + (0,), trigger_tag(eid), 11))
                    if args:
                        self.assertIsNone(
                            effects._extra(sid, i, eid, tuple(map(float, args)), trigger_tag(eid), 11)
                        )


if __name__ == '__main__':
    unittest.main()
