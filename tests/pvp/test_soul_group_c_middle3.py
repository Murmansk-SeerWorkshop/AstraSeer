"""C-group carry-over and final-loss contracts, including ordinary teammates."""
import unittest
from unittest.mock import patch

from pvp import registry, soul_group_c as group, trial_souls
from pvp.snapshot import fork
from pvp.engine import Battle
from pvp.state import Cast


def arena(left, right=(3507,), *, version=5):
    return Battle(left, right, rules_version=version, experimental=True, audit=True)


def cast(u, v, *, attack=True, **kwargs):
    m = next(m for m in u.skills.values() if m.attack == attack)
    return Cast(u, v, m, True, power=m.power, **kwargs)


def arrival(b, side):
    u = b.front(side)
    group.carrier_enter(b, u, b.enemy(u))
    return u


class Opening(unittest.TestCase):
    def test_bench_initialization_precedes_both_entries_and_never_repeats(self):
        for host in (0, 1):
            # 12cccd6 has the per-slot clock, but not the two new opt-ins.
            with patch.object(trial_souls, '_OPENERS', trial_souls._OPENERS | {1805, 1806}):
                b = Battle([3311, 4599, 4600], [4600, 4599, 3507], host=host,
                           experimental=True, rules_version=5, audit=True)
            self.assertEqual(sum(evt.get('hook') == 'initialize' and evt['soul'] in (1805, 1806)
                                 for evt in b.timeline), 4)
            for side, src in ((0, 2), (1, 0)):
                team = b.teams[side]
                self.assertEqual([p.memory['未来链接'] for p in team],
                                 [0 if i == src else 3 for i in range(3)])
                self.assertEqual((team[1].memory['命起'], team[1].memory['魂落']), (2, 2))
                team[1].memory['命起'], team[1].memory['魂落'] = 1, 3
                team[1].memory['未来链接'] = 1
                b.switch(side, 1)
                b.switch(side, src)
                self.assertEqual((team[1].memory['命起'], team[1].memory['魂落'],
                                  team[1].memory['未来链接']), (1, 3, 1))
            self.assertEqual(sum('附加 3 级未来链接' in s for s in b.opening), 4)

    def test_no_initialization_after_opening_or_with_wrong_identity(self):
        b = arena([3311, 4600, 4599])
        lead, source, other = b.teams[0]
        lead.memory.pop('未来链接', None)
        source.memory.pop('未来链接已授予', None)
        group.initialize(b, source, b.front(1))
        self.assertFalse(lead.memory['未来链接'])
        b.phase = '开局'
        source.soul_eid = other.soul_eid
        group.initialize(b, source, b.front(1))
        self.assertFalse(lead.memory['未来链接'])

    def test_only_a_defeated_linked_ally_loses_its_link(self):
        b = arena([4600, 3311, 3507])
        b.switch(0, 1)
        ally, enemy = b.front(0), b.front(1)
        self.assertEqual(ally.memory['未来链接'], 3)
        group.carrier_defeated(b, ally, enemy)
        self.assertEqual(ally.memory['未来链接'], 3)
        ally.hp, ally.out = 0, True
        group.carrier_defeated(b, ally, enemy)
        self.assertFalse(ally.memory['未来链接'])
        self.assertEqual(b.teams[0][2].memory['未来链接'], 3)


class CounterTransfer(unittest.TestCase):
    def test_old_member_snapshot_protects_specific_statuses_for_two_turns(self):
        b = arena([3311, 4599])
        old, v = b.front(0), b.front(1)
        old.status.update(睡眠=4, 失明=5, 星赐=3)
        group.carrier_leave(b, old, v, '主动')
        b.switch(0, 1)
        u = b.front(0)
        self.assertFalse(old.status)
        u.charges['免异常'] = 1
        self.assertFalse(b.inflict(v, u, '睡眠'))
        self.assertEqual(u.charges['免异常'], 1)
        self.assertFalse(b.inflict(v, u, '害怕'))
        self.assertFalse(u.charges['免异常'])
        for age in range(3):
            if age:
                b.turn += 1
                b.start()
            for name in ('睡眠', '失明', '星赐'):
                self.assertEqual(group.blocks_status(b, u, v, name), age < 2)
            self.assertFalse(group.blocks_status(b, u, v, '害怕'))
            self.assertFalse(b.purge(u))

    def test_four_distinct_statuses_cover_all_and_a_later_entry_replaces_them(self):
        b = arena([3311, 4599])
        old, v = b.front(0), b.front(1)
        old.status.update(睡眠=4, 失明=5, 星赐=3, 中毒=5)
        group.carrier_leave(b, old, v, '驱逐')
        b.switch(0, 1, entering=True)
        u = b.front(0)
        self.assertTrue(group.blocks_status(b, u, v, '烧伤'))
        b.switch(0, 0)
        group.carrier_leave(b, old, v, '主动')
        b.switch(0, 1)
        self.assertFalse(group.blocks_status(b, u, v, '中毒'))

    def test_defeat_transfers_only_live_deadlines_and_negative_stages_once(self):
        b = arena([4599], [3507, 3311, 2724])
        u, old = b.front(0), b.front(1)
        old.status.update(失明=5, 星赐=4, 石化=2)
        old.stages.update(spe=-2, atk=3, acc=-1)
        b.set_hp(old, 1, '消耗')
        u.give('必中', 1)
        u.give('先制', 1, 9)
        b.step(37087, 31478)
        self.assertTrue(b.pending)
        self.assertFalse(b.teams[1][1].status)
        other = fork(b, 13)
        other.step('wait', 'switch:2')
        self.assertEqual(other.front(1).stages['spe'], -2)
        self.assertIn('命魂转移', u.marks)
        b.step('wait', 'switch:1')
        successor = b.front(1)
        self.assertEqual(successor.status, {'失明': 5, '星赐': 4})
        self.assertEqual([successor.stages[k] for k in ('spe', 'atk', 'acc')], [-2, 0, -1])
        registry.trial_event(b, u, 'enemy_entry')
        self.assertEqual(successor.stages['spe'], -2)
        b.switch(1, 2)
        registry.trial_event(b, u, 'enemy_entry')
        self.assertFalse(b.front(1).down or b.front(1).status)

    def test_invalid_move_and_sacrifice_do_not_assign_a_successor_penalty(self):
        for reason in ('失效', '献祭'):
            with self.subTest(reason=reason):
                b = arena([4599], [3507, 3311])
                u, old = b.front(0), b.front(1)
                old.hp, old.stages['spe'], old.status['中毒'] = 0, -2, 4
                old.temp['主动退场'] = int(reason == '献祭')
                b.verdict(cast(u, old, invalid=reason == '失效'))
                b.resolve_ko()
                group.enemy_entry(b, u, b.front(1))
                self.assertFalse(b.front(1).down or b.front(1).status)


class TraceCarrier(unittest.TestCase):
    def test_departed_owner_grants_next_member_then_attack_consumes_the_mark(self):
        b = arena([4532, 3311], [3507, 2724])
        owner, v = b.front(0), b.front(1)
        owner.hp = 0
        b.resolve_ko()
        u = arrival(b, 0)
        self.assertFalse(u.trial_only)
        self.assertEqual(u.memory['刻'], 1)
        group.carrier_used(b, u, v, cast(u, v, attack=False))
        group.carrier_used(b, u, v, cast(u, v, bonus=True))
        self.assertEqual(u.memory['刻'], 1)
        c = cast(u, v, hits=4)
        group.carrier_used(b, u, v, c)
        group.carrier_used(b, u, v, c)
        arrival(b, 0)
        self.assertEqual((u.memory['刻'], v.memory['痕'], u.charges['免攻']), (0, 1, 1))

    def test_new_opponent_gets_trace_after_return_and_no_charge(self):
        b = arena([4532, 3311, 3507], [3507, 3311])
        b.front(0).hp = 0
        b.resolve_ko()
        b.step('switch:1', 'wait')
        u = arrival(b, 0)
        stale = cast(u, b.front(1))
        b.switch(0, 2)
        b.switch(1, 1)
        b.switch(0, 1)
        v = b.front(1)
        group.carrier_used(b, u, stale.target, stale)
        self.assertEqual(u.memory['刻'], 1)
        group.carrier_used(b, u, v, cast(u, v, missed=True))
        self.assertEqual((u.memory['刻'], v.memory['痕'], u.charges['免攻']), (0, 1, 0))

    def test_history_is_required_and_defeat_draws_only_on_next_entry(self):
        b = arena([4532], [3507, 3311, 2724])
        owner, old = b.front(0), b.front(1)
        old.hp = 0
        b.resolve_ko()
        self.assertTrue(b.pending)
        before = b.rng.getstate()
        group.carrier_defeated(b, old, owner)
        self.assertEqual(before, b.rng.getstate())
        b.step('wait', 'switch:1')
        u = arrival(b, 1)
        self.assertEqual(len({'疲惫', '害怕'}.intersection(u.status)), 1)
        after = b.rng.getstate()
        arrival(b, 1)
        self.assertEqual(after, b.rng.getstate())

    def test_already_granted_marks_are_retained_after_the_source_vanishes(self):
        b = arena([4532, 3311], [3507, 4586])
        owner, v = b.front(0), b.front(1)
        owner.hp = 0
        b.resolve_ko()
        u = arrival(b, 0)
        self.assertTrue(owner.memory['消逝'])
        self.assertIsNone(b.previous_member(0))
        group.carrier_used(b, u, v, cast(u, v))
        self.assertEqual((u.memory['刻'], u.charges['免攻']), (0, 1))

    def test_forged_counter_in_an_unrelated_lineup_never_triggers(self):
        b = arena([3311, 3507])
        u, v = b.front(0), b.front(1)
        u.memory['刻'] = 1
        group.carrier_used(b, u, v, cast(u, v))
        self.assertFalse(v.memory['痕'])
        self.assertEqual(u.memory['刻'], 1)


class Pages(unittest.TestCase):
    def test_automatic_and_manual_replacements_can_collect_pages_from_the_bench(self):
        for manual in (False, True):
            with self.subTest(manual=manual):
                b = arena([3507, 4586], [3507, 3311, 2724] if manual else [3507, 3311])
                source, old = b.teams[0][1], b.front(1)
                cap, old.hp = source.maxhp, 0
                gain = min(cap, old.maxhp)//10
                b.resolve_ko()
                if manual:
                    self.assertEqual(source.memory['空妄诗章'], 0)
                    b.step('wait', 'switch:1')
                arrival(b, 1)
                arrival(b, 1)
                self.assertTrue(old.memory['消逝'])
                self.assertEqual((source.maxhp, source.memory['空妄诗章']), (cap+gain, 1))

    def test_live_switch_or_opposing_owner_cannot_grant_a_page(self):
        b = arena([3507, 4586], [3507, 4586])
        b.switch(0, 1)
        arrival(b, 0)
        owner, old = b.front(0), b.front(1)
        self.assertFalse(owner.memory['空妄诗章'])
        old.hp = 0
        b.resolve_ko()
        arrival(b, 1)
        self.assertFalse(old.memory['消逝'] or owner.memory['空妄诗章'])

    def test_lethal_packets_preserve_one_hp_until_next_turn(self):
        for kind in ('攻击', '固定', '百分比', '属性'):
            with self.subTest(kind=kind):
                b = arena([4586])
                u, v = b.front(0), b.front(1)
                b.set_hp(u, 90, '消耗')
                u.memory['空妄诗章'], u.status['失明'] = 5, 4

                def hit():
                    if kind == '属性':
                        return b.element_damage(v, u, 1000, '次元龙')
                    return b.damage(v, u, 1000, kind)

                self.assertEqual(hit(), 89)
                self.assertEqual((u.memory['空元之渎'], u.memory['空妄诗章']), (1, 0))
                self.assertFalse(u.status)
                u.memory['空妄诗章'] = 2
                self.assertEqual(hit(), 0)
                self.assertEqual(u.memory['空妄诗章'], 2)
                self.assertEqual(sum('空元之渎首次致死保留体力' in s for s in b.log), 1)
                b.turn += 1
                b.start()
                self.assertEqual(hit(), 1)
                self.assertEqual(u.memory['空元之渎'], 1)
                self.assertFalse(any(x['residual'] for x in b.ledger.report(b)['net']))

    def test_true_damage_bypasses_the_save_and_leaves_pages_alone(self):
        b = arena([4586])
        u, v = b.front(0), b.front(1)
        u.memory['空妄诗章'] = 2
        self.assertEqual(b.damage(v, u, u.hp, '真实'), u.maxhp)
        self.assertEqual((u.hp, u.memory['空元之渎'], u.memory['空妄诗章']), (0, 0, 2))

    def test_conversion_and_cover_precede_save_and_same_turn_return_keeps_it(self):
        b = arena([4586, 3507])
        u, v = b.front(0), b.front(1)
        b.set_hp(u, 80, '消耗')
        u.charges['转化'] = 1
        self.assertEqual(b.damage(v, u, 120, '攻击'), 0)
        self.assertEqual(u.hp, 200)
        u.cover = 200
        self.assertEqual(b.damage(v, u, 300, '固定'), 100)
        self.assertFalse(u.memory['空元之渎'])
        self.assertEqual(b.damage(v, u, 120, '攻击'), 99)
        b.switch(0, 1, entering=True)
        b.switch(0, 0, entering=True)
        self.assertFalse(b.inflict(v, u, '睡眠'))
        self.assertEqual(b.damage(v, u, 180, '攻击'), 0)
        cap = u.maxhp
        b.finish_conditions(with_hooks=True)
        self.assertEqual(u.maxhp, cap-200)
        self.assertFalse(any(x['residual'] for x in b.ledger.report(b)['net']))

    def test_old_versions_and_forks_are_isolated(self):
        for version in range(1, 5):
            b = arena([4586, 4600], version=version)
            u, v = b.front(0), b.front(1)
            before = b.snapshot(), b.rng.getstate()
            group.pending_damage(b, u, v, '属性', u.hp, None)
            group.carrier_enter(b, u, v)
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        b = arena([4586])
        other = fork(b, 12)
        u, v = other.front(0), other.front(1)
        group.pending_damage(other, u, v, '属性', u.hp, None)
        self.assertTrue(u.memory['空元之渎'])
        self.assertFalse(b.front(0).memory['空元之渎'])


if __name__ == '__main__':
    unittest.main()
