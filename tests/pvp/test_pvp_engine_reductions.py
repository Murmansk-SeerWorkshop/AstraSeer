"""Damage categories, reduction layers and charge consumption under rules five."""
import unittest

from pvp import Battle
from pvp.catalog import DEFAULT
from pvp.state import Cast


def pair(target=3056, *, attacker=4422, version=5, trial=False, **options):
    b = Battle([dict(uid=attacker, panel={'hp': 12000})],
               [dict(uid=target, panel={'hp': 16000}, **options), 4946],
               rules_version=version, experimental=trial, seed=2, audit=True)
    return b, b.front(0), b.front(1)


class FlatReductions(unittest.TestCase):
    def test_unqualified_reductions_in_standard_skills_only_apply_to_attacks(self):
        # 408 and 463. 3586 also has 15% resistance to fixed/percentage damage.
        for uid, sid, reduction in ((3056, 23287, 120), (3524, 31568, 200),
                                    (3613, 25362, 200), (3586, 26027, 250)):
            with self.subTest(sid=sid):
                b, u, v = pair(uid, attacker=3056, moves=[sid, *DEFAULT[uid][1:]])
                v.give('必中', 1)
                b.execute(v, sid, True)
                self.assertEqual(v.value('抵减'), reduction)
                v.shield = v.cover = 0
                for kind in ('固定', '百分比'):
                    self.assertEqual(b.damage(u, v, 800, kind), 680 if uid == 3586 else 800)
                self.assertEqual(b.damage(u, v, 800, '真实'), 800)
                self.assertEqual(b.damage(u, v, 800, '攻击'), 800-reduction)

    def test_811_no_spend_on_other_kinds_or_invalid_actions(self):
        b, u, v = pair(attacker=2724, trial=True)
        v.charges['抵减'] = 175
        for kind in ('固定', '百分比', '真实'):
            self.assertEqual(b.damage(u, v, 100, kind), 100)
        self.assertGreater(b.element_damage(u, v, 100, '普通'), 0)
        move = next(m for m in u.skills.values() if m.attack)
        for flag in ('invalid', 'missed', 'bonus'):
            c = Cast(u, v, move, True, **{flag: True})
            self.assertEqual(b.damage(u, v, 300, '攻击', cast=c), 300)
        self.assertEqual(b.damage(u, v, 0, '攻击'), 0)
        self.assertEqual(v.charges['抵减'], 175)
        v.give('抵减', 1, 50)
        v.give('减伤', 1, .5)
        self.assertEqual(b.damage(u, v, 325, '攻击'), 50)
        self.assertEqual(b.damage(u, v, 325, '攻击'), 137)
        self.assertFalse(v.charges['抵减'])
        self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_811_one_fixed_amount_not_repeated_for_each_segment(self):
        b, u, v = pair()
        v.charges['抵减'] = 10
        u.give('必中', 1)
        c = b.execute(u, 36147, True)
        events = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual((c.hits, len(events)), (14, 14))
        self.assertEqual([e['raw']-e['adjusted'] for e in events], [10] + [0]*13)
        self.assertEqual((u.temp['造成攻击伤害'], v.temp['实受攻击伤害']), (c.damage, c.damage))

    def test_811_and_1522_count_only_attack_hp_lost_after_shield_and_before_revival(self):
        b, u, v = pair()
        v.shield = 200
        for kind in ('固定', '百分比', '真实'):
            b.damage(u, v, 100, kind)
        self.assertEqual(b.damage(u, v, 50, '攻击'), 0)
        self.assertEqual((u.temp['造成攻击伤害'], v.temp['实受攻击伤害']), (0, 0))
        self.assertEqual(b.damage(u, v, 199, '攻击'), 49)
        v.hp = 23
        self.assertEqual(b.damage(u, v, 61, '攻击'), 23)
        self.assertEqual((u.temp['造成攻击伤害'], v.temp['实受攻击伤害']), (72, 72))
        self.assertEqual((u.temp['造成伤害'], v.temp['受到伤害'], v.temp['技能承伤']), (372, 372, 110))
        u.reset_turn()
        v.reset_turn()
        self.assertEqual((u.temp['造成攻击伤害'], v.temp['实受攻击伤害']), (0, 0))

    def test_legacy_keeps_flat_reduction_and_spend_on_fixed_damage(self):
        for version in range(1, 5):
            b, u, v = pair(version=version)
            v.give('抵减', 1, 50)
            v.charges['抵减'] = 175
            self.assertEqual(b.damage(u, v, 325, '固定'), 100)
            self.assertEqual(b.damage(u, v, 325, '攻击'), 275)
            self.assertNotIn('造成攻击伤害', u.temp)
            self.assertNotIn('实受攻击伤害', v.temp)
