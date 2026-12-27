"""Rule 5, soul 2038. Exercise granted verses independently of equipped clauses."""
import unittest

from pvp import soul_group_d as group
from tests.pvp.test_soul_group_d_middle import battle, cast


VERSES = (2372, 2373, 2374, 2375)
NO_VERSE_MOVES = [38206, 29229, 38207, 29230]


def recital(held, *, equipped=True):
    b, u, v = battle(2038, moves=None if equipped else NO_VERSE_MOVES)
    u.hp = v.hp = 1000
    b.pp(u, -4)
    for eid in held:
        u.memory['唱词'] += 1
        u.memory[f'唱词{eid}'] += 1
    return b, u, v


def enable(b, u, v, eid):
    if eid == 2372:
        v.status['烧伤'] = v.turn + 1
    elif eid == 2373:
        v.hp = u.hp + 1
    elif eid == 2374:
        b.change(v, 1, ('acc',))
    elif eid == 2375:
        v.give('必中', 1)


def fire(b, u, v, eid):
    if eid == 2372:
        group.used(b, cast(u, v, next(iter(u.skills))))
    elif eid == 2373:
        group.finish(b, u, v)
    elif eid == 2374:
        group.on_attack(b, u, v, cast(v, u, 38250, damage=1, hits=4))
    elif eid == 2375:
        group.purged(b, u, v, {'增伤': .2, '免异常': 1})


class GrantedVerseTests(unittest.TestCase):
    def assert_effects(self, u, v, *, stages=0, pp=0, priority=0, heals=0):
        self.assertEqual(u.stages, dict.fromkeys(u.stages, stages))
        self.assertEqual(u.pp, {mid: move.pp - 4 + pp for mid, move in u.skills.items()})
        self.assertEqual(u.hp, 1000 + (u.maxhp // 6) * heals)
        self.assertFalse(v.value('唱词降先制'))
        if priority:
            self.assertIn('唱词降先制', v.effects)
            effect = v.effects['唱词降先制']
            self.assertEqual((effect.start, effect.stop, effect.value),
                             (v.turn + 1, v.turn + 2, priority))
        else:
            self.assertNotIn('唱词降先制', v.effects)

    def test_one_matching_pair_runs_all_held_effects_once_with_or_without_equipment(self):
        # Only one condition is true. The other three effects must still run.
        for eid in VERSES:
            for equipped in (True, False):
                with self.subTest(event=eid, equipped=equipped):
                    b, u, v = recital(VERSES, equipped=equipped)
                    enable(b, u, v, eid)
                    fire(b, u, v, eid)
                    self.assert_effects(u, v, stages=1, pp=1, priority=1, heals=1)
                    self.assertEqual(u.memory['唱词'], 4)
                    self.assertFalse(u.temp['本回合获得唱词'])

    def test_no_matching_held_verse_even_if_condition_met_and_move_equipped(self):
        for eid in VERSES:
            with self.subTest(event=eid):
                b, u, v = recital([other for other in VERSES if other != eid])
                enable(b, u, v, eid)
                fire(b, u, v, eid)
                self.assert_effects(u, v)

    def test_other_conditions_cannot_replace_the_condition_for_this_event(self):
        for eid in VERSES:
            with self.subTest(event=eid):
                b, u, v = recital(VERSES)
                for other in VERSES:
                    if other != eid:
                        enable(b, u, v, other)
                fire(b, u, v, eid)
                self.assert_effects(u, v)

    def test_repeated_trigger_verse_scales_own_effect_only(self):
        for eid in VERSES:
            with self.subTest(event=eid):
                other = 2373 if eid == 2372 else 2372
                b, u, v = recital([eid, eid, other])
                enable(b, u, v, eid)
                fire(b, u, v, eid)
                self.assert_effects(u, v, stages=2 if eid == 2372 else 1,
                                    pp=2 if eid == 2373 else int(other == 2373),
                                    priority=2 if eid == 2374 else 0, heals=2 if eid == 2375 else 0)

    def test_two_distinct_events_on_one_attack_both_share_but_not_once_per_hit(self):
        b, u, v = recital([2372, 2374, 2375])
        enable(b, u, v, 2374)
        enable(b, u, v, 2375)
        fire(b, u, v, 2374)
        self.assert_effects(u, v, stages=1, priority=1, heals=1)
        fire(b, u, v, 2375)
        self.assert_effects(u, v, stages=2, priority=1, heals=2)

    def test_actual_use_even_if_invalid_or_missed_but_never_after_target_reentry(self):
        for flag in ('invalid', 'missed', 'bonus', 'reentry'):
            with self.subTest(flag=flag):
                b, u, v = recital([2372, 2373])
                enable(b, u, v, 2372)
                c = cast(u, v, 38171)
                if flag == 'reentry':
                    v.entries += 1
                else:
                    setattr(c, flag, True)
                group.used(b, c)
                expected = int(flag in ('invalid', 'missed'))
                self.assert_effects(u, v, stages=expected, pp=expected)

    def test_no_cross_trigger_from_absorbed_attack_or_stale_attacker(self):
        b, u, v = recital([2372, 2373, 2374, 2375])
        enable(b, u, v, 2374)
        group.on_attack(b, u, v, cast(v, u, 38250, damage=0, hits=3))
        stale = cast(v, u, 38250, damage=1, hits=3)
        v.entries += 1
        group.on_attack(b, u, v, stale)
        self.assert_effects(u, v)

    def test_granted_priority_has_its_own_clock_alongside_skill_and_equipment(self):
        b, u, v = recital([2372, 2374, 2374])
        v.give('降先制', 3, 3)
        v.give('装备降先制', 1, 1, later=True)
        original = v.info()['effects']
        enable(b, u, v, 2372)
        fire(b, u, v, 2372)
        self.assert_effects(u, v, stages=1, priority=2)
        for key, effect in original.items():
            self.assertEqual(v.info()['effects'][key], effect)
        for expected in ((3, 1, 2), (3, 0, 0)):
            v.turn += 1
            v.reset_turn()
            self.assertEqual(tuple(v.value(k) for k in ('降先制', '装备降先制', '唱词降先制')), expected)

    def test_finish_preserves_pre_heal_verdict_for_equipped_song_including_false(self):
        for held in ((), (2373, 2375)):
            for diff in (-1, 0, 1):
                with self.subTest(held=held, gap=diff):
                    b, u, v = recital(held)
                    v.hp = u.hp + diff
                    group.finish(b, u, v)
                    self.assertIn('欢歌原判', u.temp)
                    self.assertIs(type(u.temp['欢歌原判']), int)
                    self.assertEqual(u.temp['欢歌原判'], int(diff > 0))
                    n = int(bool(held) and diff > 0)
                    self.assert_effects(u, v, pp=n, heals=n)

    def test_inconsistent_totals_never_share_even_with_valid_source_count(self):
        for total in (0, 1, 3):
            for eid in VERSES:
                with self.subTest(total=total, event=eid):
                    b, u, v = recital([eid, 2373 if eid == 2372 else 2372])
                    u.memory['唱词'] = total
                    enable(b, u, v, eid)
                    fire(b, u, v, eid)
                    self.assert_effects(u, v)

    def test_invalid_counts_do_not_pass_a_numeric_sum_check_by_accident(self):
        for total, first, second in ((2, True, 1), (1, 2, -1), (2.0, 1, 1)):
            with self.subTest(total=total, first=first, second=second):
                b, u, v = recital(())
                u.memory.update(唱词=total, 唱词2372=first, 唱词2373=second)
                enable(b, u, v, 2372)
                fire(b, u, v, 2372)
                self.assert_effects(u, v)

    def test_acquisition_history_is_persistent_boolean_and_turn_counter_counts_new_copies(self):
        for mid, eid in zip((38171, 29215, 29216, 38172), VERSES):
            with self.subTest(verse=eid):
                b, u, v = recital(())
                for count in (1, 2):
                    group.start(b, u, v)
                    u.temp['使用技能'] = 1
                    u.last_move = mid
                    group.after_turn(b, u, v)
                    group.after_turn(b, u, v)
                    self.assertEqual(u.memory['唱词'], count)
                    self.assertEqual(u.memory[f'唱词{eid}'], count)
                    self.assertEqual(u.memory[f'唱词曾获{eid}'], 1)
                    self.assertEqual(u.temp['本回合获得唱词'], 1)
                    b.turn += 1
                    for p in (u, v):
                        p.turn = b.turn
                        p.reset_turn()

    def test_consume_preserves_earlier_history_and_records_each_spent_and_granted_verse(self):
        b, u, v = recital([2372, 2372, 2373, 2373])
        u.memory['唱词曾获2374'] = 1
        u.temp['本回合获得唱词'] = 2
        v.memory['曝'] = 1
        group.action_end(b, u, v)
        self.assertEqual([u.memory[f'唱词曾获{eid}'] for eid in VERSES], [1] * 4)
        self.assertEqual([u.memory[f'唱词{eid}'] for eid in VERSES], [0, 0, 0, 1])
        self.assertEqual((u.memory['唱词'], u.temp['本回合获得唱词']), (1, 3))
        enable(b, u, v, 2372)
        fire(b, u, v, 2372)
        self.assert_effects(u, v)

    def test_old_rules_do_not_share_or_record_history(self):
        for version in range(1, 5):
            with self.subTest(version=version):
                b, u, v = recital(VERSES)
                b.rules_version = version
                for eid in VERSES:
                    enable(b, u, v, eid)
                before = b.snapshot()
                for eid in VERSES:
                    fire(b, u, v, eid)
                group.action_end(b, u, v)
                self.assertEqual(b.snapshot(), before)
                self.assertNotIn('欢歌原判', u.temp)
