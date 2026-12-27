"""Rule 5 trial group L. Isolate the original slot of each tested move."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from pvp.terms import skill_args
from pvp import trial_extra_l as extra
from tests.pvp.test_trial_extra_l import isolated


class TrialUpperClausesL(unittest.TestCase):
    def test_2143_only_offsets_negative_net_priority_and_never_spends_charges(self):
        b, c = isolated(3886, 37810)
        u = c.user
        args = skill_args(c.id, 2143, 0)
        u.give('降先制', 1, 6)
        u.give('攻击先制', 1, 1)
        u.give('登场先制', 1, 1)
        u.charges['攻击先制'] = 1
        u.status['超频'] = 2
        for temp, delta in ((-1, 2), (0, 1), (1, 0), (2, 0)):
            u.temp['先制'] = temp
            before = b.snapshot(), dict(u.temp), b.rng.getstate()
            # Suppress the registry contribution even when this module is installed.
            with patch('pvp.registry.priority_bonus', return_value=0):
                raw = b.priority(0, c.id)
            for _ in range(2):
                change = extra.priority(b, u, c.id, 2143, args)
                self.assertEqual(change, delta)
                self.assertEqual(raw+change, max(0, raw))
            self.assertEqual((b.snapshot(), dict(u.temp), b.rng.getstate()), before)
        u.temp['先制'] = -4
        u.charges['后继技能强化'] = 1
        u.marks['后继技能先制'] = 3
        self.assertEqual(extra.priority(b, u, c.id, 2143, args), 2)
        self.assertEqual(u.charges['后继技能强化'], 1)
        u.status['束缚'] = 2
        self.assertEqual(extra.priority(b, u, c.id, 2143, args), 0)
        del u.status['束缚']
        u.give('失先', 1)
        self.assertEqual(extra.priority(b, u, c.id, 2143, args), 0)

    def test_2149_first_hit_purges_removable_effects_and_preserves_locks(self):
        for first, locked in ((True, False), (True, True), (False, False)):
            b, c = isolated(4644, 37354)
            c.first = first
            v = c.target
            v.give('先制', 1, later=True)
            v.give('停动', 1, removable=False)
            if locked:
                v.give('锁回合', 1)
            extra.hit(b, c, 2149, skill_args(c.id, 2149, 0))
            self.assertEqual('先制' in v.effects, locked or not first)
            self.assertEqual(v.value('停动'), 1)

    def test_2152_only_the_prepared_first_attack_can_receive_the_additive_bonus(self):
        b, c = isolated(4644, 37357, multiplier=2)
        u, v = c.user, c.target
        args = skill_args(c.id, 2152, 0)
        u.charges['构造IV'] = 1
        u.temp['增伤'] = .3

        def bonus(attack):
            return extra.damage_bonus(b, u, v, c.id, 2152, args, attack)

        self.assertEqual(bonus(c), 0)
        for stale in (replace(c, first=False), replace(c, hit_muted=True), replace(c, invalid=True),
                      replace(c, missed=True), replace(c, bonus=True)):
            self.assertIs(extra.prepare(b, stale, 2152, args), False)
            self.assertEqual(bonus(stale), 0)
        self.assertIs(extra.prepare(b, c, 2152, args), True)
        state = b.snapshot(), dict(u.temp), vars(c).copy()
        self.assertEqual([bonus(c), bonus(c), bonus(replace(c))], [.5, .5, 0])
        self.assertEqual((b.snapshot(), dict(u.temp), vars(c)), state)
        self.assertEqual((u.temp['增伤'], c.multiplier), (.3, 2))
        c.invalid = True
        self.assertEqual(bonus(c), 0)

    def test_2227_clear_success_locks_voluntary_switching_only_next_turn(self):
        for stage, locked in ((1, False), (1, True), (-1, False), (0, False)):
            b, c = isolated(4872, 38273)
            v = c.target
            v.stages['acc'] = stage
            if locked:
                v.give('锁强化', 1)
            success = stage > 0 and not locked
            self.assertIs(extra.hit(b, c, 2227, skill_args(c.id, 2227, 1)), success)
            self.assertEqual(v.stages['acc'], 0 if success else stage)
            self.assertFalse(v.value('禁换'))
            v.turn += 1
            self.assertEqual(bool(v.value('禁换')), success)
            v.turn += 1
            self.assertFalse(v.value('禁换'))

    def test_2406_fallback_includes_fifth_only_when_no_stage_falls(self):
        for speed, immune, paid in ((0, True, 3), (-6, False, 3), (-5, False, 0)):
            b, c = isolated(4866, 29255)
            v = c.target
            v.stages.update(dict.fromkeys(v.stages, -6), spe=speed)
            if immune:
                v.give('免弱化', 1)
            v.pp[36141] = 1
            before = v.pp.copy()
            self.assertIs(extra.hit(b, c, 2406, skill_args(c.id, 2406, 2)), True)
            self.assertEqual(v.stages['spe'], speed if immune else -6)
            self.assertEqual(v.pp, {sid: max(0, pp-paid) for sid, pp in before.items()})

    def test_2407_counts_current_pp_of_all_slots_after_use_and_only_a_deficit(self):
        for deficit, immune in ((-1, False), (0, False), (1, False), (4, False), (4, True)):
            b, c = isolated(4866, 38251)
            u, v = c.user, c.target
            u.pp.update(dict.fromkeys(u.pp, 4))
            v.pp.update(dict.fromkeys(v.pp, 4))
            u.spend_pp(c.id)
            v.pp[36147] = 3+min(deficit, 1)
            v.pp[36141] += max(0, deficit-1)
            if immune:
                v.give('免固定', 1)
            loss = 0 if immune else max(0, deficit)*20
            self.assertIs(extra.hit(b, c, 2407, skill_args(c.id, 2407, 2)), bool(loss))
            self.assertEqual(v.hp, v.maxhp-loss)
