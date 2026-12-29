"""Rules-5 callback tests independent of when the central router is installed."""
import unittest
from unittest.mock import patch

from pvp import Battle, soul_group_b as group, soul_group_b_tail as soul
from pvp.state import Cast


def fixture(mark):
    row = dict(uid=soul.MARKS[mark][0], soul=mark, panel={'hp': 1200})
    # Skip any centrally installed rule-5 opening hooks in this direct fixture.
    b = Battle([row], [row], experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    u, v = b.front(0), b.front(1)
    return b, u, v


def next_turn(b, u, v):
    b.turn += 1
    for p in (u, v):
        p.stay += 1
        p.turn = b.turn
        p.reset_turn()


class Source(unittest.TestCase):
    def test_collapse_reentrant_callback_counts_cast_once_and_aborts_stale_seal(self):
        b, u, v = fixture(2139)
        u.hp = 400
        c = Cast(u, v, u.skills[35285], True, hits=4, damage=500)
        damage = b.damage

        def counter(*args, **kwargs):
            group.used(b, c)
            loss = damage(*args, **kwargs)
            v.entries += 1
            return loss

        with patch.object(b, 'damage', side_effect=counter) as call:
            group.used(b, c)
            self.assertEqual(call.call_count, 1)
        self.assertEqual((u.hp, v.hp), (800, 1000))
        self.assertFalse(v.value('封攻') or v.value('封属'))

    def test_collapse_threshold_and_both_clocks(self):
        for damage, key in ((300, '封属'), (301, '封攻')):
            with self.subTest(damage=damage):
                b, u, v = fixture(2139)
                b.set_hp(u, 100, '消耗')
                v.cover = 500
                u.give('禁疗', 2)
                soul.used(b, Cast(u, v, u.skills[35285], True, damage=damage))
                self.assertEqual((u.hp, v.hp, v.cover), (340, 1080, 500))
                self.assertTrue(v.value(key))
                self.assertFalse(any(t['residual'] for t in b.ledger.report(b)['net']))
                next_turn(b, u, v)
                self.assertTrue(v.value(key))
                next_turn(b, u, v)
                self.assertFalse(v.value(key))

    def test_zero_is_an_attack_use_but_a_status_move_is_not(self):
        for kwargs in ({'missed': True}, {'invalid': True}, {'damage': 0}):
            b, u, v = fixture(2139)
            soul.used(b, Cast(u, v, u.skills[27680], False))
            self.assertFalse(v.effects)
            soul.used(b, Cast(u, v, u.skills[35285], False, **kwargs))
            self.assertEqual((v.value('封属'), v.hp), (1, 1200))
            self.assertFalse(b.ledger.report(b)['events'])

    def test_collapse_respects_fall_and_longer_seal(self):
        b, u, v = fixture(2139)
        v.give('封攻', 4)
        soul.used(b, Cast(u, v, u.skills[35285], True, damage=400))
        self.assertEqual(v.effects['封攻'].stop, 5)
        v.hp = 0
        v.effects.clear()
        soul.used(b, Cast(u, v, u.skills[35285], True, damage=301))
        self.assertFalse(v.effects)

    def test_vanished_target_is_not_an_active_recipient(self):
        b, u, v = fixture(2139)
        v.memory['消逝'] = 1
        group.used(b, Cast(u, v, u.skills[35285], True, damage=400))
        self.assertEqual(v.hp, v.maxhp)
        self.assertFalse(v.effects)

    def test_barrier_pp_only_after_turn_and_capped_by_move(self):
        b, u, v = fixture(2139)
        b.pp(u, -99)
        soul.opponent_used(b, u, Cast(v, u, v.skills[27680], False))
        soul.after_turn(b, u, v)
        self.assertFalse(any(u.pp.values()))
        c = Cast(v, u, v.skills[35285], False, damage=300, hits=3)
        soul.opponent_used(b, u, c)
        self.assertFalse(any(u.pp.values()))
        soul.after_turn(b, u, v)
        soul.opponent_used(b, u, c)
        soul.after_turn(b, u, v)
        self.assertEqual(u.pp, {35285: 8, 27680: 2, 27681: 2, 35287: 2, 38515: 2})
        self.assertFalse(v.effects)
        soul.opponent_used(b, u, Cast(v, u, v.skills[35285], False, damage=301))
        soul.after_turn(b, u, v)
        self.assertEqual((u.pp[35285], v.value('降先制')), (8, 0))
        next_turn(b, u, v)
        self.assertEqual(v.value('降先制'), 1)


class Wheel(unittest.TestCase):
    def test_constant_one_no_stacking_and_constant_two_skill_healing_only(self):
        b, u, v = fixture(1499)
        u.shield, u.cover = 125, 320
        with patch.object(b.rng, 'randrange', return_value=0):
            soul.start(b, u, v)
        self.assertEqual((u.shield, u.cover, u.up), (200, 320, 6))
        self.assertFalse(v.value('禁疗'))
        next_turn(b, u, v)
        with patch.object(b.rng, 'randrange', return_value=1):
            soul.start(b, u, v)
        self.assertEqual(list(v.pp.values()).count(0), 1)
        v.hp = 200
        self.assertEqual((b.heal(v, 100), b.heal(v, 100, skill=False)), (0, 100))
        next_turn(b, u, v)
        self.assertFalse(v.value('禁疗'))

    def test_boundary_one_or_two_and_active_switch(self):
        for choice, changed in ((0, False), (1, False), (1, True)):
            b, u, v = fixture(1499)
            u.hp = 100
            with patch.object(b.rng, 'randrange', return_value=0):
                soul.start(b, u, v)
            v.temp['已切换'] = int(changed)
            with patch.object(b.rng, 'randrange', return_value=choice) as roll:
                soul.finish(b, u, v)
            self.assertEqual(roll.call_count, int(not changed))
            self.assertEqual((v.down, u.hp), (6 if not choice or changed else 0, 500 if choice else 100))
            self.assertEqual(soul.priority_bonus(b, u, 27723), 0)
            next_turn(b, u, v)
            self.assertEqual(soul.priority_bonus(b, u, 27723), choice)
            self.assertEqual(soul.priority_bonus(b, u, 35375), choice)


class Totem(unittest.TestCase):
    def test_interrupted_cast_or_extra_segment_cannot_release_blessings(self):
        b, u, v = fixture(1509)
        u.memory['贤之庇护'] = 1
        for attr in ('segment', 'interrupted'):
            c = Cast(u, v, u.skills[35442], False)
            setattr(c, attr, 1)
            self.assertIsNone(soul.release_blessings(b, c))
            self.assertTrue(u.memory['贤之庇护'])

    def test_release_reads_live_blessings_once_and_distinguishes_an_empty_totem(self):
        for attrs in ({'invalid': True}, {'missed': True}, {'hit_muted': True}, {'bonus': True}, {}):
            b, u, v = fixture(1509)
            u.memory.update(贤之庇护=1, 霸之庇护=1, 图腾免控记录=3)
            u.charges['图腾回气'] = 1
            c = Cast(u, v, u.skills[35442], False, **attrs)
            group.use(b, u, v, c)
            self.assertEqual(bool(u.charges['图腾回气']), c.bonus)
            self.assertTrue(u.memory['图腾免控记录'])
            if attrs:
                self.assertIsNone(soul.release_blessings(b, c))
                self.assertTrue(u.memory['贤之庇护'] and u.memory['霸之庇护'])
                continue
            self.assertEqual(soul.release_blessings(b, c), ('贤之庇护', '霸之庇护'))
            self.assertFalse(u.memory['图腾免控记录'])
            self.assertIsNone(soul.release_blessings(b, c))
            u.memory['威之庇护'] = 1
            group.used(b, c)
            self.assertTrue(u.memory['威之庇护'])
            u.memory.pop('威之庇护')
            self.assertEqual(soul.release_blessings(b, Cast(u, v, u.skills[35442], False)), ())

    def test_totem_records_successful_cleanses_only(self):
        from pvp import soul_group_b_special as field

        b, u, v = fixture(1509)
        group.enter(b, u, v)
        u.status.update(麻痹=4, 石化=4)
        cleanse = b.cleanse
        with patch.object(b, 'cleanse', side_effect=lambda target, keys: cleanse(target, ['麻痹'])):
            group.finish(b, u, v)
        self.assertTrue(field.blocks_status(b, u, '麻痹'))
        self.assertFalse(field.blocks_status(b, u, '石化'))
        with patch.object(b, 'rules_version', 4):
            self.assertFalse(field.blocks_status(b, u, '麻痹'))

    def test_three_distinct_blessings_on_first_turn(self):
        b, u, v = fixture(1509)
        soul.enter(b, u, v)
        u.status = {'麻痹': 4, '烧伤': 4}
        u.stages['def'] = -1
        u.pp[35439] = 0
        u.hp = 100
        soul.finish(b, u, v)
        self.assertEqual((u.status, u.hp, u.pp[35439]), ({'烧伤': 4}, 400, 1))
        self.assertEqual((u.shield, u.cover, v.value('失先')), (0, 0, 0))
        next_turn(b, u, v)
        soul.start(b, u, v)
        self.assertEqual((u.shield, u.cover), (300, 300))
        self.assertEqual((v.value('失先'), v.value('禁换'), v.value('降先制')), (1, 1, 1))
        self.assertTrue(b.purge(v))
        self.assertEqual((v.value('失先'), v.value('禁换')), (1, 0))
        u.status['害怕'] = 4
        u.pp[35439] = 0
        soul.finish(b, u, v)
        self.assertIn('害怕', u.status)
        self.assertEqual((u.hp, u.pp[35439]), (700, 1))
        next_turn(b, u, v)
        self.assertFalse(v.value('禁换') or v.value('失先') or v.value('降先制'))

    def test_fifth_zero_excluded_late_trigger_and_release(self):
        b, u, v = fixture(1509)
        soul.enter(b, u, v)
        u.pp[35442] = 0
        soul.finish(b, u, v)
        self.assertFalse(v.effects)
        self.assertFalse(u.pp[35442])
        next_turn(b, u, v)
        u.pp[35439] = 0
        soul.finish(b, u, v)
        self.assertNotIn('失先', v.effects)
        self.assertFalse(u.pp[35439])
        next_turn(b, u, v)
        soul.start(b, u, v)
        self.assertEqual(u.shield, 300)
        soul.used(b, Cast(u, v, u.skills[35442], False, hit_muted=True))
        next_turn(b, u, v)
        soul.start(b, u, v)
        self.assertEqual(u.shield, 600)
        soul.used(b, Cast(u, v, u.skills[35442], False))
        next_turn(b, u, v)
        soul.start(b, u, v)
        self.assertEqual(u.shield, 600)

    def test_return_during_and_after_two_off_field_turns(self):
        for turns, shield in ((1, 300), (2, 0)):
            b, u, v = fixture(1509)
            soul.enter(b, u, v)
            u.pp[35439] = 0
            soul.finish(b, u, v)
            next_turn(b, u, v)
            soul.start(b, u, v)
            u.reset_field()
            u.entries += 1
            u.turn = b.turn = b.turn + turns
            soul.enter(b, u, v)
            soul.start(b, u, v)
            self.assertEqual(u.shield, shield)


class Nyx(unittest.TestCase):
    def test_pre_use_weakens_once_even_if_attack_is_invalidated_afterwards(self):
        for invalid, missed in ((True, False), (False, True), (False, False)):
            b, u, v = fixture(1735)
            u.give('倪克斯体力上升', 1)
            c = Cast(u, v, u.skills[35660], True)
            soul.pre_use(b, u, v, c)
            c.invalid, c.missed = invalid, missed
            soul.prepare(b, c)
            self.assertEqual(v.down, 6)
            self.assertEqual(c.crit, not (invalid or missed))

    def test_first_turn_only_in_both_versions(self):
        for mark in (1555, 1735):
            b, u, v = fixture(mark)
            v.stages['spe'] = 1
            soul.start(b, u, v)
            self.assertFalse(v.value('封属'))
            self.assertEqual(b.damage(v, u, 100, '攻击'), 50)
            for kind in ('固定', '百分比'):
                self.assertEqual(b.damage(v, u, 100, kind), 50 if mark == 1735 else 100)
            next_turn(b, u, v)
            soul.start(b, u, v)
            self.assertEqual(v.value('封属'), 1)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
            next_turn(b, u, v)
            self.assertFalse(v.value('封属'))

    def test_equal_and_below_start_hp_are_distinct_for_base_soul(self):
        for mark in (1555, 1735):
            for loss in (0, 1):
                b, u, v = fixture(mark)
                u.hp = 500
                soul.start(b, u, v)
                self.assertFalse(u.effects)
                u.hp -= loss
                soul.finish(b, u, v)
                self.assertEqual(u.hp, 500-loss+(400 if loss or mark == 1735 else 0))
                self.assertEqual(v.hp, 800 if mark == 1735 else 1200)
                next_turn(b, u, v)
                self.assertEqual(soul.priority_bonus(b, u, 35660), int(mark == 1735 or not loss))
                self.assertEqual(soul.priority_bonus(b, u, 27862), int(mark == 1735))
                self.assertFalse(v.value('封属'))

    def test_increase_crit_and_advanced_only_silence(self):
        for mark in (1555, 1735):
            b, u, v = fixture(mark)
            u.hp = 500
            soul.start(b, u, v)
            u.hp += 1
            soul.finish(b, u, v)
            next_turn(b, u, v)
            c = Cast(u, v, u.skills[35660], False)
            soul.prepare(b, c)
            self.assertTrue(c.crit)
            self.assertEqual(v.down, 6 if mark == 1735 else 0)
            soul.used(b, c)
            self.assertNotIn('沉默', v.status)
            soul.used(b, Cast(u, v, u.skills[27862], False))
            self.assertEqual('沉默' in v.status, mark == 1735)
            next_turn(b, u, v)
            c = Cast(u, v, u.skills[35660], True)
            soul.prepare(b, c)
            self.assertFalse(c.crit)

    def test_midturn_reentry_has_no_start_snapshot(self):
        for mark in (1555, 1735):
            b, u, v = fixture(mark)
            soul.start(b, u, v)
            u.reset_field()
            u.entries += 1
            u.hp -= 1
            soul.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (1199, 1200))
            self.assertFalse(u.effects)


class RandomStages(unittest.TestCase):
    def test_compare_current_hp_and_draw_distinct_stages(self):
        for hp, count in ((1199, 3), (1200, 2)):
            b, u, v = fixture(1569)
            u.hp = hp
            soul.start(b, u, v)
            self.assertEqual((u.up, sum(u.stages.values()), v.up), (count, count, 0))
            self.assertTrue(b.rng.draws)
            u.stages = dict.fromkeys(u.stages, 6)
            soul.start(b, u, v)
            self.assertEqual(set(u.stages.values()), {6})


def live(mark, *, other=3291, version=5):
    holder = dict(uid=soul.MARKS[mark][0], soul=mark, panel={'hp': 4000})
    rival = dict(uid=other, panel={'hp': 4000})
    b = Battle([holder, 4766, 3586], [rival, 3673, 4903], experimental=True, rules_version=version,
               audit=True, seed=817)
    return b, b.front(0), b.front(1)


class Executor(unittest.TestCase):
    def test_initialize_allows_only_real_bench_owner_during_opening(self):
        b = Battle([4766, 4258], [3673], experimental=True, rules_version=4)
        p, v = b.teams[0][1], b.front(1)
        base = p.base['atk']
        b._phase('开局')
        group.initialize(b, p, v)
        self.assertFalse(p.memory['执行者'])
        b.rules_version = 5
        for target, field, other in ((b, 'phase', '选招'), (p, 'entries', 1), (p, 'soul_eid', 0)):
            with patch.object(target, field, other):
                group.initialize(b, p, v)
                self.assertFalse(p.memory['执行者'])
        group.initialize(b, p, v)
        group.initialize(b, p, v)
        self.assertEqual((p.memory['执行者'], p.base['atk']), (5, base+40))
        self.assertFalse(p.value('必中'))
        b.switch(0, 1)
        self.assertEqual((p.memory['执行者'], p.base['atk']), (5, base+40))

    def test_match_form_and_critical_only_without_copying_unrelated_immunities(self):
        b, u, v = live(2139, other=4554)
        self.assertTrue(u.value('免固定'))
        self.assertFalse(u.value('免百分比') or u.value('固有免控'))
        v.memory['形态'] = 1
        self.assertEqual(soul._copyable(b, v), ('百分比',))
        v.memory['消逝'] = 1
        self.assertFalse(soul._copyable(b, v))
        for rival in (4950, dict(uid=3896, soul=1165)):
            b = Battle([4258], [rival], experimental=True)
            b.start()
            u, v = b.front(0), b.front(1)
            self.assertTrue(u.value('免暴伤'))
            self.assertFalse(u.value('免攻击') or u.value('免暴') or u.charges['抵暴'])
            if rival == 4950:
                v.reserve = None
            else:
                v.entries = 3
            self.assertFalse(soul._copyable(b, v))

    def test_mixed_accuracy_attack_query_does_not_make_status_moves_sure(self):
        from pvp import soul_group_b_special as field

        for sid, moves in ((2139, [35285, 27680, 20241, 35287]), (1555, [35660, 20491, 27863, 35664]),
                           (1735, [35660, 20491, 27863, 35664])):
            b = Battle([dict(uid=soul.MARKS[sid][0], soul=sid, moves=moves)], [4766], experimental=True)
            u, v = b.front(0), b.front(1)
            if sid != 2139:
                self.assertFalse(field.sure_attack(b, u, u.skills[moves[0]]))
                u.stages['atk'] = u.stages['spa'] = 6
                b.trigger('battle_end', u)
                next_turn(b, u, v)
            self.assertFalse(u.value('必中'))
            before = b.snapshot(), b.rng.getstate()
            for move in u.skills.values():
                self.assertEqual(field.sure_attack(b, u, move), move.attack)
            self.assertEqual(before, (b.snapshot(), b.rng.getstate()))
            b.rules_version = 4
            self.assertFalse(field.sure_attack(b, u, u.skills[moves[0]]))

    def test_bench_executors_start_once_and_do_not_reset_on_switch(self):
        from pvp import soul_group_b_special as field

        b = Battle([4766, dict(uid=4258, soul=2139)], [3291], experimental=True)
        u, p = b.teams[0]
        original = Battle([4258], [3291], experimental=True, rules_version=4).front(0)
        for _ in range(2):
            field.team_enter(b, u)
            field.team_start(b, u)
        self.assertEqual((p.memory['执行者'], p.base['spe']-original.base['spe']), (4, 32))
        self.assertTrue(u.value('免固定') and u.value('免百分比'))
        b.switch(0, 1)
        self.assertEqual((p.memory['执行者'], p.value('必中')), (4, 1))
        self.assertFalse(p.value('免固定') or p.value('免百分比'))

    def test_entry_is_idempotent_and_copies_only_known_soul_immunities(self):
        _, old, _ = live(2139, version=4)
        self.assertFalse(old.memory['执行者'] or old.value('必中'))
        for other in (3291, 3550, 3586):
            with self.subTest(other=other):
                b, u, v = live(2139, other=other)
                self.assertEqual(u.memory['执行者'], 5)
                self.assertEqual(u.base['hp'], old.base['hp'])
                self.assertTrue(u.value('必中'))
                for key in ('atk', 'def', 'spa', 'spd', 'spe'):
                    self.assertEqual(u.base[key], old.base[key]+40)
                if other == 3586:
                    v.give('免固定', 2)
                    b.trigger('start', u)
                for kind in ('固定', '百分比'):
                    self.assertEqual(b.damage(v, u, 100, kind), 100 if other == 3586 else 0)
                b.switch(0, 1)
                b.switch(0, 0)
                self.assertEqual((u.memory['执行者'], u.base['spe']-old.base['spe']),
                                 (5, 40) if other == 3586 else (4, 32))
                self.assertFalse(u.value('免固定') or u.value('免百分比'))

    def test_spend_once_per_round_and_cooldown_on_replenishment(self):
        b, u, v = live(2139)
        initial = u.stat('atk')
        u.temp['使用技能'] = v.temp['使用技能'] = 1
        b.trigger('after_turn', u)
        self.assertEqual((u.memory['执行者'], u.stat('atk')), (4, initial-8))
        b.trigger('after_turn', u)
        self.assertEqual(u.memory['执行者'], 4)
        for turn, expected in ((2, 4), (3, 3), (4, 3), (5, 2), (6, 1), (7, 2)):
            next_turn(b, u, v)
            b.trigger('start', u)
            b.trigger('after_turn', u)
            self.assertEqual((u.turn, u.memory['执行者']), (turn, expected))
        self.assertEqual(u.memory['源式阵列冷却'], 3)

    def test_death_transfers_remaining_executors_but_creates_no_team_slot(self):
        from pvp import soul_group_b_special as field

        b, u, v = live(2139)
        u.hp = 0
        b.resolve_ko()
        self.assertEqual((u.out, u.memory['执行者'], b.party[0]['执行者']), (True, 0, 4))
        self.assertEqual(len(b.teams[0]), 3)
        self.assertEqual(b.pending, (0,))
        b.step('switch:1', 'wait')
        ally = b.front(0)
        field.team_start(b, ally)
        self.assertTrue(ally.value('免固定') and ally.value('免百分比'))
        self.assertEqual(b.party[0]['执行者'], 3)
        b.party[0]['执行者'] = 1
        next_turn(b, ally, v)
        field.team_start(b, ally)
        self.assertFalse(ally.value('免固定') or ally.value('免百分比'))


class FieldEffects(unittest.TestCase):
    def test_wheel_distinguishes_two_active_entries_in_one_turn(self):
        b, u, _ = live(1499)
        for slot in (1, 2, 1):
            b.switch(1, slot)
            v = b.enemy(u)
            group.enemy_entry(b, u, v)
            self.assertTrue(v.value('禁疗'))
            self.assertEqual(u.temp['命运之轮·补恒'], (slot, v.entries))
            before = b.snapshot(), b.rng.getstate(), list(b.log)
            group.enemy_entry(b, u, v)
            self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log))
        self.assertEqual(set(u.stages.values()), {1})

    def test_active_switch_completes_wheel_exactly_once(self):
        from pvp import registry, soul_group_b_special as field

        for roll in (0, 1):
            b, u, _ = live(1499, version=4)
            b.rules_version = 5
            with patch.object(b.rng, 'randrange', return_value=roll):
                b.trigger('start', u)
            b.switch(1, 1)
            new = b.enemy(u)
            # With a newer registry the switch already emitted this event.
            registry.trial_event(b, u, 'enemy_entry')
            registry.trial_event(b, u, 'enemy_entry')
            self.assertEqual(set(u.stages.values()), {1})
            self.assertEqual((u.shield, u.cover), (200, 200))
            self.assertTrue(new.value('禁疗'))
            self.assertEqual(list(new.pp.values()).count(0), 1)
            b.trigger('battle_end', u)
            self.assertEqual(field.received_damage(b, new, '固定', 100), 100)
            next_turn(b, u, new)
            for kind in ('固定', '百分比', '攻击', '真实'):
                expected = 130 if kind in ('固定', '百分比') else 100
                self.assertEqual(field.received_damage(b, new, kind, 100), expected)
            next_turn(b, u, new)
            self.assertEqual(field.received_damage(b, new, '百分比', 100), 100)

    def test_forced_switch_and_simultaneous_switch_do_not_complete_wheel(self):
        from pvp import registry

        for active in (False, True):
            b, u, _ = live(1499)
            if active:
                b.switch(0, 1)
                b._switch_group([(0, 0), (1, 1)])
            else:
                b.switch(1, 1, entering=True)
            registry.trial_event(b, u, 'enemy_entry')
            self.assertFalse(b.enemy(u).value('禁疗') or u.temp['命运之轮·补恒'])

    def test_totem_remembers_only_cleansed_controls_and_releases_on_fifth_hit(self):
        from pvp import soul_group_b_special as field

        b, u, v = live(1509)
        negatives = ('麻痹', '疲惫', '害怕', '冰封', '烧伤')
        u.status.update(dict.fromkeys(negatives, 3))
        b.trigger('battle_end', u)
        self.assertEqual(u.status, {'烧伤': 3})
        self.assertEqual(sum(field.blocks_status(b, u, s) for s in negatives), 3)
        self.assertFalse(field.blocks_status(b, u, '烧伤'))
        self.assertFalse(field.blocks_status(b, u, '失明'))
        before = u.memory['图腾免控记录']
        for kwargs in ({'hit_muted': True}, {'invalid': True}, {'missed': True}):
            soul.used(b, Cast(u, v, u.skills[35442], True, **kwargs))
            self.assertEqual(u.memory['图腾免控记录'], before)
        soul.used(b, Cast(u, v, u.skills[35442], True))
        self.assertFalse(any(field.blocks_status(b, u, s) for s in negatives))

    def test_totem_has_one_expiry_even_with_two_replacements(self):
        from pvp import soul_group_b_special as field

        b, u, v = live(1509)
        u.status['疲惫'] = 3
        u.pp[35439] = 0
        u.stages['atk'] = -1
        b.trigger('battle_end', u)
        b.switch(0, 1)
        self.assertEqual(u.memory['图腾离场回合'], 1)
        for turn, slot in ((1, 1), (2, 2), (3, 1)):
            if turn != 1:
                b.switch(0, slot)
                next_turn(b, b.front(0), v)
            front = b.front(0)
            front.hp = 100
            field.team_start(b, front)
            field.team_finish(b, front)
            active = turn < 3
            self.assertEqual((front.shield, front.cover), (300, 300) if active else (0, 0))
            self.assertEqual(front.hp, min(400, front.maxhp) if active else 100)
            self.assertEqual(field.blocks_status(b, front, '疲惫'), active)
            c = Cast(v, front, v.skills[30376], True)
            self.assertEqual(field.type_cap(b, c), 2 if active else None)
        u.turn = b.turn
        b.switch(0, 0)
        self.assertFalse(any(u.memory[k] for k in soul._BLESSINGS))

    def test_nyx_threshold_and_first_battle_end_only(self):
        from pvp import soul_group_b_special as field

        for mark, threshold, key in ((1555, 3, '倪克斯结界'), (1735, 12, '谧夜之幕')):
            for below in (False, True):
                b, u, v = live(mark)
                advanced = mark == 1735
                u.stages['atk'] = min(6, threshold)-int(below)
                u.stages['spa'] = max(0, threshold-6)
                u.status['烧伤'] = 10
                b.pp(u, -99)
                b.trigger('battle_end', u)
                self.assertEqual('烧伤' not in u.status, advanced and not below)
                self.assertEqual(bool(u.value(key)), advanced and not below)
                full = {k: m.pp for k, m in u.skills.items()}
                if advanced and not below:
                    self.assertEqual(u.pp, full)
                else:
                    self.assertFalse(any(u.pp.values()))
                for turn in (2, 3, 4):
                    next_turn(b, u, v)
                    u.stages['atk'] = u.stages['spa'] = 6  # No late activation.
                    b.pp(u, -99)
                    active = turn < 4 and not below
                    self.assertEqual(bool(u.value('必中')), active)
                    self.assertEqual(field.no_priority(b, v, v.skills[30376]), active)
                    self.assertFalse(field.no_priority(b, v, v.skills[25294]))
                    b.trigger('battle_end', u)
                    expected = full if advanced and active else dict.fromkeys(full, int(active))
                    self.assertEqual(u.pp, expected)

    def test_ghost_begins_after_defeat_and_follows_only_the_affected_entry(self):
        from pvp import soul_group_b_special as field

        b, u, v = live(1569, other=3586)
        expected = u.stat('atk')//2
        b.set_hp(u, 0, '消耗')
        b.resolve_ko()
        self.assertTrue(u.out)
        self.assertFalse(v.value('鬼火缠绕'))
        b.step('switch:1', 'wait')
        ally = b.front(0)
        self.assertEqual(v.value('鬼火伤害'), expected)
        field.team_finish(b, v)
        field.team_finish(b, v)
        # 3586 keeps the standard 15-point additional resistance.
        self.assertEqual(v.hp, 4000-expected*85//100)
        move = next(m for m in ally.skills.values() if m.attack)
        for kwargs in ({'bonus': True}, {'invalid': True}, {'missed': True}, {'hit_muted': True}):
            field.attacked(b, Cast(ally, v, move, True, **kwargs))
        self.assertFalse(v.value('鬼火易伤'))
        for amount in (100, 150, 200, 250, 250):
            c = Cast(ally, v, move, True, damage=0, hits=3)
            for _ in range(3):
                self.assertEqual(field.received_damage(b, v, '攻击', 100, c), amount)
            field.attacked(b, c)
            field.attacked(b, c)
            self.assertEqual(field.received_damage(b, v, '真实', 100, c), 100)
        b.switch(1, 1)
        b.switch(1, 0)
        field.attacked(b, c)
        self.assertFalse(v.value('鬼火缠绕') or v.value('鬼火易伤'))
        self.assertFalse(any(r['residual'] for r in b.ledger.report(b)['net']))

    def test_ghost_duration_suppression_and_version(self):
        from pvp import soul_group_b_special as field

        for version, mode in ((4, ''), (5, '不触发遗愿'), (5, '主动退场'), (5, '')):
            b, u, v = live(1569, other=3586, version=version)
            if mode:
                u.temp[mode] = 1
            u.hp = 0
            b.resolve_ko()
            b.step('switch:2', 'wait')
            for turn in range(2, 8):
                old = v.hp
                field.team_finish(b, v)
                self.assertEqual(v.hp < old, version == 5 and not mode and turn < 7)
                next_turn(b, b.front(0), v)

    def test_ghost_simultaneous_paired_fall_uses_current_body_at_defeat(self):
        # 413 defines the host's priority. The paired takeover order is a
        # simulator convention here, not independent evidence of live timing.
        for host in (0, 1):
            b = Battle([4344, 4766], [4950], host=host, experimental=True)
            u, v = b.front(0), b.front(1)
            u.hp = v.hp = 0
            b.resolve_ko()
            self.assertTrue(v.hp)
            self.assertIsNone(v.reserve)
            self.assertEqual('鬼火缠绕' in v.effects, host == 1)
