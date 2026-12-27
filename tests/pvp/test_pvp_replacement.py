"""Replacement is a decision between turns, never a free attack or an extra tick."""
import unittest
from pvp import Battle
from pvp.session import Match, outcome, describe
from pvp.advice import rank


def sacrifice():
    return Match([4950, 4766, 4422],
                 [dict(uid=4510, panel={'hp': 1600}), 3432, 3586], seed=42)


class Replacement(unittest.TestCase):
    def test_both_switches_install_new_targets_before_any_entry(self):
        for host in (0, 1):
            b = Battle([3586, 3432], [3432, 3586], host=host)
            first = 1-host
            b.party[first]['后继封属'] = 2
            b.step('switch:1', 'switch:1')
            self.assertEqual(b.index, [1, 1])
            self.assertIs(b.front(host).rival, b.front(first))
            self.assertTrue(b.front(host).value('封属'))
            self.assertFalse(b.teams[host][0].value('封属'))
            self.assertEqual([u.entries for u in b.teams[host]], [1, 1])

    def test_summoned_emperor_heals_but_never_occupies_a_slot_or_prevents_defeat(self):
        b = Battle([dict(uid=4950, panel={'hp': 1000}), 3432, 3586, 4766, 4946, 4422],
                   [dict(uid=3586, panel={'hp': 1}), 3432])
        b.step(38567, 26056)
        self.assertEqual(len(b.teams[0]), 6)
        self.assertEqual(b.choices(0), [1, 2, 3, 4, 5])
        self.assertNotIn('switch:6', b.actions(0))
        u = b.front(0)
        self.assertFalse(b.immune(u, '弱化'))
        u.effects.pop('固有免控', None)
        self.assertFalse(b.immune(u, '异常'))
        u.hp = 400
        b.action_end(u)
        self.assertEqual(u.hp, 650)
        for ally in b.teams[0]:
            ally.hp = 0
        u.reserve = None
        b.resolve_ko()
        self.assertTrue(b.done)
        self.assertEqual(b.winner, 1)

    def test_ordinary_star_still_switchable(self):
        b = Battle([4950, 3291], [dict(uid=3586, panel={'hp': 1}), 3432])
        b.step(38567, 26056)
        self.assertEqual(b.choices(0), [1])
        self.assertIn('switch:1', b.actions(0))
        self.assertEqual([p.uid for p in b.teams[0]], [4950, 3291])

    def test_replacement_entry_duration_survives_first_action_interruption(self):
        # Soul 1878 grants two turns on entry, even if the opponent never acted
        # before the previous turn ended (glossaries 317 and 330).
        for legacy, other, turns in [(False, 26056, 2), (False, 31894, 2), (True, 26056, 1)]:
            with self.subTest(legacy=legacy, other=other):
                b = Battle([4510, 4676], [dict(uid=3586, panel={'spe': 999})],
                           seed=42, legacy_replay=legacy)
                b.step(28318, other)
                self.assertEqual((b.turn, b.front(0).uid), (2, 4676))
                self.assertTrue(b.front(1).value('迷梦'))
                self.assertEqual(b.front(1).info()['effects']['迷梦']['left'], turns)

    def test_manual_replacement_keeps_all_three_turns_of_inherited_seal(self):
        # 19473 / 904 supplies the successor's shield and three turns of 封属.
        actor = dict(uid=4676, moves=[24834, 19473, 37509, 28809])
        b = Battle([actor, 3586, 4766], [3586], seed=42)
        b.step(19473, 26056)
        self.assertEqual(b.pending, (0,))
        b.step('switch:1', 'wait')
        self.assertEqual((b.turn, b.front(0).shield), (2, 500))
        self.assertTrue(b.front(1).value('封属'))
        self.assertEqual(b.front(1).info()['effects']['封属']['left'], 3)

    def test_double_replacement_and_start_replacement_do_not_delay_entry_again(self):
        for during_start in (False, True):
            with self.subTest(during_start=during_start):
                b = Battle([3586, 4676], [3586, 4676])
                for side in (0, 1):
                    b.front(side).hp = 0
                b.resolve_ko(during_start=during_start)
                if not during_start:
                    b._finish_turn()
                for side in (0, 1):
                    u = b.front(side)
                    self.assertTrue(u.value('迷梦'))
                    self.assertEqual(u.info()['effects']['迷梦']['left'], 2)

    def test_entry_cannot_purge_an_expired_effect(self):
        for turns in (1, 2):
            with self.subTest(turns=turns):
                b = Battle([4422], [3586, 4930], seed=42)
                u = b.front(0)
                u.give('增伤', turns, .5)
                b.front(1).hp = 0
                b.resolve_ko()
                self.assertEqual(bool(u.status), turns == 2)
                self.assertNotIn('增伤', u.effects)

    def test_selected_move_immunity_ends_before_replacement_entry(self):
        # Soul 1825 grants immunity on this turn only. The selection is not repeated.
        b = Battle([3613], [dict(uid=4422, panel={'hp': 1}), 4930], seed=42)
        b.step(26131, 28090)
        self.assertEqual((b.turn, b.front(1).uid), (2, 4930))
        self.assertTrue(any('免疫沉默' in s for s in b.log))
        self.assertIn('麻痹', b.front(0).status)

    def test_vacancy_only_exposes_legal_bench_and_does_not_consume_next_move(self):
        m = sacrifice()
        m.play(38567, 28318)
        b = m.battle
        self.assertEqual(b.actions(1), ['switch:1', 'switch:2'])
        self.assertEqual(b.actions(0), ['wait'])
        self.assertIn('补位', describe(b, 1, 'switch:2'))
        before = b.snapshot(), b.rng.getstate(), b.log[:]
        self.assertEqual({op.command for op in rank(b, 1)}, {'switch:1', 'switch:2'})
        for args in [(38567, 'switch:2'), ('wait', 'switch:0'), ('wait', 'wait')]:
            with self.assertRaises(ValueError):
                m.play(*args)
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log))
        self.assertEqual(len(m.steps), 1)
        m.play('wait', 'switch:2')
        self.assertEqual((b.turn, b.index, b.front(1).stay), (2, [0, 2], 1))
        self.assertIn(26056, b.actions(1))
        self.assertIn(38567, b.actions(0))
        self.assertEqual(b.front(0).pp[38567], 4)

    def test_simultaneous_ko_all_choices_validated_before_any_entry(self):
        b = Battle([3586, 3432, 4766], [3586, 4766, 3432])
        b.front(0).hp = b.front(1).hp = 0
        b.resolve_ko()
        self.assertEqual(b.actions(0), ['switch:1', 'switch:2'])
        with self.assertRaises(ValueError):
            b.step('switch:1', 'wait')
        self.assertEqual(b.index, [0, 0])
        b.step('switch:2', 'switch:2')
        self.assertEqual((b.turn, b.index), (2, [2, 2]))
        self.assertIs(b.front(0).rival, b.front(1))

    def test_death_on_entry_reopens_choice_without_starting_an_extra_turn(self):
        b = Battle([3524], [4510, dict(uid=3432, panel={'hp': 70}, soul=748), 4766, 3586])
        b.front(1).memory['荒古之慑'] = 1
        b.front(1).hp = 0
        b.resolve_ko()
        self.assertEqual(b.actions(0), ['wait'])
        b.step('wait', 'switch:1')
        self.assertTrue(b.teams[1][1].out)
        self.assertEqual(b.actions(1), ['switch:2', 'switch:3'])
        b.step('wait', 'switch:3')
        self.assertEqual((b.turn, b.front(0).stay, b.front(1).uid), (2, 2, 3586))

    def test_start_phase_does_not_start_twice(self):
        b = Battle([3673, 3432, 4766], [3613])
        b.front(0).hp = 10
        b.change(b.front(1), 1)
        b.front(1).give('失强吸取', 3)
        b.turn += 1
        b.start()
        self.assertEqual(b.actions(0), ['switch:1', 'switch:2'])
        b.step('switch:2', 'wait')
        self.assertEqual((b.turn, b.front(0).stay, b.front(1).stay), (2, 1, 2))
        self.assertIn(29046, b.actions(0))

    def test_turn_50_counts_party_slots_not_two_bodies_and_short_limit_is_not_a_draw(self):
        for left, right, limit, expected, label in [
            ([3586, 3432], [3586], 50, 0, '我方获胜'),
            ([3586], [3586, 4950], 50, 1, '对方获胜'),
            ([3586, 4950], [3586, 3432], 50, None, '平局'),
            ([3586, 3432], [3586], 2, None, '未决'),
        ]:
            with self.subTest(expected=label):
                b = Battle(left, right, limit=limit)
                b.turn = limit
                b.step(26056, 26056)
                self.assertTrue(b.done)
                self.assertEqual(b.winner, expected)
                self.assertIn(label, outcome(b))

    def test_last_turn_does_not_request_a_replacement(self):
        b = Battle([4950], [dict(uid=4510, panel={'hp': 1600}), 3432, 3586], seed=42)
        b.turn = 50
        b.step(38567, 28318)
        self.assertTrue(b.done)
        self.assertEqual(b.winner, 1)
        self.assertEqual(b.teams[1][1].entries, 0)

    def test_draw_has_neutral_value_despite_unequal_hp(self):
        from pvp.advice import evaluate
        b = Battle([3586, 4950], [3586, 3432])
        b.turn = 50
        b.step(26056, 26056)
        self.assertIsNone(b.winner)
        self.assertEqual([evaluate(b, s) for s in (0, 1)], [0, 0])

    def test_golden_mark_counts_only_one_fallen_poet_for_scoring(self):
        # Score an observed lineup, including a species outside the playable 24.
        from pvp.settlement import count_survivors
        rows = [dict(id=4000, hp=0, soul=2098), dict(id=4950, hp=5, reserve={'hp': 99}),
                dict(id=3586, hp=1), dict(id=3291, hp=600, extra=True)]
        self.assertEqual(count_survivors(rows), 2)
        rows[1]['marks'] = rows[2]['marks'] = {'黄金万象': 1}
        self.assertEqual(count_survivors(rows), 3)
        rows[0]['hp'] = 300
        self.assertEqual(count_survivors(rows), 3)
        rows[0]['counters'] = {'消逝': 1}
        self.assertEqual(count_survivors(rows), 2)
