"""Glossary 455 through 458 and replacements for 2403/2405."""

import unittest

from pvp import trial_effects as effects
from pvp.state import Cast
from tests.pvp.test_trial_locks import duel


class TimeFlow(unittest.TestCase):
    def test_use_even_if_invalid_two_distinct_round_windows(self):
        b = duel(4865)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[38245], True, invalid=True)
        base = b.priority(0, c.id)
        b.trigger('use', u, c)
        self.assertEqual((v.maxhp - v.hp, b.priority(0, c.id)), (u.base['spe'] * 3 // 5, base))
        b.trigger('end', u)
        self.assertEqual(v.maxhp - v.hp, u.base['spe'] * 3 // 5)
        for turn, n in ((2, 1), (3, 2), (4, 1), (5, 0)):
            u.turn = v.turn = b.turn = turn
            self.assertEqual(b.priority(0, c.id), base + n)
            if turn == 2:
                b.trigger('use', u, c)

    def test_each_damage_packet_compares_against_fallen_not_full_party(self):
        b = duel(4865)
        u, v = b.front(0), b.front(1)
        bench = b.teams[1][1]
        bench.limit_hp(100)
        bench.hp = 0
        b.damage(v, u, 60, '攻击')
        self.assertFalse(bench.memory['消逝'])
        b.damage(v, u, 61, '攻击')
        self.assertTrue(bench.memory['消逝'])

    def test_heal_actual_amount_and_small_heal_cleanses(self):
        b = duel(4865)
        u, v = b.front(0), b.front(1)
        u.hp -= 300
        u.status['中毒'] = 4
        b.trigger('battle_end', u)
        self.assertEqual((u.maxhp - u.hp, v.maxhp - v.hp), (120, 180))
        self.assertIn('神游', v.status)
        self.assertFalse(u.status)

    def test_crossover_all_three_boundaries(self):
        for n in (0, 199, 200, 400, 401):
            b = duel(4865)
            u, v = b.front(0), b.front(1)
            v.cover = 1000 - n
            u.hp = 200
            b.trigger('end', u)
            self.assertEqual(u.hp, 0 if n > 400 else min(u.maxhp, 200 + n))
            self.assertEqual(v.maxhp - v.hp, 0 if n > 400 else n)
            u.turn = v.turn = b.turn = 2
            self.assertEqual(bool(v.value('禁换')), n < 200)
            if 200 <= n <= 400:
                b.switch(0, 1)
                self.assertEqual(b.damage(v, b.front(0), 100, '攻击'), 40)

    def test_bind_and_on_failed_downgrade_pass_only_to_next_entry(self):
        b = duel(4865)
        u, v = b.front(0), b.front(1)
        effects.hit(b, Cast(u, v, u.skills[29252], True))
        self.assertIn('束缚', v.status)
        b.switch(1, 1)
        self.assertIn('束缚', b.front(1).status)
        b = duel(4865)
        u, v = b.front(0), b.front(1)
        v.give('免弱化', 1)
        effects.hit(b, Cast(u, v, u.skills[38246], True))
        b.switch(1, 1)
        self.assertEqual(set(b.front(1).status), {'束缚', '混乱'})
