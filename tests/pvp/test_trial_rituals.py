"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from unittest.mock import patch
from pvp import trial_effects
from tests.pvp.test_trial_spans import advance
from tests.pvp.test_trial_classic import paired


class Rituals(unittest.TestCase):
    def test_only_the_locked_choice_rolls_priority(self):
        b, c = paired(4126, 34595)
        rng = b.rng.getstate()
        before = b.priority(0, c.id)
        self.assertEqual(b.priority(0, c.id), before)
        self.assertEqual(b.rng.getstate(), rng)
        with patch.object(b, 'chance', return_value=True) as rolled:
            b._lock_initiative([c.id, 'switch:1'])
            b._lock_initiative([c.id, 'switch:1'])
        self.assertEqual(rolled.call_count, 1)
        self.assertEqual(b.priority(0, c.id), before + 1)

    def test_hp_threshold_leaves_numerical_priority_intact(self):
        from pvp.trial_reactions import first_move

        for uid, mid, threshold in ((3741, 32672, 300), (4321, 35610, 250), (4496, 36544, 250)):
            b, c = paired(uid, mid)
            u = c.user
            u.hp = threshold
            self.assertFalse(first_move(b, u, mid))
            u.hp -= 1
            self.assertTrue(first_move(b, u, mid))

    def test_single_critical_roll_and_fallback(self):
        from pvp.attack_rules import crit_rate

        b, c = paired(4521, 36687)
        self.assertEqual(crit_rate(c), 0.5)
        trial_effects.prepare(b, c)
        self.assertFalse(c.crit)
        self.assertEqual(c.user.value('先制'), 0)
        advance(b)
        self.assertEqual(c.user.value('先制'), 3)
        b, c = paired(4344, 35741)
        c.crit = True
        with patch.object(b, 'inflict') as fx:
            trial_effects.prepare(b, c)
            fx.assert_not_called()

    def test_zero_attacks_is_timed_and_does_not_change_training_stats(self):
        b, c = paired(4599, 28582)
        v = c.target
        prior = v.stat('atk'), v.stat('spa')
        trial_effects.hit(b, c)
        for _ in range(3):
            self.assertEqual((v.stat('atk'), v.stat('spa')), (0, 0))
            advance(b)
        self.assertEqual((v.stat('atk'), v.stat('spa')), prior)

    def test_skill_power_and_both_segment_bounds(self):
        b, c = paired(4554, 36855)
        c.user.hp = c.user.maxhp // 2
        trial_effects.prepare(b, c)
        self.assertEqual(c.power, 210)
        b, c = paired(4002, 33982)
        c.user.memory['蓄力层'] = 3
        with patch.object(b.rng, 'randint', return_value=59) as roll:
            trial_effects.prepare(b, c)
        roll.assert_called_once_with(1, 60)
        self.assertEqual(c.hits, 59)
        for pp, limit in ((10, 20), (9, 30)):
            b, c = paired(4525, 36709)
            c.user.pp[c.id] = pp
            with patch.object(b.rng, 'randint', return_value=19) as roll:
                trial_effects.prepare(b, c)
            roll.assert_called_once_with(10, limit)
            self.assertEqual(c.hits, 19)

    def test_ritual_cost_receiver_and_one_time_grant(self):
        from pvp import trial_rituals as spells

        for uid, mid, label, turns in ((4932, 38490, '闪避攻击', 2), (3932, 33652, '免异常', 3)):
            b, c = paired(uid, mid)
            u, v = c.user, c.target
            h = v.hp
            trial_effects.hit(b, c)
            self.assertEqual((u.hp, u.temp['主动退场']), (0, 1))
            if mid == 38490:
                self.assertEqual(h - v.hp, u.maxhp // 2)
            p = b.teams[0][1]
            spells.receive(b, p)
            self.assertEqual(p.value(label), 1)
            p.turn += turns
            spells.receive(b, p)
            self.assertFalse(p.value(label))
        b, c = paired(3964, 26976)
        cap = c.target.maxhp
        trial_effects.hit(b, c)
        self.assertEqual(c.target.maxhp, cap - 80)
        self.assertEqual(c.user.hp, 0)

    def test_dark_seed_five_debits_maturity_and_removal(self):
        from pvp import trial_rituals as spells

        b, c = paired(3941, 33695)
        v = c.target
        trial_effects.hit(b, c)
        before = sum(v.pp.values())
        for i in range(5):
            spells.grow(b, v)
            self.assertEqual(sum(v.pp.values()), before - i - 1)
        trial_effects.hit(b, c)
        last = v.pp.copy()
        spells.grow(b, v)
        self.assertEqual(v.pp, {k: max(0, n - 1) for k, n in last.items()})
        spells.hit(b, c, 1503, ())
        self.assertNotIn('黑暗之种', v.memory)
        last = dict(v.pp)
        spells.grow(b, v)
        self.assertEqual(v.pp, last)

    def test_hit_invalid_and_miss_are_not_the_same(self):
        for blocked, miss in ((0, 0), (1, 0), (0, 1)):
            b, c = paired(4635, 37345)
            c.invalid, c.missed = blocked, miss
            u, v = c.user, c.target
            trial_effects.hit(b, c)
            trial_effects.used(b, c)
            self.assertEqual(not u.hp, bool(blocked))
            self.assertEqual(v.charges['三倍耗气'], 3 * blocked)
            self.assertEqual(sum(not n for n in v.pp.values()), int(not blocked and not miss))

    def test_temporary_eight_wastes_does_not_grant_permanent_version(self):
        b, c = paired(3964, 33806)
        u = c.user
        trial_effects.hit(b, c)
        self.assertNotIn('无尽八荒', u.charges)
        for expected in (0, 1, 1, 1, 0):
            self.assertEqual(u.value('八荒之力'), expected)
            advance(b)

    def test_analysis_prevents_release_and_repeated_use_clears_pp(self):
        b, c = paired(4450, 36302)
        v = c.target
        mid = next(iter(v.skills))
        v.temp['选择编号'] = mid
        trial_effects.hit(b, c)
        self.assertEqual(v.memory['解析技能'], mid)
        self.assertNotIn(mid, b.actions(1))
        self.assertIsNone(b.execute(v, mid, False))
        self.assertGreater(v.pp[mid], 0)
        trial_effects.hit(b, c)
        self.assertEqual(v.pp[mid], 0)

    def test_seerapi_pinned_new_clause_signatures(self):
        from tests.pvp.test_december_effects import supported
        from pvp import trial_rituals

        for e, (_, seq, rows) in trial_rituals.RULES.items():
            for mid, ar in rows.items():
                with self.subTest(mid=mid, e=e):
                    self.assertTrue(supported(mid, e))
                    self.assertFalse(supported(mid, e, 10))
                    self.assertIsNone(trial_rituals.compile_clause(mid, e, ar + (1,)))
