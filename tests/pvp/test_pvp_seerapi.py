"""Checks that mechanics actually consume the pinned SeerAPI numbers."""
import unittest
from copy import deepcopy
from unittest.mock import patch

from pvp import Battle
from pvp.catalog import DEFAULT, effectiveness, profile, skill
from pvp.terms import combat, explain, references, skill_args, soul_args


class CombatTables(unittest.TestCase):
    def test_entire_roster_is_covered_and_uses_the_skill_snapshot(self):
        table = combat()
        self.assertEqual(table['resource_hash']['skill'], references()['resource_hash']['skill'])
        known = set()
        for uid in DEFAULT:
            for row in profile(uid)['skills']:
                s = skill(uid, row['id'])
                known.add(str(s.id))
                category, tid, power, pp, accuracy, priority, sure, crit = table['skills'][str(s.id)]
                self.assertEqual((s.attack, s.special), (category != 4, category == 2))
                self.assertEqual((s.power, s.pp, s.accuracy, s.priority, s.sure, s.crit),
                                 (power, pp, accuracy / 100, priority, sure, (crit or 0) / 100))
                self.assertEqual(s.element, ''.join(table['elements'][str(i)] for i in table['combinations'][str(tid)]))
        self.assertEqual(set(table['skills']), known)
        self.assertEqual(len(known), 463)

    def test_relations_are_directed_and_include_zero(self):
        table = combat()
        keys = sorted(table['elements'], key=int)
        self.assertEqual(len(keys), 26)
        for key in keys:
            self.assertEqual([effectiveness(table['elements'][key], table['elements'][k]) for k in keys],
                             table['relations'][key])
        self.assertEqual((effectiveness('电', '地面'), effectiveness('地面', '电')), (0, 2))


class TermSourceTests(unittest.TestCase):
    def test_hit_suppression_respects_separate_skill_tags(self):
        b = Battle([4950], [dict(uid=4422, panel={'hp': 1400})], seed=5)
        u = b.front(0)
        u.charges['命中失效'] = 1
        u.hp = 100
        c = b.execute(u, 38567, True)
        self.assertGreater(c.damage, 0)
        self.assertEqual(c.multiplier, 1.5)  # 2588 iconHit excluded, soul bonus remains
        self.assertEqual(u.hp, min(u.maxhp, 100+c.damage))  # 2589 iconInherent
        b.front(1).hp = 0
        b.verdict(c)
        self.assertFalse(b.party[0].get('额外星皇'))  # 2584 iconHit

    def test_donghui_hit_suppression_removes_combo_and_ko_reward(self):
        b = Battle([4422], [4422])
        u = b.front(0)
        u.charges['命中失效'] = 1
        c = b.execute(u, 36147, True)
        self.assertEqual(c.hits, 1)
        self.assertFalse(u.up)
        b.front(1).hp = 0
        b.verdict(c)
        self.assertEqual(u.pp[36147], u.skills[36147].pp-1)

    def test_reentry_is_not_another_lead_trigger(self):
        b = Battle([3788, 4510], [4422], seed=1)
        self.assertEqual(b.front(1).value('禁换'), 1)
        b.step('switch:1', 28091)
        b.step(28318, 28091)
        self.assertEqual((b.front(0).uid, b.front(0).entries), (3788, 2))
        self.assertFalse(b.front(1).value('禁换'))

    def test_provisional_starfire_branch_is_identified_in_audit(self):
        # Client 738 and 1861 use different terms. A real match is still needed.
        b = Battle([4950], [4422], audit=True)
        owner, foe = b.front(0), b.front(1)
        owner.give('星火', 4)
        b.execute(foe, 28091, True)
        b.turn += 1
        b.start()
        c = b.execute(foe, 36141, True)
        self.assertEqual(c.damage, 0)
        self.assertFalse(c.invalid)
        self.assertTrue(owner.value('星火'))
        self.assertTrue(any('待实战核对' in r['name'] for r in b.ledger.report(b)['rules']))
        self.assertIn('待实战核对', explain('skill', 36141))

    def test_bound_parameter_ranges(self):
        from pvp.skill_terms import special_args
        for sid, eid, bad in [(28091, 1419, [1, 6]), (29467, 2586, [2, 150]), (36139, 36, [106]),
                              (29467, 993, [1, 999]), (36146, 1206, [40, 10, 20])]:
            with self.subTest(sid=sid), patch.dict(references()['skills'], {str(sid): [[eid, bad]]}):
                with self.assertRaises(ValueError):
                    special_args(sid, eid)

    def test_query_distinguishes_metadata_binding_and_local_logic(self):
        self.assertIn('词条参数', explain('skill', 38567))
        self.assertIn('面板', explain('skill', 38567))
        self.assertIn('共享效果', explain('skill', 10713))
        self.assertIn('本地脚本', explain('skill', 37909))
        self.assertIn('护盾', explain('soul', 1639))
        self.assertIn('本地脚本', explain('soul', 2149))
        self.assertIn('抵挡', explain('soul', 728))

    def test_exact_effect_in_correct_namespace(self):
        self.assertEqual(skill_args(36147, 1737, 1), (40,))
        self.assertEqual(skill_args(36147, 1156, 0), ())
        self.assertEqual(soul_args(728, 1011, 6), (2, 1, 3, 50, 50, 1))
        for call, args in ((skill_args, (38236, 450, 0)), (skill_args, (36147, 1737, 2)),
                           (soul_args, (728, 1012, 6)), (soul_args, (36147, 1737, 1))):
            with self.subTest(args=args), self.assertRaises(ValueError):
                call(*args)

    def test_ambiguous_missing_or_bad_parameter_is_not_usable(self):
        for rows in ([], [[1737, [40]], [1737, [41]]], [[1737, [True]]], [[1737, ['40']]]):
            with self.subTest(rows=rows), patch.dict(references()['skills'], {'36147': rows}):
                with self.assertRaisesRegex(ValueError, '36147'):
                    skill_args(36147, 1737, 1)

    def test_changed_args_reach_combo_fixed_and_true_damage(self):
        rows = deepcopy(references()['skills']['36147'])
        dict(rows)[1737][0] = 41
        dict(rows)[1863][:] = [2, 3]
        with patch.dict(references()['skills'], {'36147': rows}):
            b = Battle([4422], [dict(uid=3586, panel={'hp': 2200})], audit=True)
            b.front(1).give('免固定', 1)
            c = b.execute(b.front(0), 36147, True)
            self.assertEqual(c.hits, 5)
            events = b.ledger.report(b)['events']
            self.assertEqual([(e['kind'], e['raw']) for e in events if e['kind'] in ('固定', '真实')],
                             [('固定', 41), ('真实', 41)])

    def test_rong_follows_effect_1549_for_next_attack(self):
        rows = deepcopy(references()['skills']['38567'])
        dict(rows)[1549][0] = 4
        with patch.dict(references()['skills'], {'38567': rows}):
            b = Battle([4950], [dict(uid=3586, panel={'hp': 1600})])
            u = b.front(0)
            b.execute(u, 38567, False)
            self.assertEqual(u.effects['攻击先制'].value, 4)


class HelperSequenceTests(unittest.TestCase):
    def setUp(self):
        self.b = Battle([4422], [4422], audit=True)
        self.u, self.v = self.b.front(0), self.b.front(1)

    def test_176_177_178_flat_then_percentage_then_cap(self):
        self.v.give('抵减', 1, 40)
        self.v.give('减伤', 1, .5)
        self.v.give('承伤上限', 1, 200)
        self.assertEqual(self.b.damage(self.u, self.v, 480, '攻击'), 200)
        self.assertEqual(self.b.damage(self.u, self.v, 240, '攻击'), 100)

    def test_output_cap_is_also_after_percentage_reduction(self):
        self.v.give('减伤', 1, .5)
        self.u.give('输出上限', 1, 150)
        self.assertEqual(self.b.damage(self.u, self.v, 400, '攻击'), 150)

    def test_180_before_181_conversion_does_not_spend_shield(self):
        self.v.hp -= 140
        self.v.shield = 90
        self.v.charges['攻击转化'] = 1
        self.assertEqual(self.b.damage(self.u, self.v, 100, '攻击'), 0)
        self.assertEqual((self.v.hp, self.v.shield), (self.v.maxhp - 40, 90))
        self.assertEqual(self.b.damage(self.u, self.v, 100, '攻击'), 10)
        self.assertEqual(self.v.shield, 0)

    def test_174_ordinary_first_strike_bonus_adds_to_other_boosts(self):
        b = Battle([3673], [dict(uid=4422, panel={'hp': 1600})], audit=True)
        b.front(0).give('增伤', 1, .5)
        c = b.execute(b.front(0), 32336, True)
        # 普通两项各 50% 累加，32336 首次使用的额外 25% 独立相乘。
        self.assertEqual(c.multiplier, (1+.5+.5)*1.25)

    def test_177_ordinary_percent_reduction_is_additive(self):
        b = Battle([4422], [3673])
        u, v = b.front(0), b.front(1)
        v.give('减伤', 1, .5)
        c = b.execute(u, 36141, True)
        self.assertEqual(c.damage, 0)

    def test_old_ancient_soul_cannot_deal_more_than_missing_hp(self):
        b = Battle([dict(uid=3524, soul=832)], [4422])
        u, v = b.front(0), b.front(1)
        u.last_move = 31565
        u.hp -= 19
        b.trigger('selected', u, 25892, 'wait')
        self.assertEqual((u.hp, v.hp), (u.maxhp, v.maxhp - 19))
