"""Exercise the early B clauses with the actual move, owner and pinned arguments."""
import unittest
from unittest.mock import patch

from tests.pvp.clause_fixture import clause_battle
from pvp import trial_extra_b_early as extra
from pvp.catalog import loadout
from pvp.state import Cast
from pvp.terms import references


def fixture(uid, sid, foe=2724):
    moves = [sid, *(m.id for m in loadout(uid, experimental=True) if m.id != sid)][:4]
    b = clause_battle([dict(uid=uid, moves=moves, panel={'hp': 1200})],
               [dict(uid=foe, panel={'hp': 900})], audit=True, experimental=True, rules_version=5)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], True)


def apply_hit(b, c, eid):
    args = tuple(dict(references()['skills'][str(c.id)])[eid])
    return extra.hit(b, c, eid, args)


class EarlyClauses(unittest.TestCase):
    def test_20_own_fatigue_rolls_once_and_covers_the_next_action(self):
        for roll, expected in ((.149, True), (.15, False)):
            b, c = fixture(3389, 13604)
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertIs(apply_hit(b, c, 20), expected)
                draw.assert_called_once_with()
            self.assertEqual(c.user.status, {'疲惫': c.user.turn+2} if expected else {})
            self.assertEqual((c.target.status, c.user.attempts), ({}, []))

    def test_155_all_three_operations_even_at_full_hp_or_when_locked(self):
        for uid, sid in ((3954, 26948), (4761, 28641), (4861, 28641)):
            b, c = fixture(uid, sid)
            u = c.user
            u.hp = 100
            u.stages.update(atk=-2, spe=1, acc=-1)
            self.assertTrue(apply_hit(b, c, 155))
            self.assertEqual((u.hp, u.down, u.stages['spe']), (1200, 0, 1))
            self.assertEqual(u.status, {'睡眠': u.turn+3})
            self.assertFalse(apply_hit(b, c, 155))
            b.cleanse(u)
            u.give('锁弱化', 1)
            u.give('禁疗', 1)
            u.stages['def'], u.hp = -1, 400
            self.assertTrue(apply_hit(b, c, 155))
            self.assertEqual((u.hp, u.stages['def'], u.status), (400, -1, {'睡眠': u.turn+3}))

    def test_181_current_streak_includes_this_use_and_caps_without_extra_draws(self):
        for streak, threshold in ((1, .4), (2, .6), (3, .8)):
            for roll in (threshold-.001, threshold):
                b, c = fixture(3237, 16963)
                c.user.streak, c.user.uses[c.id] = streak, 5
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    self.assertIs(apply_hit(b, c, 181), roll < threshold)
                    draw.assert_called_once_with()
                self.assertEqual('烧伤' in c.target.status, roll < threshold)
        b, c = fixture(3237, 16963)
        c.user.streak = 4
        before = b.rng.getstate()
        self.assertTrue(apply_hit(b, c, 181))
        b.cleanse(c.target)
        c.user.streak = 5
        c.target.give('免异常', 1)
        self.assertFalse(apply_hit(b, c, 181))
        self.assertEqual(b.rng.getstate(), before)

    def test_403_whole_element_match_and_stage_cap(self):
        # 自然超能 versus 自然超能, 神秘超能 or a different type.
        for foe, step in ((4600, 4), (4329, 2), (2724, 2)):
            b, c = fixture(4600, 28585, foe)
            u = c.user
            before = b.rng.getstate()
            self.assertTrue(apply_hit(b, c, 403))
            self.assertEqual((u.stages['spa'], u.stages['spe'], u.up), (step, step, 2))
            u.stages.update(spa=6, spe=6)
            self.assertFalse(apply_hit(b, c, 403))
            self.assertEqual(b.rng.getstate(), before)

    def test_452_attack_includes_current_hit_but_status_starts_next_turn(self):
        for uid, sid, delay in ((4599, 37085, 0), (3741, 22194, 1), (3237, 22194, 1)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            u.hp, c.damage = 100, 150 if c.move.attack else 0
            self.assertTrue(apply_hit(b, c, 452))
            b.after_use(c)
            self.assertEqual(u.hp, 100 if delay else 250)
            u.turn += delay + 2
            attack = next(m for m in u.skills.values() if m.attack)
            b.after_use(Cast(u, v, attack, True, damage=80))
            self.assertEqual(u.hp, 180 if delay else 330)
            u.turn += 1
            self.assertFalse(u.value('吸血'))
            self.assertTrue(apply_hit(b, c, 452))
            self.assertTrue(b.purge(u))
            self.assertNotIn('吸血', u.effects)

    def test_463_and_508_reduction_amount_order_and_expiry(self):
        for uid, sid, eid, amount, turns in ((4444, 24702, 463, 200, 3), (3577, 26027, 463, 250, 3),
                                            (4163, 34775, 508, 100, 1)):
            for acted in (False, True):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                v.acted, c.first = acted, not acted
                self.assertTrue(apply_hit(b, c, eid))
                delay = int(acted or eid == 508)
                self.assertEqual(u.value('抵减'), 0 if delay else amount)
                u.turn += delay
                self.assertEqual(b.damage(v, u, 300, '攻击'), 300-amount)
                self.assertEqual(b.damage(v, u, 50, '固定'), 50)
                self.assertEqual(b.damage(v, u, 50, '百分比'), 50)
                self.assertEqual(b.damage(v, u, 50, '真实'), 50)
                u.turn += turns-1
                self.assertEqual(u.value('抵减'), amount)
                u.turn += 1
                self.assertEqual(u.value('抵减'), 0)

    def test_529_simultaneous_percentage_assignment_uses_both_original_values(self):
        b, c = fixture(4421, 28087)
        u, v = c.user, c.target
        self.assertFalse(apply_hit(b, c, 529))  # Equal fractions, unequal HP.
        b.set_hp(u, 1, '测试')
        b.set_hp(v, 602, '测试')
        u.give('禁疗', 1)
        v.shield = 700
        self.assertTrue(apply_hit(b, c, 529))
        self.assertEqual((u.hp, v.hp, v.shield), (802, 1, 700))
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))
        v.hp = 0
        self.assertFalse(apply_hit(b, c, 529))
        self.assertEqual((u.hp, v.hp), (802, 0))
