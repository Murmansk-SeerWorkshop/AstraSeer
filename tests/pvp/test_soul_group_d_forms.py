"""Direct checks for the D group callbacks, independent of central registration."""
import random
import unittest

from pvp import Battle
from pvp import soul_group_d_forms as souls
from pvp.state import Cast, WEAK


def battle(soul=2059, *, hp=1000, seed=7, moves=None, audit=True):
    uid = souls.MARKS[soul][0]
    b = Battle([dict(uid=uid, soul=soul, moves=moves, panel={'hp': hp}), 2724],
               [dict(uid=4866, panel={'hp': 2000})], seed=seed, audit=audit,
               experimental=True, rules_version=4)
    b.rules_version = 5  # Open without central entry hooks, then test the callbacks directly.
    return b, b.front(0), b.front(1)


def cast(u, v, mid=None, **flags):
    move = u.skills[mid or next(iter(u.pp))]
    return Cast(u, v, move, True, power=move.power, **flags)


def next_turn(b):
    b.turn += 1
    for side in (0, 1):
        u = b.front(side)
        u.turn = b.turn
        u.reset_turn()


class ThreeTurns(unittest.TestCase):
    def test_entry_protection_expires_and_cannot_be_purged(self):
        b, u, v = battle()
        souls.enter(b, u, v)
        self.assertFalse(b.purge(u))
        self.assertFalse(b.inflict(v, u, '失明'))
        self.assertIn('失明', v.status)
        self.assertFalse(b.change(u, -1))
        for _ in range(3):
            self.assertTrue(u.value('弹控'))
            self.assertTrue(b.immune(u, '弱化'))
            souls.after_turn(b, u, v)
            next_turn(b)
        self.assertTrue(b.inflict(v, u, '失明'))
        self.assertTrue(b.change(u, -1))

    def transformed(self, last):
        b, u, v = battle()
        souls.enter(b, u, v)
        u.shield = 100
        for kind, amount in [('攻击', 300), ('百分比', 200), ('真实', last)]:
            self.assertEqual(souls.priority_bonus(b, u, 38273), 0)
            b.damage(v, u, amount, kind)
            b.heal(u, 100, skill=False)
            souls.after_turn(b, u, v)
            next_turn(b)
            souls.start(b, u, v)
        return b, u, v

    def test_539_real_loss_ignores_shield_and_healing(self):
        b, u, v = self.transformed(139)
        c = cast(u, v)
        souls.prepare(b, c)
        self.assertEqual(c.move.element, '光')
        self.assertFalse(c.crit)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
        souls.used(b, c)
        self.assertTrue(WEAK.intersection(v.status))
        self.assertEqual(u.hp, 761)

    def test_failed_affliction_heals_only_living_reserves(self):
        b, u, v = self.transformed(0)
        ally = b.teams[0][1]
        ally.hp -= 120
        v.give('免异常', 1)
        before = u.hp
        souls.used(b, cast(u, v, 29269))
        self.assertEqual((ally.hp, u.hp), (ally.maxhp - 21, before))
        ally.hp = 0
        souls.used(b, cast(u, v))
        self.assertEqual(ally.hp, 0)

    def test_exactly_54_percent_anger_applies_to_cast_only(self):
        b, u, v = self.transformed(140)
        self.assertEqual([souls.priority_bonus(b, u, mid) for mid in u.pp], [1]*5)
        c = cast(u, v)
        original = c.move
        souls.prepare(b, c)
        self.assertEqual(c.move.element, '混沌')
        self.assertTrue(c.crit)
        self.assertIs(original, u.skills[c.id])
        self.assertEqual(u.value('增伤'), 1)
        souls.used(b, c)
        self.assertFalse(v.status)
        self.assertEqual(u.hp, 760)

    def test_exit_clears_form_and_same_turn_old_damage_is_excluded(self):
        b, u, v = self.transformed(140)
        b.damage(v, u, 550, '固定')
        b.switch(0, 1)
        b.switch(0, 0)
        souls.enter(b, u, v)
        self.assertEqual(souls.priority_bonus(b, u, 38273), 0)
        for _ in range(3):
            souls.after_turn(b, u, v)
            next_turn(b)
        c = cast(u, v)
        souls.prepare(b, c)
        self.assertEqual(c.move.element, '光')


class RerolledPP(unittest.TestCase):
    def test_both_thresholds_are_inclusive_and_independent(self):
        for soul, value, shield, cover in (
                (2089, 4, 300, 0), (2089, 5, 250, 250), (2089, 6, 0, 300),
                (2105, 3, 350, 0), (2105, 4, 300, 200),
                (2105, 6, 200, 300), (2105, 7, 0, 350)):
            with self.subTest(soul=soul, value=value):
                b, u, v = battle(soul, hp=200*value)
                u.hp //= 2
                u.shield, u.cover = 10, 30
                souls.after_turn(b, u, v)
                self.assertEqual(list(u.pp.values()), [value]*5)
                self.assertEqual((u.shield, u.cover), (10+shield, 30+cover))
                self.assertFalse(b.immune(u, '异常'))
                self.assertEqual(len(b.ledger.report(b)['pp']), 5)
                next_turn(b)
                self.assertEqual(b.immune(u, '异常'), bool(shield))
                next_turn(b)
                self.assertFalse(b.immune(u, '异常'))

    def test_five_independent_draws_ordinary_slot_caps_and_audit_parity(self):
        rng = random.Random(7)
        for audit in (True, False):
            b, u, v = battle(2105, hp=1600, moves=[10771, 10006, 29349, 29350], audit=audit)
            u.hp = 1199
            rng.seed(7)
            expected = [min(m.pp, rng.randint(4, 10)) for m in u.skills.values()]
            souls.after_turn(b, u, v)
            self.assertEqual(list(u.pp.values()), expected)
            self.assertEqual(b.rng.getstate(), rng.getstate())

    def test_empty_range_on_artificial_panel_does_not_draw(self):
        b, u, v = battle(2089, hp=3000)
        u.hp = 1500
        before = (dict(u.pp), b.rng.getstate())
        souls.after_turn(b, u, v)
        self.assertEqual((u.pp, b.rng.getstate()), before)
        self.assertEqual(u.shield + u.cover, 0)

    def test_lost_pp_4_or_5_and_no_selection(self):
        for soul in (2089, 2105):
            b, u, v = battle(soul)
            mid = next(iter(v.pp))
            c = cast(u, v, 29350)
            u.pp[c.id] -= 4
            before = dict(v.pp)
            souls.used(b, c)
            self.assertEqual(before, v.pp)
            v.temp.update({'选择技能': True, '选择编号': mid})
            souls.used(b, c)
            self.assertEqual(v.pp, {**before, mid: before[mid]-4})
            u.pp[c.id] -= 1
            souls.used(b, c)
            self.assertIn('神游', v.status)
            self.assertEqual(v.pp[mid], before[mid]-4)
            b.finish_conditions()
            self.assertIn('失神', v.status)

    def test_no_hit_or_no_current_target(self):
        for soul in (2089, 2105):
            b, u, v = battle(soul)
            for flag in ('invalid', 'missed', 'bonus'):
                c = cast(u, v, **{flag: True})
                u.pp[c.id] = 0
                souls.used(b, c)
                self.assertFalse(v.status)
            c = cast(u, v)
            v.entries += 1
            souls.used(b, c)
            self.assertFalse(v.status)

    def test_muted_skill_effects_still_count_as_a_real_hit_for_the_soul(self):
        for soul in (2089, 2105):
            b, u, v = battle(soul)
            u.charges['命中失效'] = 1
            u.pp[38389] = 6
            c = b.execute(u, 38389, True)
            self.assertTrue(c.hit_muted)
            self.assertFalse(c.invalid or c.missed)
            self.assertGreater(c.damage, 0)
            self.assertEqual(u.pp[38389], 5)
            self.assertIn('神游', v.status)


class LethalAttack(unittest.TestCase):
    def test_actual_attack_loss_is_checked_against_prestrike_hp(self):
        b, u, v = battle(2162)
        v.hp = 90
        c = cast(u, v)
        souls.prepare(b, c)
        c.damage = b.damage(u, v, 100, '攻击', cast=c)
        self.assertEqual(v.hp, 0)
        souls.after_attack(b, c)
        self.assertTrue(u.spend('免攻'))
        self.assertFalse(u.spend('免攻'))

    def test_later_damage_or_a_shield_is_not_a_lethal_attack(self):
        b, u, v = battle(2162)
        v.hp, v.shield = 90, 20
        c = cast(u, v)
        souls.prepare(b, c)
        c.damage = b.damage(u, v, 100, '攻击', cast=c)
        # A separate self-hit cannot grant the attacker an immunity. A lethal
        # follow-up from u itself is eligible via the per-packet dealt_damage.
        self.assertEqual(c.damage, 80)
        self.assertEqual(b.damage(v, v, 20, '固定'), 10)
        self.assertEqual(v.hp, 0)
        souls.after_attack(b, c)
        self.assertFalse(u.charges['免攻'])

    def test_no_snapshot_or_multiple_hits_do_not_guess(self):
        b, u, v = battle(2162)
        c = cast(u, v, damage=v.hp)
        souls.after_attack(b, c)
        souls.prepare(b, c)
        c.hits = 2
        souls.after_attack(b, c)
        self.assertFalse(u.charges['免攻'])
