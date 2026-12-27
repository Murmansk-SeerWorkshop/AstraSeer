"""Rule 5 trial callbacks with the state shared by soulmarks 1678 and 1805."""
from functools import partial
import unittest

from pvp import attack_rules
from pvp.state import Cast
from pvp.terms import skill_args
from pvp.trial_extra_l import hit, prepare, priority
from tests.pvp.test_trial_extra_l import isolated


cast = partial(isolated, hp=1200, enemy_panel={'hp': 3000, 'spd': 400})


class TrialSealClauses(unittest.TestCase):
    def test_1899_and_1904_are_pure_and_do_not_use_the_opening_count(self):
        b, c = cast(4468, 36386)
        u, v = c.user, c.target
        u.give('回合初永昌玺', 1, 4, removable=False)
        for count in (0, 1, 6):
            u.charges['永昌玺'] = count
            for stage in (-3, 0, 2):
                v.stages['acc'] = stage
                before = u.info(), v.info(), b.rng.getstate()
                for _ in range(2):
                    self.assertEqual(priority(b, u, 36386, 1899, ()), count)
                    self.assertEqual(priority(b, u, 36391, 1904, ()), 3 if stage > 0 else 0)
                self.assertEqual((u.info(), v.info(), b.rng.getstate()), before)

    def test_1900_distinguishes_absence_from_failed_purge_or_failed_control(self):
        for case in ('empty', 'locked', 'immune', 'purged'):
            with self.subTest(case=case):
                b, c = cast(4468, 36386)
                u, v = c.user, c.target
                u.charges['永昌玺'] = 5
                v.give('留存', 1, removable=False)
                if case != 'empty':
                    v.give('增伤', 2, later=True)
                if case == 'locked':
                    v.give('锁回合', 1)
                if case == 'immune':
                    v.give('免异常', 1, removable=False)
                v.acted = True
                self.assertIs(hit(b, c, 1900, skill_args(c.id, 1900, 2)), case != 'locked')
                self.assertEqual('增伤' in v.effects, case == 'locked')
                self.assertEqual(v.value('留存'), 1)
                self.assertEqual(v.status.get('疲惫'), 3 if case == 'purged' else None)
                self.assertEqual(u.charges['永昌玺'], 6 if case == 'empty' else 5)

    def test_28212_strengthens_before_grant_then_drains_per_pair_of_seals(self):
        for before, after, step, loss in ((0, 2, 1, 221), (2, 4, 1, 442), (3, 5, 2, 442),
                                          (5, 6, 2, 663), (6, 6, 2, 663)):
            with self.subTest(before=before):
                b, c = cast(4468, 28212)
                u, v = c.user, c.target
                u.hp, u.charges['永昌玺'] = 300, before
                self.assertIs(hit(b, c, 1901, skill_args(c.id, 1901, 2)), True)
                self.assertIs(hit(b, c, 1902, skill_args(c.id, 1902, 1)), before != after)
                self.assertIs(hit(b, c, 1903, skill_args(c.id, 1903, 2)), True)
                self.assertEqual((set(u.stages.values()), u.charges['永昌玺']), ({step}, after))
                self.assertEqual((u.hp, v.hp), (300+loss, 3000-loss))

    def test_1903_respects_fixed_resistance_and_does_not_spend_seals(self):
        b, c = cast(4468, 28212)
        u, v = c.user, c.target
        args = skill_args(c.id, 1903, 2)
        u.hp, u.charges['永昌玺'] = 100, 1
        self.assertIs(hit(b, c, 1903, args), False)
        v.resist['固定'] = 50
        u.charges['永昌玺'] = 4
        self.assertIs(hit(b, c, 1903, args), True)
        self.assertEqual((u.hp, v.hp, u.charges['永昌玺']), (321, 2779, 4))
        v.give('免固定', 1)
        self.assertIs(hit(b, c, 1903, args), False)

    def test_1905_applies_only_to_this_cast_and_uses_the_stronger_existing_rate(self):
        for seals, charged, timed, defense in ((2, 0, 0, 400), (3, 0, 0, 252),
                                               (4, 25, 0, 252), (5, 50, 0, 200), (6, 0, 40, 240)):
            with self.subTest(seals=seals):
                b, c = cast(4468, 36391)
                u, v = c.user, c.target
                u.charges['永昌玺'] = seals
                c.hit_muted = True  # 1905 is inherent and still applies.
                if charged:
                    b.grant_next_ignore_defense(u, charged)
                if timed:
                    u.give('忽略双防', 1, timed)
                self.assertIs(prepare(b, c, 1905, ()), seals >= 3)
                self.assertEqual(attack_rules.stats(c, 'spa', 'spd', rules_version=5)[1], defense)
                self.assertEqual(u.charges['下次忽略双防'], 0)
                self.assertEqual((u.charges['永昌玺'], v.base['spd']), (seals, 400))
                self.assertIsNone(Cast(u, v, c.move, True).ignore_defense)

    def test_2106_transfers_before_comparison_and_checks_even_at_cap(self):
        for up in range(5):
            with self.subTest(up=up):
                b, c = cast(4599, 28583)
                u, v = c.user, c.target
                u.memory['命起'], u.memory['魂落'] = up, 4-up
                u.hp = 1100
                v.resist['百分比'] = 25
                self.assertIs(hit(b, c, 2106, skill_args(c.id, 2106, 1)), True)
                after = min(4, up+1)
                self.assertEqual((u.memory['命起'], u.memory['魂落']), (after, 4-after))
                self.assertEqual((u.hp, v.hp), (1200, 2100) if after > 2 else (1100, 3000))

    def test_2106_never_creates_soul_state_or_converts_blocked_healing_to_zero_damage(self):
        b, c = cast(4599, 28583)
        u, v = c.user, c.target
        u.memory.clear()
        args = skill_args(c.id, 2106, 1)
        self.assertIs(hit(b, c, 2106, args), False)
        self.assertFalse(u.memory)
        u.memory['命起'], u.memory['魂落'] = 2, 2
        u.hp = 500
        u.give('禁疗', 1)
        self.assertIs(hit(b, c, 2106, args), True)
        self.assertEqual((u.hp, v.hp), (500, 1800))
