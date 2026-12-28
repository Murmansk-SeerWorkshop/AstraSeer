"""Isolated rule-5 soul callbacks with real trial owners, moves and settlement."""
import unittest
from unittest.mock import patch

from pvp import attack_rules, move_rules, soul_group_d as group, soul_group_d_middle as souls
from pvp.engine import Battle
from pvp.soul_terms import _verified
from pvp.state import Cast
from pvp.terms import references


def battle(mark, *, moves=None, allies=(2724,)):
    # Isolate individual callbacks from both roster and entry dispatch.
    owner = dict(uid=souls.MARKS[mark][0], soul=mark, panel={'hp': 3000}, moves=moves)
    with patch.object(Battle, 'trigger', return_value=None):
        b = Battle([owner, *allies], [dict(uid=4866, panel={'hp': 3000})],
                   experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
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
                self.assertEqual((u.memory[f'唱词曾获{verse}'], u.temp['本回合获得唱词']), (1, 1))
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
        # Isolate the lead-only fallback from the new roster-wide initialize.
        with patch.object(souls, 'initialize', return_value=None):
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


class MiddleSoulEvents(unittest.TestCase):
    def test_hero_layers_use_equipped_traits_and_apply_once_before_entry(self):
        for allies, layers in (((), 0), ((2724,), 1), ((3507,), 0),
                               ((2724, dict(uid=3507, soul=817)), 0),
                               ((2724, 4866, dict(uid=4163, soul=1389)), 1),
                               ((2724, 4866, 4163), 3),
                               ((2724, 4866, 4840, 4853, 4861), 5),
                               ((2724, 4946), None)):
            with self.subTest(allies=allies):
                b, u, v = battle(2009, allies=allies)
                u.entries = 0
                before = u.base.copy()
                group.initialize(b, u, v)
                group.initialize(b, u, v)
                self.assertEqual(u.memory.get('英雄之耀'), layers)
                gain = abs(before['atk'] - before['spa']) * 15 * (layers or 0) // 100
                for key, value in before.items():
                    self.assertEqual(u.base[key], value + (gain if key in ('def', 'spd', 'spe') else 0))
                u.entries = 1
                group.enter(b, u, v)
                self.assertEqual(bool(v.value('武诛')), bool(layers))
                if layers:
                    self.assertEqual(v.effects['武诛'].stop, v.turn + layers)

    def test_wuzhu_at_use_remaining_turns_damage_thresholds_and_removal(self):
        for hp, shield, cover, multiplier in ((1500, 0, 99, 1), (1501, 100, 0, 1.65),
                                              (1499, 200, 300, 1.5), (1501, 800, 500, 3)):
            with self.subTest(hp=hp, shield=shield, cover=cover):
                b, u, v = battle(2009)
                v.hp, v.shield, v.cover = hp, shield, cover
                v.give('武诛', 3, removable=False)
                v.turn += 1
                group.start(b, u, v)
                self.assertEqual(v.value('降先制'), 2)
                c = cast(u, v, 38086)
                group.use(b, u, v, c)
                group.prepare(b, c)
                self.assertAlmostEqual(u.temp['增伤'], .4)
                self.assertAlmostEqual(c.multiplier, multiplier)
                self.assertTrue(c.ignore_shield)
                self.assertFalse(u.value('无视强化'))
                group.used(b, c)
                self.assertFalse(v.value('武诛'))
                self.assertFalse(v.value('威怯'))
                self.assertEqual((v.shield, v.cover), (shield, cover))

    def test_wuzhu_only_regular_attacks_reapply_and_guard_break_has_a_target(self):
        b, u, v = battle(2009)
        u.memory['英雄之耀'] = 3
        for mid, flags in ((29149, {}), (38086, dict(bonus=True))):
            c = cast(u, v, mid, **flags)
            group.use(b, u, v, c)
            group.used(b, c)
            self.assertFalse(v.value('武诛'))
        c = cast(u, v, 38086, missed=True)
        group.use(b, u, v, c)
        self.assertFalse(v.value('武诛'))
        group.used(b, c)
        self.assertEqual(v.effects['武诛'].stop, v.turn + 3)
        for stale in (True, False):
            c = cast(u, v, 38086, pierce=True, broke_guard=True)
            group.use(b, u, v, c)
            if stale:
                v.entries += 1
            group.used(b, c)
            self.assertEqual(bool(v.value('武诛')), stale)
            self.assertEqual(bool(v.value('威怯')), not stale)
        self.assertEqual(v.effects['威怯'].stop, v.turn + 3)

    def test_temper_once_per_entry_recovery_only_for_empty_pp(self):
        b, u, v = battle(2009)
        group.enter(b, u, v)
        group.enter(b, u, v)
        self.assertEqual(u.charges['穿免攻'], 1)
        group.enemy_entry(b, u, v)
        group.enemy_entry(b, u, v)
        for p in (u, v):
            self.assertIn('砥砺', p.status)
            self.assertTrue(p.value('亮节'))
            self.assertFalse(p.value('威怯'))
            self.assertEqual(p.effects['亮节'].stop, p.turn + 3)
            p.pp[next(iter(p.pp))] = 0
            p.pp[list(p.pp)[1]] = 1
        group.turn_end(b, u, v)
        for p in (u, v):
            self.assertEqual(list(p.pp.values())[:2], [5, 1])
            p.turn += 3
            p.reset_turn()
            p.pp[next(iter(p.pp))] = 0
        group.turn_end(b, u, v)
        for p in (u, v):
            self.assertEqual(p.pp[next(iter(p.pp))], 0)

    def test_failed_temper_and_wuzhu_only_reduce_attributable_attack(self):
        b, u, v = battle(2009)
        v.give('免异常', 1)
        group.enemy_entry(b, u, v)
        self.assertNotIn('砥砺', v.status)
        self.assertFalse(v.value('亮节'))
        self.assertTrue(v.value('威怯'))
        v.give('武诛', 2, removable=False)
        c = cast(v, u, 38250)
        v.hp = 1500
        # The damage resolver already applied 威怯 to the original 100.
        self.assertEqual(group.incoming_damage(b, u, v, '攻击', 40, c), 40)
        v.hp -= 1
        self.assertEqual(group.incoming_damage(b, u, v, '攻击', 40, c), 20)
        for kind in ('百分比', '真实', '固定'):
            self.assertIsNone(group.incoming_damage(b, u, v, kind, 100, c))
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, None))
        v.entries += 1
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, c))

    def test_wuzhu_cast_local_ignore_cleanup_and_mirror_reduction_once(self):
        b = Battle([4800], [4800], experimental=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        u.give('威怯', 3, removable=False)
        c = cast(u, v, 38086)
        group.prepare(b, c)
        self.assertTrue(u.value('无视强化'))
        self.assertEqual(c.multiplier, 1)
        self.assertEqual(group.incoming_damage(b, v, u, '攻击', 40, c), 40)
        group.used(b, c)
        self.assertFalse(u.value('无视强化'))
        u.give('无视强化', 3)
        c = cast(u, v, 38086)
        group.prepare(b, c)
        group.used(b, c)
        self.assertEqual((u.effects['无视强化'].stop, u.effects['无视强化'].removable),
                         (u.turn + 3, True))

    def test_xingli_immunity_is_live_reduction_samples_after_pp_payment(self):
        b, u, v = battle(2033)
        group.enter(b, u, v)
        for owner, move, hook in ((v, 38250, group.opponent_use), (u, 29197, group.use)):
            owner.pp[move] = 2
            self.assertFalse(group.immune(b, u, v, '异常'))
            self.assertEqual(b.damage(v, u, 100, '攻击'), 85)
            owner.spend_pp(move)
            c = cast(owner, b.enemy(owner), move)
            hook(b, u, v, c)
            before = b.snapshot()
            self.assertTrue(group.immune(b, u, v, '异常'))
            self.assertFalse(group.immune(b, u, v, '弱化'))
            self.assertEqual(b.snapshot(), before)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 70)
            self.assertEqual(b.damage(v, u, 100, '固定'), 100)
            owner.pp[move] = 0
            self.assertTrue(group.immune(b, u, v, '异常'))
            owner.pp[move] = 2
            self.assertFalse(group.immune(b, u, v, '异常'))
            hook(b, u, v, c)
            self.assertEqual(u.value('减伤'), .15)
        u.give('减伤', 3, .5)
        v.pp[38252] = 1
        group.enemy_entry(b, u, v)
        self.assertEqual((u.value('减伤'), u.effects['减伤'].stop), (.5, u.turn + 3))

    def test_xingli_full_boost_branch_bound_to_start_and_use(self):
        for full, mid, expected in ((False, 38161, False), (True, 29197, False), (True, 38161, True)):
            with self.subTest(full=full, mid=mid):
                b, u, v = battle(2033)
                if full:
                    b.change(u, 1)
                group.start(b, u, v)
                b.change(v, 2, ('def',))
                v.give('护持', 1)
                v.give('常驻', 1, removable=False)
                c = cast(u, v, mid)
                group.use(b, u, v, c)
                self.assertEqual(u.stages['def'], 3 if expected else 1)
                self.assertEqual(v.stages['def'], 0 if expected else 2)
                self.assertEqual(bool(v.value('护持')), not expected)
                self.assertTrue(v.value('常驻'))
                v.give('延后', 1)
                group.prepare(b, c)
                self.assertTrue(v.value('延后'))
                u.turn += 1
                u.reset_turn()
                group.use(b, u, v, cast(u, v, 38161))
                self.assertTrue(v.value('延后'))

    def test_mehe_granted_verses_only_each_copy_applies_on_native_trigger(self):
        b, u, v = battle(2038)
        c = cast(u, v, 29215, invalid=True)
        v.status['烧伤'] = v.turn + 1
        group.used(b, c)
        self.assertFalse(u.up)
        u.memory.update(唱词=2, 唱词2372=2)
        v.status.clear()
        group.used(b, c)
        self.assertFalse(u.up)
        v.status['烧伤'] = v.turn + 1
        group.used(b, c)
        self.assertTrue(all(stage == 2 for stage in u.stages.values()))
        b, u, v = battle(2038)
        u.memory.update(唱词=2, 唱词2373=2)
        b.pp(u, -3)
        group.finish(b, u, v)
        self.assertTrue(all(u.pp[i] == m.pp - 3 for i, m in u.skills.items()))
        u.hp -= 1
        group.finish(b, u, v)
        self.assertTrue(all(u.pp[i] == m.pp - 1 for i, m in u.skills.items()))

    def test_mehe_attack_verse_excludes_zero_damage_misses_and_unboosted_enemy(self):
        b, u, v = battle(2038)
        u.memory.update(唱词=2, 唱词2374=2)
        c = cast(v, u, 38250, damage=2)
        group.on_attack(b, u, v, c)
        self.assertNotIn('唱词降先制', v.effects)
        b.change(v, 1, ('acc',))
        for flags in (dict(damage=0), dict(damage=2, missed=True),
                      dict(damage=2, invalid=True), dict(damage=2, bonus=True)):
            group.on_attack(b, u, v, cast(v, u, 38250, **flags))
            self.assertNotIn('唱词降先制', v.effects)
        group.on_attack(b, u, v, c)
        self.assertFalse(v.value('唱词降先制'))
        v.turn += 1
        v.reset_turn()
        self.assertEqual(v.value('唱词降先制'), 2)
        v.turn += 1
        v.reset_turn()
        self.assertFalse(v.value('唱词降先制'))

    def test_mehe_purge_verse_needs_active_removable_foe_effect(self):
        b, u, v = battle(2038)
        u.hp = 500
        u.memory.update(唱词=2, 唱词2375=2)
        v.give('常驻', 1, removable=False)
        v.give('未来', 1, later=True)
        group.purged(b, u, v, {'恢复': 30})
        self.assertEqual(u.hp, 500)
        v.give('必中', 1)
        group.purged(b, u, v, {})
        self.assertEqual(u.hp, 500)
        group.purged(b, u, v, {'恢复': 30, '增伤': .2})
        self.assertEqual(u.hp, 1500)

    def test_mehe_chorus_counts_duplicate_copies_and_never_revives_or_casts(self):
        b, u, v = battle(2038, allies=(2724, 4866))
        _, ally, fallen = b.teams[u.side]
        u.hp, ally.hp, fallen.hp = 1000, 100, 0
        u.memory.update(唱词=4, 唱词2372=3, 唱词2373=1)
        group.start(b, u, v)
        group.action_end(b, u, v)
        self.assertEqual((u.hp, ally.hp, fallen.hp), (1000, 200, 0))
        self.assertEqual(u.value('减伤'), .60)
        self.assertEqual((u.memory['唱词'], u.memory['唱词2372'], u.memory['唱词2373']), (0, 0, 0))
        self.assertEqual([u.memory[f'唱词曾获{i}'] for i in range(2372, 2376)], [1, 1, 0, 0])
        self.assertEqual((v.memory['曝'], u.temp['使用技能']), (1, 0))
        group.action_end(b, u, v)
        self.assertEqual((ally.hp, u.memory['唱词']), (200, 0))

    def test_mehe_already_exposed_foe_gives_fourth_slot_once_without_extra_verse(self):
        b, u, v = battle(2038, moves=[38172, 29215, 29216, 38171])
        v.memory['曝'] = 1
        ally = b.teams[0][1]
        ally.hp = 100
        u.memory.update(唱词=1, 唱词2372=1)
        group.start(b, u, v)
        u.temp['使用技能'] = 1
        u.last_move = 38172
        u.memory.update(唱词=3, 唱词2373=1, 唱词2374=1, 唱词2375=1)
        group.action_end(b, u, v)
        group.after_turn(b, u, v)
        self.assertEqual((v.memory['曝'], ally.hp), (1, 100))
        self.assertEqual((u.memory['唱词'], u.memory['唱词2372'], u.memory['唱词2375']), (1, 1, 0))

    def test_consuming_old_verses_alone_does_not_block_end_of_turn_grant(self):
        b, u, v = battle(2038)
        u.memory.update(唱词=4, 唱词2373=4)
        group.start(b, u, v)
        u.last_move = 38172
        u.temp['使用技能'] = 1
        group.action_end(b, u, v)
        group.after_turn(b, u, v)
        group.after_turn(b, u, v)
        self.assertEqual((u.memory['唱词'], u.memory['唱词2375']), (1, 1))

    def test_mehe_chorus_rejects_missing_verse_identities_and_dead_target(self):
        for total, identified, enemy_hp in ((3, 3, 100), (4, 2, 100), (4, 4, 0)):
            b, u, v = battle(2038)
            u.memory.update(唱词=total, 唱词2372=identified)
            v.hp = enemy_hp
            before = b.snapshot()
            group.action_end(b, u, v)
            self.assertEqual(b.snapshot(), before)

    def test_tudie_initialize_bench_then_enter_without_recolouring(self):
        owner = dict(uid=4861, moves=[38227, 38226, 38225, 38228])
        with patch.object(Battle, 'trigger', return_value=None):
            b = Battle([2724, owner], [4866], experimental=True, rules_version=4)
        b.rules_version = 5
        u, v = b.teams[0][1], b.front(1)
        group.initialize(b, u, v)
        self.assertEqual((b.party[0]['幕'], b.party[0]['幕记录']), (3, 10))
        self.assertNotIn('幕', b.party[1])
        b.party[0].update(幕=5, 幕记录=42)
        group.initialize(b, u, v)
        b.switch(0, 1)
        group.enter(b, u, v)
        self.assertEqual((b.party[0]['幕'], b.party[0]['幕记录']), (5, 42))
        self.assertEqual(b.party[1]['幕'], 1)

    def test_knight_lethal_check_after_mitigation_uses_up_speed_even_at_one_hp(self):
        for kind in ('攻击', '固定', '百分比', '真实'):
            with self.subTest(kind=kind):
                b, u, v = battle(2097)
                u.base['spe'] = 171
                self.assertIsNone(group.before_hp_loss(b, u, v, kind, u.hp, None))
                b.teams[0][1].hp = 0
                self.assertIsNone(group.before_hp_loss(b, u, v, kind, u.hp - 1, None))
                self.assertIsNone(group.before_hp_loss(b, u, v, '消耗', u.hp, None))
                self.assertEqual(u.base['spe'], 171)
                loss = group.before_hp_loss(b, u, v, kind, u.hp, None)
                self.assertEqual((loss, u.base['spe']), (u.hp - 1, 1))
                u.hp -= loss
                self.assertEqual(group.before_hp_loss(b, u, v, kind, 5, None), 0)
                self.assertEqual((u.hp, u.base['spe']), (1, 0))
                self.assertIsNone(group.before_hp_loss(b, u, v, kind, 1, None))
                u.base['spe'] = 200
                self.assertIsNone(group.before_hp_loss(b, u, v, kind, 1, None))

    def test_new_events_inert_for_legacy_rules_and_stale_casts(self):
        for version in (1, 2, 3, 4):
            b = Battle([4911, 4861], [4840], experimental=True, rules_version=version)
            u, v = b.front(0), b.front(1)
            v.pp[29197] = 0
            b.teams[0][1].hp = 0
            before = b.snapshot()
            self.assertFalse(group.immune(b, v, u, '异常'))
            self.assertIsNone(group.before_hp_loss(b, u, v, '攻击', u.hp, None))
            group.use(b, v, u, cast(v, u, 38161))
            self.assertEqual(b.snapshot(), before)
        b, u, v = battle(2033)
        b.change(u, 1)
        group.start(b, u, v)
        b.change(v, 2)
        c = cast(u, v, 38161)
        v.entries += 1
        before = b.snapshot()
        group.use(b, u, v, c)
        self.assertEqual(b.snapshot(), before)
