"""Rule 11. Timed clauses need arming, and recipient effects cover ordinary members."""

import unittest
from pvp import trial_effects as effects
from pvp.state import Cast
from tests.pvp.test_trial_locks import duel


class TimedClauses(unittest.TestCase):
    def test_next_turn_allows_zero_without_free_positive_costs(self):
        b = duel(3964)
        u, v = b.front(0), b.front(1)
        mid, mid2 = next(i for i in u.pp if u.skills[i].attack and u.pp[i] > 0), 29017
        u.pp[mid] = 0
        effects.hit(b, Cast(u, v, u.skills[mid2], True))
        self.assertNotIn(mid, b.actions(0))
        for turn in range(2, 6):
            b.turn = u.turn = v.turn = turn
            self.assertEqual(mid in b.actions(0), turn <= 4)
        b = duel(3964)
        u, v = b.front(0), b.front(1)
        effects.hit(b, Cast(u, v, u.skills[mid2], True))
        u.turn = v.turn = b.turn = 2
        before = u.pp[mid2]
        b.execute(u, mid2, True)
        self.assertEqual(u.pp[mid2], before - 1)

    def test_purge_counts_only_actual_removed_origin(self):
        b = duel(4521)
        u, v = b.front(0), b.front(1)
        effects.hit(b, Cast(u, v, u.skills[28350], True))
        u.give('锁回合', 1)
        self.assertFalse(b.purge(u))
        self.assertEqual(v.charges['命中失效'], 0)
        u.effects.pop('锁回合')
        self.assertTrue(b.purge(u))
        self.assertEqual(v.charges['命中失效'], 1)

    def test_lowering_pp_fallback_picks_the_correct_side(self):
        b = duel(4517)
        u, v = b.front(0), b.front(1)
        v.give('免异常', 2)
        before, theirs = dict(u.pp), dict(v.pp)
        effects.hit(b, Cast(u, v, u.skills[28340], True))
        self.assertEqual(u.pp, {k: max(0, n - 2) for k, n in before.items()})
        self.assertEqual(v.pp, {k: max(0, n - 2) for k, n in theirs.items()})

    def test_drains_first_at_next_use_and_stops_on_purge(self):
        b = duel(4507)
        u, v = b.front(0), b.front(1)
        effects.hit(b, Cast(u, v, u.skills[28310], True))
        self.assertEqual(v.hp, v.maxhp)
        u.hp = 1
        b.execute(u, 28310, True)
        self.assertEqual(v.maxhp - v.hp, 500)
        b.purge(u)
        b.execute(u, 28310, True)
        self.assertEqual(v.maxhp - v.hp, 500)

    def test_two_switches_even_if_attacker_leaves(self):
        b = duel(4599)
        u, v = b.front(0), b.front(1)
        effects.hit(b, Cast(u, v, u.skills[28583], True))
        b.switch(0, 1)
        b.switch(1, 1)
        entrant = b.front(1)
        self.assertEqual(entrant.maxhp - entrant.hp, entrant.maxhp // 3)
        hp = v.hp
        b.switch(1, 0)
        self.assertEqual(hp - v.hp, v.maxhp // 3)
        hp = entrant.hp
        b.switch(1, 1)
        self.assertEqual(hp, entrant.hp)

    def test_heal_inversion_preserves_passive_heal_and_only_original_amount(self):
        b = duel(4163)
        u, v = b.front(0), b.front(1)
        effects.hit(b, Cast(u, v, u.skills[27437], True))
        v.hp = 1000
        self.assertEqual(b.heal(v, 50, skill=False), 50)
        self.assertFalse(b.heal(v, 90))
        self.assertEqual(v.hp, 1020)

    def test_next_pp_clear_consumed_even_if_slot_already_depleted(self):
        b = duel(4503)
        u, v = b.front(0), b.front(1)
        effects.hit(b, Cast(u, v, u.skills[36578], True))
        v.pp[10008] = 1
        b.execute(v, 10008, True)
        b.execute(v, 20017, True)
        self.assertEqual(v.pp[20017], 19)
