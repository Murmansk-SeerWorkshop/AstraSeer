"""Isolated rule-5 soul callbacks with real trial owners, moves and settlement."""
import unittest
from unittest.mock import patch

from pvp import attack_rules, move_rules, soul_group_d_middle as souls
from pvp.engine import Battle
from pvp.soul_terms import _verified
from pvp.state import Cast
from pvp.terms import references


def battle(mark, *, moves=None):
    # Exercise this module once even when central registration is present.
    owner = dict(uid=souls.MARKS[mark][0], soul=mark, panel={'hp': 3000}, moves=moves)
    with patch.object(Battle, 'trigger', return_value=None):
        b = Battle([owner, 2724], [dict(uid=4866, panel={'hp': 3000})],
                   experimental=True, rules_version=5, audit=True)
    return b, b.front(0), b.front(1)


def cast(u, v, mid, **kwargs):
    return Cast(u, v, u.skills[mid], True, power=u.skills[mid].power, **kwargs)


class MiddleSoulTests(unittest.TestCase):
    def test_pinned_owners_and_arguments(self):
        self.assertEqual(set(souls.MARKS), {2009, 2033, 2038, 2046, 2097})
        for mark, (owner, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(mark=mark):
                b, u, _ = battle(mark)
                self.assertEqual((u.uid, u.soul_eid), (owner, eid))
                self.assertEqual(_verified(mark, eid, args), (1, 0))
                self.assertTrue(active and missing)
                self.assertIs(type(souls.priority_bonus(b, u, next(iter(u.skills)))), int)

    def test_wuji_ignores_shield_and_positive_defense_without_clearing(self):
        b, u, v = battle(2009)
        souls.enter(b, u, v)
        v.shield = 10000
        v.stages['def'] = 4
        c = cast(u, v, 38086, checked_crit=True)
        souls.prepare(b, c)
        self.assertTrue(c.ignore_shield)
        self.assertEqual(attack_rules.stats(c, 'atk', 'def')[1], v.base['def'])
        b.strike(c)
        self.assertGreater(c.damage, 0)
        self.assertEqual((v.shield, v.stages['def']), (10000, 4))
        v.stages['def'] = -1
        self.assertEqual(attack_rules.stats(c, 'atk', 'def')[1], v.stat('def'))

    def test_wuji_renews_only_spent_attack_charge_and_leaving_resets(self):
        b, u, v = battle(2009)
        u.charges['穿免攻'] = 2
        souls.enter(b, u, v)
        for _ in range(3):
            c = cast(u, v, 38086)
            c.pierce = move_rules.pierces(u, c.id)
            self.assertTrue(c.pierce)
            souls.used(b, c)
            self.assertEqual(u.charges['穿免攻'], 3)
        for mid, flags in ((29149, {}), (38086, {'missed': True}), (38086, {'invalid': True})):
            c = cast(u, v, mid, **flags)
            souls.prepare(b, c)
            souls.used(b, c)
            self.assertFalse(c.ignore_shield)
            self.assertEqual(u.charges['穿免攻'], 3)
        b.switch(0, 1)
        souls.used(b, c)
        self.assertEqual(u.charges['穿免攻'], 0)

    def test_xingli_partial_boost_recovers_pp_only_at_battle_end(self):
        b, u, v = battle(2033)
        b.pp(u, -2)
        u.hp = 1000
        b.change(u, 1, ('atk', 'def', 'spa', 'spd', 'spe'))
        souls.start(b, u, v)
        self.assertEqual((u.up, u.stages['atk'], u.stages['acc']), (6, 2, 1))
        self.assertFalse(u.value('锁强化'))
        self.assertEqual(b.damage(v, u, 100, '攻击'), 85)
        self.assertTrue(all(u.pp[i] == m.pp - 2 for i, m in u.skills.items()))
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 915 + 450)
        self.assertTrue(all(u.pp[i] == m.pp - 1 for i, m in u.skills.items()))

    def test_xingli_full_boost_lock_and_low_pp_rechecked_at_finish(self):
        b, u, v = battle(2033)
        b.change(u, 1)
        b.pp(u, -2)
        souls.start(b, u, v)
        self.assertFalse(b.purge(u))
        self.assertFalse(b.clear_stages(u))
        self.assertTrue(all(n == 1 for n in u.stages.values()))
        v.pp[next(iter(v.skills))] = 1
        u.hp = 1000
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 1900)
        self.assertTrue(all(u.pp[i] == m.pp - 2 for i, m in u.skills.items()))
        u.turn += 1
        u.reset_turn()
        self.assertTrue(b.clear_stages(u))

    def test_xingli_boost_adds_to_normal_damage_for_this_cast_only(self):
        b, u, v = battle(2033)
        u.temp['增伤'] = .2
        for self_pp, foe_pp, bonus in ((2, 2, .15), (1, 2, .3), (0, 1, .3), (2, 1, .3)):
            with self.subTest(self_pp=self_pp, foe_pp=foe_pp):
                u.pp[29197] = self_pp
                v.pp[next(iter(v.skills))] = foe_pp
                c = cast(u, v, 38161, checked_crit=True)
                souls.prepare(b, c)
                b.strike(c)
                self.assertAlmostEqual(c.multiplier, 1 + .2 + bonus)
                souls.used(b, c)
                self.assertAlmostEqual(u.temp['增伤'], .2)
        c = cast(u, v, 29197)
        souls.prepare(b, c)
        self.assertAlmostEqual(u.temp['增伤'], .2)

    def test_mehe_exposed_foe_on_entry_only(self):
        b, u, v = battle(2038)
        b.pp(u, -3)
        u.hp = 800
        souls.enter(b, u, v)
        self.assertEqual((u.hp, u.value('弹控')), (800, 0))
        v.memory['曝'] = 1
        souls.enter(b, u, v)
        self.assertEqual(u.hp, u.maxhp)
        self.assertTrue(all(u.pp[i] == m.pp for i, m in u.skills.items()))
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertIn('烧伤', v.status)
        u.turn += 1
        u.reset_turn()
        self.assertFalse(u.value('弹控'))

    def test_mehe_matching_verse_on_use_even_on_invalid_skill(self):
        for mid, verse in ((38171, 2372), (29215, 2373), (29216, 2374), (38172, 2375)):
            with self.subTest(mid=mid):
                self.assertIn([verse, []], references()['skills'][str(mid)])
                b, u, v = battle(2038)
                u.memory['唱词'] = u.memory[f'唱词{verse}'] = 2
                souls.start(b, u, v)
                self.assertEqual(b.damage(v, u, 100, '攻击'), 70)
                u.give('技能无效', 1)
                self.assertTrue(b.execute(u, mid, first=True).invalid)
                souls.after_turn(b, u, v)
                self.assertEqual((u.memory['唱词'], u.memory[f'唱词{verse}']), (3, 3))
                self.assertEqual(u.value('减伤'), .30)

    def test_mehe_no_verse_when_other_gain_foe_use_or_unknown_move(self):
        for mid, external, foe_used in ((38171, 1, 0), (38172, 0, 1), (38173, 0, 0), (None, 0, 0)):
            with self.subTest(mid=mid, external=external, foe_used=foe_used):
                b, u, v = battle(2038)
                souls.start(b, u, v)
                u.memory['唱词'] += external
                u.temp['使用技能'] = int(mid is not None)
                u.last_move = mid
                v.temp['使用技能'] = foe_used
                souls.after_turn(b, u, v)
                self.assertEqual(u.memory['唱词'], external)
                self.assertFalse(u.value('减伤'))

    def test_nonremovable_reduction_does_not_replace_longer_skill_effect(self):
        for mark in (2033, 2038):
            b, u, v = battle(mark)
            u.memory['唱词'] = 1
            u.give('减伤', 3, .5)
            souls.start(b, u, v)
            self.assertEqual((u.value('减伤'), u.effects['减伤'].stop), (.5, u.turn+3))
            self.assertTrue(b.purge(u))

    def test_tudie_first_slot_dye_and_opposing_fallback(self):
        regular = [38225, 38226, 38227, 38228]
        for mid, expected in ((38225, 1), (38226, 4), (38227, 3), (38228, 2)):
            with self.subTest(mid=mid):
                b, u, v = battle(2046, moves=[mid]+[m for m in regular if m != mid])
                souls.enter(b, u, v)
                self.assertEqual(b.party[0]['幕'], expected)
                self.assertEqual(b.party[0]['幕记录'], (1 << 1) | (1 << expected))
                self.assertEqual((b.party[1]['幕'], b.party[1]['幕记录']), (1, 2))
                self.assertNotIn('幕变化回合', b.party[1])
                self.assertEqual(b.party[0].get('幕变化回合'), b.turn if expected != 1 else None)
                u.entries += 1
                b.party[0].update(幕=5, 幕记录=34)
                b.party[1].update(幕=2, 幕记录=6)
                souls.enter(b, u, v)
                self.assertEqual([p['幕'] for p in b.party], [5, 2])
                self.assertEqual([p['幕记录'] for p in b.party], [34, 6])

    def test_tudie_no_retrospective_opening_for_bench(self):
        b = Battle([2724, 4861], [2724], experimental=True, rules_version=5)
        b.switch(0, 1)
        u, v = b.front(0), b.front(1)
        souls.enter(b, u, v)
        self.assertNotIn('幕', b.party[0])
        self.assertEqual(b.party[1]['幕'], 1)

    def test_tudie_actual_colour_change_once_for_either_side(self):
        for changed in ((), (0,), (1,), (0, 1)):
            with self.subTest(changed=changed):
                b, u, v = battle(2046, moves=[38225, 38226, 38227, 38228])
                u.hp = 100
                b.pp(u, -2)
                souls.enter(b, u, v)
                souls.start(b, u, v)
                for side in changed:
                    b.party[side].update(幕=3, 幕记录=10, 幕变化回合=b.turn)
                souls.after_turn(b, u, v)
                souls.after_turn(b, u, v)
                self.assertEqual(u.hp, 1100 if changed else 100)
                self.assertTrue(all(u.pp[i] == max(0, m.pp - 2) + int(bool(changed))
                                    for i, m in u.skills.items()))

    def test_tudie_2391_change_and_restore_without_new_colour(self):
        b, u, v = battle(2046, moves=[38225, 38226, 38227, 38228])
        u.hp = 100
        u.memory['虚之彩'] = 2
        b.party[1].update(幕=1, 幕记录=10)
        souls.enter(b, u, v)
        souls.start(b, u, v)
        # 白 → 蓝 → 白. Both colours were already present in the history.
        b.party[1]['幕变化回合'] = b.turn
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 1100)
        self.assertEqual(u.memory['虚之彩'], 2)
        b.turn += 1
        u.turn = b.turn
        u.reset_turn()
        souls.start(b, u, v)
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 1100)

    def test_tudie_changes_before_return_count_only_while_on_field_at_end(self):
        b, u, v = battle(2046, moves=[38225, 38226, 38227, 38228])
        u.hp = 150
        b.switch(0, 1)
        b.party[1].update(幕=4, 幕记录=18, 幕变化回合=b.turn)
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 150)
        b.switch(0, 0)
        souls.enter(b, u, v)
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 1150)

    def test_departed_cast_or_fallen_front_cannot_receive_bonus(self):
        for mark, mid in ((2009, 38086), (2033, 38161)):
            b, u, v = battle(mark)
            c = cast(u, v, mid)
            v.entries += 1
            souls.prepare(b, c)
            self.assertFalse(c.ignore_shield)
            self.assertEqual(u.temp['增伤'], 0)
        for mark in souls.MARKS:
            b, u, v = battle(mark)
            u.hp = 0
            before = b.snapshot()
            for hook in (souls.enter, souls.start, souls.finish, souls.after_turn):
                hook(b, u, v)
            self.assertEqual(souls.priority_bonus(b, u, next(iter(u.skills))), 0)
            self.assertEqual(b.snapshot(), before)

    def test_knight_high_hp_restores_four_pp_and_ties_do_nothing(self):
        for gap in (0, 1):
            b, u, v = battle(2097)
            v.hp -= gap
            b.pp(u, -5)
            souls.start(b, u, v)
            self.assertTrue(all(n == gap for n in u.stages.values()))
            self.assertTrue(all(u.pp[i] == m.pp - 5 + 4*gap for i, m in u.skills.items()))
            self.assertEqual(souls.priority_bonus(b, u, 38417), 0)
            self.assertFalse(u.value('无视强化'))

    def test_knight_low_hp_is_snapshotted_and_cleared_on_switch(self):
        b, u, v = battle(2097)
        u.hp -= 1
        b.pp(u, -2)
        souls.start(b, u, v)
        v.hp = 2
        self.assertEqual(u.up, 0)
        self.assertTrue(all(u.pp[i] == m.pp - 2 for i, m in u.skills.items()))
        self.assertTrue(u.value('无视强化'))
        before = b.snapshot()
        for mid in u.skills:
            self.assertEqual(souls.priority_bonus(b, u, mid), 1)
        self.assertEqual(souls.priority_bonus(b, u, 999), 0)
        self.assertEqual(before, b.snapshot())
        b.switch(0, 1)
        self.assertEqual(souls.priority_bonus(b, u, 38417), 0)
        self.assertFalse(u.value('无视强化'))
