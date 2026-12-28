"""Rule 5 integration of the middle C group with casts, switches and defeats."""
import unittest
from unittest.mock import patch

from pvp import registry, soul_group_c_middle as group, trial_souls
from pvp.snapshot import fork
from pvp.engine import Battle
from pvp.state import Cast

MULTI = [11904, 28934, 28936, 37743]  # 4712, 11904 has EID 31 [4, 6].


def match(owner, foe=2724, *, team=(), rivals=(), resist=None, version=5, moves=None):
    left = dict(uid=owner, panel={'hp': 4000}, resist=resist, moves=moves)
    right = dict(uid=foe, panel={'hp': 4000})
    b = Battle([left, *team], [right, *rivals], experimental=True, rules_version=version, audit=True)
    return b, b.front(0), b.front(1)


def incoming(u, v, mid, **kwargs):
    m = v.skills[mid]
    return Cast(v, u, m, True, power=m.power, **kwargs)


class Defeat(unittest.TestCase):
    def test_sacrifice_is_not_an_enemy_defeat(self):
        for uid in (4532, 4600):
            b, u, v = match(uid, team=(3507,))
            v.stages['atk'] = 2
            ally = b.teams[0][1]
            ally.hp = 1
            u.sacrifice()
            b.resolve_ko()
            self.assertEqual(v.stages['atk'], 2)
            self.assertEqual(ally.hp, 1)

    def test_trace_reverses_only_the_surviving_opponents_positive_stages(self):
        for protected, expected in ((False, -3), (True, 3)):
            with self.subTest(protected=protected):
                b, u, v = match(4532, team=(3507,))
                v.stages.update(atk=3, spe=-1)
                if protected:
                    v.give('免弱化', 1)
                b.trigger('defeated', u)
                self.assertEqual(v.stages['atk'], 3)
                u.hp = 0
                b.resolve_ko()
                self.assertEqual((v.stages['atk'], v.stages['spe']), (expected, -1))
                self.assertIsNot(b.front(0), u)

    def test_trace_no_reversal_on_switch_suppressed_death_or_double_fall(self):
        for event in ('主动', '不触发遗愿', '双亡'):
            with self.subTest(event=event):
                b, u, v = match(4532, team=(3507,))
                v.stages['spe'] = 5
                if event == '主动':
                    b.switch(0, 1)
                else:
                    u.hp = 0
                    if event == '双亡':
                        v.hp = 0
                    else:
                        u.temp[event] = 1
                    b.resolve_ko()
                self.assertEqual(v.stages['spe'], 5)

    def test_link_levels_restore_live_members_before_choosing_a_successor(self):
        bench = [dict(uid=i, panel={'hp': 2000}) for i in (3507, 2724, 4586, 4618)]
        b, u, v = match(4600, team=bench)
        a, z, dead, gone = b.teams[0][1:]
        for p in (a, z, dead, gone):
            p.hp = 100
            b.pp(p, -99)
        z.memory['未来链接'] = 1
        dead.hp, dead.out = 0, True
        gone.hp, gone.out, gone.memory['消逝'] = 0, True, 1
        u.hp = 0
        b.resolve_ko()
        self.assertTrue(b.pending)
        self.assertEqual((a.hp, z.hp, dead.hp, gone.hp), (1000, 400, 0, 0))
        for p, restored in ((a, 3), (z, 1), (dead, 0), (gone, 0)):
            self.assertEqual([p.pp[i] for i in p.skills],
                             [min(m.pp, restored) for m in p.skills.values()])
            self.assertFalse(p.memory['未来链接'])
        b.trigger('defeated', u)
        self.assertEqual((a.hp, z.hp, v.hp), (1000, 400, 4000))

    def test_link_healing_respects_reduction_and_never_regrants_on_return(self):
        b, u, v = match(4600, team=(3507, 4586))
        ally, empty = b.teams[0][1:]
        ally.memory['未来链接'], empty.memory['未来链接'] = 2, 0
        b.switch(0, 1, entering=True)
        b.switch(0, 0)
        self.assertEqual(ally.memory['未来链接'], 2)
        for p in (ally, empty):
            p.hp = 10
            b.pp(p, -99)
        ally.give('受疗降低', 1, 50)
        u.hp = 0
        b.resolve_ko()
        self.assertEqual((ally.hp, empty.hp), (310, 10))
        self.assertEqual((set(ally.pp.values()), sum(empty.pp.values())), ({2}, 0))


class Counters(unittest.TestCase):
    MOVES = [37089, 37130, 37131, 28583]

    def test_counter_at_exact_threshold_even_when_the_cast_will_fail(self):
        b, v, u = match(4599, 4599, moves=self.MOVES)
        v.give('封攻', 1)
        c = b.execute(v, 37089, True)
        self.assertTrue(c.invalid)
        self.assertEqual((u.memory['命起'], u.memory['魂落']), (1, 3))
        self.assertEqual(v.status.get('睡眠'), v.turn + 2)
        self.assertFalse(u.charges['免攻'])
        self.assertEqual(u.hp, u.maxhp)

    def test_only_one_stack_for_an_entire_multi_hit_attack(self):
        b, v, u = match(4712, 4599, moves=MULTI)
        v.give('必中', 1)
        c = b.execute(v, 11904, True)
        self.assertGreaterEqual(c.hits, 4)
        self.assertGreater(c.damage, 0)
        self.assertEqual((u.memory['命起'], u.memory['魂落']), (1, 3))
        self.assertIn('睡眠', v.status)

    def test_no_trigger_for_high_power_attributes_random_unrolled_or_stale_casts(self):
        b, v, u = match(4599, 4599, moves=self.MOVES, team=(3507,))
        u.memory['命起'], u.memory['魂落'] = 1, 3
        for mid in (37089, 28583, 37131):
            registry.opponent_use(b, incoming(u, v, mid))
        registry.opponent_use(b, incoming(u, v, 37130, bonus=True))
        c = incoming(u, v, 37130)
        b.switch(0, 1)
        b.switch(0, 0)
        registry.opponent_use(b, c)
        self.assertEqual((u.memory['命起'], u.memory['魂落']), (1, 3))
        self.assertNotIn('睡眠', v.status)
        self.assertFalse(u.value('免攻'))

    def test_sleep_conversion_blocks_this_attack_only(self):
        b, v, u = match(4599, 4599, moves=self.MOVES)
        b.party[v.side]['星执'] = '睡眠'
        c = b.execute(v, 37089, True)
        self.assertIn('星赐', v.status)
        self.assertTrue(c.invalid and c.blocked)
        self.assertEqual((c.damage, u.memory['命起']), (0, 1))
        self.assertFalse(u.value('免攻') or u.charges['免攻'])
        self.assertFalse(b.execute(v, 37089, True).invalid)

    def test_immune_attacker_can_pierce_and_an_unrelated_guard_survives(self):
        b, v, u = match(4599, 4599, moves=self.MOVES)
        v.give('免异常', 1)
        v.charges['穿免攻'] = 1
        u.charges['免攻'] = 1
        c = b.execute(v, 37089, True)
        self.assertTrue(c.pierce and c.broke_guard)
        self.assertFalse(c.invalid)
        self.assertEqual((u.memory['命起'], u.charges['免攻']), (1, 1))
        self.assertFalse(u.value('免攻'))

    def test_use_resolved_604_power_once_never_treat_an_unrolled_base_as_zero(self):
        for power, expected in ((80, 3), (81, 2)):
            with self.subTest(power=power):
                b, u, v = match(4599, moves=self.MOVES)
                u.give('必中', 1)
                with patch.object(b.rng, 'randint', side_effect=(power, 240)) as rng:
                    c = b.execute(u, 37131, True)
                self.assertEqual((c.power, rng.call_count), (power, 2))
                self.assertEqual((u.memory['命起'], u.memory['魂落']), (expected, 4-expected))


class Gaze(unittest.TestCase):
    def test_attribute_use_precedes_invalidation_and_protects_only_this_turn(self):
        for foe, mid, mark, expected in ((4586, 28534, 0, True), (2724, 23977, 1, True),
                                         (2724, 23977, 0, False)):
            with self.subTest(foe=foe, mark=mark):
                b, u, v = match(4618, foe)
                v.memory['窥目'] = mark
                v.give('封属', 1)
                self.assertTrue(b.execute(v, mid, True).invalid)
                self.assertEqual(b.inflict(v, u, '烧伤'), not expected)
                self.assertEqual(v.memory['窥目'], mark)
                b.turn += 1
                b.start()
                self.assertFalse(b.immune(u, '异常'))

    def test_attack_does_not_grant_status_immunity_or_trigger_gaze_per_segment(self):
        b, v, u = match(4712, 4618, moves=MULTI)
        v.give('必中', 1)
        c = b.execute(v, 11904, True)
        self.assertGreaterEqual(c.hits, 4)
        self.assertEqual((v.hp, v.memory['窥目']), (3700, 1))
        self.assertFalse(b.immune(u, '异常'))


class WarSpirit(unittest.TestCase):
    def test_live_reduction_after_other_sources_before_cover(self):
        b, u, v = match(4622, resist={'固定': 20})
        u.memory['战意'] = 5
        u.give('减粉', 2, .5)
        u.cover = 100
        self.assertEqual(b.damage(v, u, 1000, '固定'), 220)
        self.assertEqual(b.damage(v, u, 1000, '百分比'), 400)
        self.assertEqual(b.damage(v, u, 100, '真实'), 100)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
        self.assertEqual(u.value('减粉'), .5)
        self.assertEqual(u.memory['战意'], 5)

    def test_shelter_at_ten_guarantees_equipped_resistances_only_and_persists(self):
        resist = {'烧伤': 1, '害怕': 20, '诅咒': 0, '固定': 35, '暴击': 10, '超频': 15}
        b, u, v = match(4622, team=(3507,), resist=resist)
        u.memory['战意'] = 7
        group.after_turn(b, u, v)
        self.assertEqual(u.resist, resist)
        copy = fork(b, 2)
        group.after_turn(copy, copy.front(0), copy.front(1))
        self.assertEqual(u.resist, resist)
        u.memory['战意'] = 8
        group.after_turn(b, u, v)
        self.assertEqual(u.resist, dict(resist, 烧伤=100, 害怕=100))
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertTrue(b.inflict(v, u, '诅咒'))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertFalse(b.inflict(v, u, '害怕'))


class Runes(unittest.TestCase):
    def test_fourth_slot_reduces_all_segments_once_and_leaves_later_attacks_alone(self):
        b, v, u = match(4712, 4586, moves=MULTI)
        u.give('必中', 1)
        v.give('必中', 1)
        b.execute(u, 37004, True)
        self.assertTrue(v.charges['卌'])
        v.give('封属', 1)
        self.assertTrue(b.execute(v, 28934, False).invalid)
        self.assertTrue(v.charges['卌'])
        u.give('减伤', 2, .1)
        with patch.object(b, 'damage', wraps=b.damage) as record:
            c = b.execute(v, 11904, False)
        amounts = [call.args[2] for call in record.call_args_list if call.args[3] == '攻击']
        self.assertEqual(len(amounts), c.hits)
        self.assertGreaterEqual(c.hits, 4)
        self.assertEqual(c.damage, sum(n//2 for n in amounts))
        self.assertFalse(v.charges['卌'])
        self.assertEqual((u.value('减伤'), u.effects['减伤'].stop), (.1, 3))
        self.assertGreater(b.execute(v, 11904, False).damage, c.damage)

    def test_fourth_slot_pending_reduction_does_not_cross_a_departure(self):
        for side in (0, 1):
            with self.subTest(side=side):
                b, u, v = match(4586, team=(3507,), rivals=(3056,))
                group.used(b, incoming(v, u, 37004, missed=True))
                self.assertTrue(v.charges['卌'])
                b.switch(side, 1, entering=True)
                b.switch(side, 0)
                self.assertFalse(v.charges['卌'])
                c = incoming(u, v, 17226)
                registry.opponent_use(b, c)
                self.assertFalse(u.value('减伤'))

    def test_third_slot_cleanses_at_start_not_at_entry_and_keeps_stages(self):
        b, u, v = match(4586)
        u.status.update(睡眠=5, 烧伤=5)
        u.stages['spa'] = -2
        group.enter(b, u, v)
        self.assertEqual(len(u.status), 2)
        b.turn += 1
        b.start()
        self.assertFalse(u.status)
        self.assertEqual(u.stages['spa'], -2)

    def test_first_lethal_hit_only_and_remaining_turn_protection(self):
        b, u, v = match(4586)
        u.hp = 70
        u.status['烧伤'] = 3
        u.memory['空妄诗章'] = 8
        hook = trial_souls.get_hook(b, u, 'pending_damage')

        def adjust(n):
            return hook(b, u, v, '攻击', n, None)

        self.assertEqual(adjust(69), 69)
        self.assertEqual(u.memory['空妄诗章'], 8)
        self.assertEqual(adjust(70), 69)
        u.hp = 1
        self.assertFalse(u.memory['空妄诗章'])
        u.memory['空妄诗章'] = 1
        self.assertEqual(adjust(50), 0)
        self.assertFalse(u.status)
        self.assertEqual(u.memory['空妄诗章'], 1)
        self.assertFalse(b.inflict(v, u, '害怕'))
        b.finish_conditions(with_hooks=True)
        self.assertEqual((u.maxhp, u.hp), (3800, 1))
        b.turn += 1
        b.start()
        self.assertEqual(adjust(100), 100)
        self.assertTrue(b.inflict(v, u, '害怕'))
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.maxhp, 3600)

    def test_pending_damage_rejects_stale_cast_bonus_and_wrong_version(self):
        b, u, v = match(4586, team=(3507,))
        c = incoming(u, v, 17226)
        b.switch(0, 1)
        b.switch(0, 0)
        bonus = incoming(u, v, 17226, bonus=True)
        for cast in (c, bonus):
            self.assertEqual(group.pending_damage(b, u, v, '攻击', 4001, cast), 4001)
        b.rules_version = 4
        self.assertEqual(group.pending_damage(b, u, v, '固定', 4001, None), 4001)
        self.assertFalse(u.memory['空元之渎'])

    def test_first_lethal_extra_damage_is_capped_but_true_damage_is_outside_the_hook(self):
        for kind in ('固定', '百分比', '属性'):
            with self.subTest(kind=kind):
                b, u, v = match(4586)
                b.turn += 1
                b.start()
                hook = trial_souls.get_hook(b, u, 'pending_damage')
                self.assertEqual(hook(b, u, v, '真实', 4001, None), 4001)
                self.assertFalse(u.memory['空元之渎'])
                self.assertEqual(hook(b, u, v, kind, 4001, None), 3999)
                self.assertEqual(u.memory['空元之渎'], u.turn)
                self.assertEqual(u.memory['空元之渎'], 2)

    def test_pre_shield_event_never_spends_the_lethal_guard(self):
        for kind in ('攻击', '固定', '百分比'):
            with self.subTest(kind=kind):
                b, u, v = match(4586)
                u.hp = 50
                u.memory['空妄诗章'] = 5
                u.shield = u.cover = 100
                registry.trial_event(b, u, 'incoming_damage', kind, 100, None)
                self.assertEqual(b.damage(v, u, 100, kind), 0)
                self.assertFalse(u.memory['空元之渎'])
                self.assertEqual((u.memory['空妄诗章'], u.hp), (5, 50))


class Isolation(unittest.TestCase):
    def test_old_versions_never_enable_the_six_marks_even_via_direct_callbacks(self):
        for version in range(1, 5):
            for uid in (4532, 4586, 4599, 4600, 4618, 4622):
                with self.subTest(version=version, uid=uid):
                    b, u, v = match(uid, 4586, team=(3507,), version=version)
                    u.memory.update(命起=4, 战意=8, 空妄诗章=3)
                    u.status['烧伤'] = 4
                    v.stages['spe'] = 2
                    ally = b.teams[0][1]
                    ally.memory['未来链接'], ally.hp = 3, 1
                    before = b.snapshot(), b.rng.getstate(), b.log[:]
                    group.enter(b, u, v)
                    group.start(b, u, v)
                    group.after_turn(b, u, v)
                    for mid in (36998, 28534):
                        group.opponent_use(b, u, v, incoming(u, v, mid))
                    self.assertIsNone(group.before_extra_damage(b, u, v, '固定', 100))
                    self.assertEqual((b.snapshot(), b.rng.getstate(), b.log), before)
                    u.hp, u.out = 0, True
                    group.defeated(b, u, v)
                    self.assertEqual((v.stages['spe'], ally.hp, ally.memory['未来链接']), (2, 1, 3))


if __name__ == '__main__':
    unittest.main()
