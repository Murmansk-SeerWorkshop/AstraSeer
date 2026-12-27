"""Scope and callback contract for the optional rule-5 A group."""
import unittest

from pvp import Battle, soul_group_a as group
from pvp.catalog import DEFAULT, profile
from pvp.soul_terms import _verified
from pvp.state import Cast


def fixture(mark=968):
    b = Battle([dict(uid=group.MARKS[mark][0], soul=mark), 3389], [3389, 3532],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


class SoulGroupA(unittest.TestCase):
    def test_exact_reviewed_bindings_only(self):
        # 707 and 841 have no usable trigger on a living trial front.
        self.assertEqual(set(group.MARKS), {
            128, 372, 574, 395, 396, 560, 694, 718, 722, 2093, 752, 1209, 782,
            804, 1736, 817, 1718, 828, 1985, 847, 849, 928, 1474, 968, 999, 1756,
        })
        for sid, (uid, eid, args, active, missing) in group.MARKS.items():
            with self.subTest(soul=sid):
                self.assertNotIn(uid, DEFAULT)
                valid = profile(uid, experimental=True)['souls']
                self.assertIn((sid, eid), [(s['id'], s['effect_id']) for s in valid])
                self.assertEqual(_verified(sid, eid, args), args)
                self.assertTrue(active.strip() and missing.strip())

    def test_old_rules_wrong_identity_and_bench_are_inert(self):
        for field, value in (('soul', 707), ('uid', 3389), ('soul_eid', 989),
                             ('trial_only', False), ('hp', 0), ('bench', 1),
                             *(('rules_version', n) for n in range(1, 5))):
            with self.subTest(field=field, value=value):
                b, u, v = fixture()
                if field == 'rules_version':
                    b.rules_version = value
                elif field == 'bench':
                    b.index[0] = value
                else:
                    setattr(u, field, value)
                u.give('魔尊强攻', 1)
                c = Cast(u, v, u.skills[32393], True, damage=281)
                before = b.snapshot(), b.rng.getstate()
                group.enter(b, u, v)
                group.prepare(b, c)
                group.after_attack(b, c)
                self.assertEqual(group.priority_bonus(b, u, c.id), 0)
                self.assertFalse(c.crit)
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
                self.assertFalse(b.ledger.report(b)['rules'])

    def test_only_current_pair_including_entry_number_can_receive_a_cast(self):
        b, u, v = fixture()
        c = Cast(u, v, u.skills[32393], True, damage=281)
        rng = b.rng.getstate()
        v.entries += 1
        group.after_attack(b, c)
        v.entries -= 1
        u.entries += 1
        group.after_attack(b, c)
        self.assertEqual(b.rng.getstate(), rng)
        self.assertEqual(group.priority_bonus(b, u, -1), 0)
        group.after_attack(b, Cast(u, v, c.move, True, damage=281))
        self.assertNotEqual(b.rng.getstate(), rng)
        b, u, v = fixture(560)
        attack = next(move for move in v.skills.values() if move.attack)
        group.opponent_used(b, u, Cast(v, b.teams[0][1], attack, True, damage=301))
        self.assertFalse(u.effects)
        group.opponent_used(b, u, Cast(v, u, attack, True, damage=301))
        self.assertIn('减伤', u.effects)

    def test_priority_queries_are_pure_for_every_form(self):
        for sid in group.MARKS:
            with self.subTest(soul=sid):
                b, u, v = fixture(sid)
                group.enter(b, u, v)
                group.start(b, u, v)
                before = b.snapshot(), b.rng.getstate(), b.log[:], b.ledger.report(b)
                for mid in u.skills:
                    self.assertIs(type(group.priority_bonus(b, u, mid)), int)
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.log, b.ledger.report(b)), before)

    def test_bonus_strikes_are_not_new_uses(self):
        b, u, v = fixture()
        u.give('魔尊强攻', 1)
        c = Cast(u, v, u.skills[32393], True, damage=281, bonus=True)
        before = b.snapshot(), b.rng.getstate()
        group.prepare(b, c)
        group.after_attack(b, c)
        group.used(b, c)
        self.assertFalse(c.crit)
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)
