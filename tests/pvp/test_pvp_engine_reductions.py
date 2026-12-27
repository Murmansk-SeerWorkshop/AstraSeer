"""Damage categories, reduction layers and charge consumption under rules five."""
import unittest

from pvp import Battle
from pvp.catalog import DEFAULT
from pvp.state import Cast


def pair(target=3056, *, attacker=4422, version=5, trial=False, seed=2, **options):
    b = Battle([dict(uid=attacker, panel={'hp': 12000})],
               [dict(uid=target, panel={'hp': 16000}, **options), 4946 if target != 4946 else 3056],
               rules_version=version, experimental=trial, seed=seed, audit=True)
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


class HitAndUseCounts(unittest.TestCase):
    def check_segments(self, b, user, expected):
        start = len(b.ledger.report(b)['events'])
        c = b.execute(user, 36147, True)
        events = [e for e in b.ledger.report(b)['events'][start:] if e['kind'] == '攻击']
        self.assertEqual((c.hits, len(events), c.invalid, c.missed), (14, 14, False, False))
        self.assertEqual([e['adjusted'] for e in events], [expected(e['raw']) for e in events])

    def test_1096_rage_extra_reduction_applies_to_two_whole_attacks(self):
        b, u, v = pair(3291, seed=1)
        b.execute(v, 25295, True)
        self.assertEqual(v.charges['减半'], 2)
        v.give('减伤', 1, .5)
        for remaining in (1, 0):
            self.check_segments(b, u, lambda n: n//4)
            self.assertEqual(v.charges['减半'], remaining)
        self.check_segments(b, u, lambda n: n//2)

    def test_1434_after_xin_falls_adds_to_ordinary_reduction_for_one_attack(self):
        b, u, v = pair(3788)
        v.memory['辛'] = 0
        b.execute(v, 26543, True)
        self.assertEqual(v.charges['减半'], 1)
        v.give('减伤', 1, .5)
        v.give('免攻', 1)
        self.assertTrue(b.execute(u, 36147, True).invalid)
        self.assertEqual(v.charges['减半'], 1)
        v.effects.pop('免攻')
        self.check_segments(b, u, lambda n: 0)
        self.assertFalse(v.charges['减半'])
        self.check_segments(b, u, lambda n: n//2)

    def test_832_on_attack_use_not_on_attribution_or_interruptions(self):
        b, u, v = pair(3524, soul=832)
        v.shield = 0
        self.assertEqual(v.charges['减半'], 2)
        b.execute(u, 28090, True)
        u.status['睡眠'] = b.turn+1
        self.assertIsNone(b.execute(u, 36147, True))
        u.status.clear()
        u.pp[36147] = 0
        self.assertIsNone(b.execute(u, 36147, True))
        self.assertEqual(v.charges['减半'], 2)
        u.pp[36147] = 3
        u.charges['技能无效'] = 1
        self.assertTrue(b.execute(u, 36147, True).invalid)
        self.assertEqual(v.charges['减半'], 1)
        self.assertEqual(b.damage(u, v, 200, '攻击'), 100)
        self.assertEqual(b.damage(u, v, 200, '固定'), 200)
        v.turn += 1
        self.assertEqual(b.damage(u, v, 200, '攻击'), 200)
        u.stages['atk'] = 1  # 1860 otherwise makes this attack sure.
        v.temp['闪避'] = 1
        self.assertTrue(b.execute(u, 36141, True).missed)
        self.assertFalse(v.charges['减半'])
        self.assertEqual(b.damage(u, v, 200, '攻击'), 100)

    def test_832_ordinary_reduction_is_turn_scoped_and_cannot_stack_with_itself(self):
        b, u, v = pair(3524, soul=832)
        v.shield = 0
        self.check_segments(b, u, lambda n: n//2)
        self.assertEqual(v.charges['减半'], 1)
        self.check_segments(b, u, lambda n: n//2)
        self.assertFalse(v.charges['减半'])
        v.give('减伤', 1, .5)
        self.assertEqual(b.damage(u, v, 200, '攻击'), 0)
        b.purge(v)
        self.assertEqual(b.damage(u, v, 200, '攻击'), 100)
        b.switch(1, 1)
        b.switch(1, 0)
        v.shield = 0
        self.assertEqual(b.damage(u, v, 200, '攻击'), 200)
        self.assertEqual(v.charges['减半'], 2)

    def test_2005_landed_hit_halves_all_non_true_damage_once_per_cast(self):
        b, u, v = pair(3524, soul=2005)
        v.charges['古龙减伤'] = 2
        v.give('免攻', 1)
        self.assertTrue(b.execute(u, 36147, True).invalid)
        self.assertEqual(v.charges['古龙减伤'], 2)
        v.effects.clear()
        v.give('减伤', 1, .5)
        self.check_segments(b, u, lambda n: n//4)
        self.assertEqual(v.charges['古龙减伤'], 1)
        for kind in ('固定', '百分比', '真实'):
            self.assertEqual(b.damage(u, v, 201, kind), 201 if kind == '真实' else 100)
        v.turn += 1
        self.assertEqual(b.damage(u, v, 200, '固定'), 200)
        self.check_segments(b, u, lambda n: n//2)
        self.assertFalse(v.charges['古龙减伤'])

    def test_2005_not_a_crit_veto_but_a_landed_attack_at_zero_damage(self):
        b, u, v = pair(3524, soul=2005, trial=True, attacker=2724)
        v.charges['古龙减伤'] = v.charges['抵暴'] = 1
        move = next(m for m in u.skills.values() if m.attack)
        before = b.element_damage(u, v, 200, '普通')
        c = Cast(u, v, move, True, crit=True, checked_crit=True, power=100)
        b.strike(c)
        self.assertTrue(c.invalid)
        self.assertEqual(v.charges['古龙减伤'], 1)
        v.give('免攻击', 1)
        c = Cast(u, v, move, True, checked_crit=True, power=100)
        b.strike(c)
        self.assertFalse(c.invalid or c.damage or v.charges['古龙减伤'])
        self.assertGreater(before, 0)
        self.assertEqual(b.element_damage(u, v, 200, '普通'), before//2)

    def test_1878_failed_stage_drop_grants_ordinary_reduction_only_to_three_kinds(self):
        b, u, v = pair(4676)
        u.give('免弱化', 1)
        v.give('减伤', 1, .5)
        v.give('减粉', 1, .25)
        self.check_segments(b, u, lambda n: 0)
        for kind in ('固定', '百分比'):
            self.assertEqual(b.damage(u, v, 201, kind), 50)
        self.assertEqual(b.damage(u, v, 201, '真实'), 201)

    def test_1121_and_1639_are_additive_ordinary_percentages(self):
        b, u, v = pair(4946, moves=[25581, *DEFAULT[4946][1:]])
        b.execute(v, 25581, True)
        self.assertEqual(v.charges['粉减半'], 1)
        v.give('减粉', 1, .25)
        self.assertEqual(b.damage(u, v, 400, '真实'), 400)
        self.assertEqual(b.damage(u, v, 400, '固定'), 100)
        self.assertEqual(b.damage(u, v, 400, '百分比'), 300)
        b, u, v = pair(4422, attacker=3056, trial=True)
        v.give('奔流减粉', 1, 40, removable=False)
        v.give('后继攻击固定减伤', 1, .5, removable=False)
        self.assertEqual(b.damage(u, v, 400, '固定'), 40)
        self.assertEqual(b.damage(u, v, 400, '百分比'), 240)

    def test_older_versions_keep_per_segment_consumption_and_multiplication(self):
        for version in range(1, 5):
            b, u, v = pair(3524, soul=832, version=version)
            c = b.execute(u, 36147, True)
            self.assertFalse(v.charges['减半'])
            hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
            self.assertEqual(len(hits), c.hits)
            self.assertEqual([e['adjusted'] for e in hits],
                             [e['raw']//(2 if i < 2 else 1) for i, e in enumerate(hits)])
            v.give('减粉', 1, .25)
            v.charges['粉减半'] = 1
            self.assertEqual(b.damage(u, v, 400, '固定'), 150)
