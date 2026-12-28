"""Partial rule-5 soulmarks. Use real effects while isolating the central hooks."""
import unittest

from pvp import attack_rules, soul_group_c_middle as group
from pvp.engine import Battle
from pvp.state import Cast


def arena(mark, *, bench=(), enemy=2724, enemy_bench=(), moves=None):
    # No new opening hooks even when this module is registered centrally.
    left = dict(uid=group.MARKS[mark][0], soul=mark, moves=moves, panel={'hp': 2000})
    right = dict(uid=enemy, panel={'hp': 2400})
    b = Battle([left, *bench], [right, *enemy_bench], experimental=True,
               rules_version=4, audit=True)
    b.rules_version = 5
    u, v = b.front(0), b.front(1)
    group.enter(b, u, v)
    return b, u, v


def cast(u, v, slot=1, **kwargs):
    move = tuple(u.skills.values())[slot-1]
    return Cast(u, v, move, True, power=move.power, **kwargs)


def next_turn(b):
    b.turn += 1
    for team in b.teams:
        for unit in team:
            unit.turn = b.turn
            unit.reset_turn()
    group.start(b, b.front(0), b.front(1))


class Trace(unittest.TestCase):
    def test_entry_window_and_first_mark(self):
        b, u, v = arena(1745)
        self.assertEqual(v.memory['痕'], 1)
        self.assertFalse(b.purge(u))
        self.assertTrue(u.value('无视强化'))
        next_turn(b)
        self.assertTrue(u.value('无视强化'))
        next_turn(b)
        self.assertFalse(u.value('无视强化'))
        v.memory.clear()
        u.entries += 1
        group.enter(b, u, v)
        self.assertFalse(v.memory['痕'])
        self.assertTrue(u.value('无视强化'))

    def test_nonpositive_priority_distinguishes_attack_from_other_damage(self):
        b, u, v = arena(1745)
        u.temp['精灵先制'], v.temp['精灵先制'] = -2, 2
        b.damage(v, u, 20, '固定')
        group.used(b, cast(u, v, 2))
        self.assertEqual(set(v.stages.values()), {-1})
        b.damage(v, u, 20, '攻击')
        group.used(b, cast(u, v))
        self.assertEqual(set(v.stages.values()), {-1})
        self.assertFalse(b.inflict(v, u, '睡眠'))
        self.assertTrue(b.inflict(v, u, '睡眠'))

    def test_high_priority_uses_locked_sum_and_kind(self):
        b, u, v = arena(1745)
        u.hp = 800
        u.temp['精灵先制'] = 2
        group.used(b, cast(u, v))
        self.assertEqual(v.hp, 2400)
        v.temp['精灵先制'] = 1
        group.used(b, cast(u, v, missed=True))
        self.assertEqual(v.hp, 2100)
        u.temp['精灵先制'] = 3
        u.give('禁疗', 1)
        group.used(b, cast(u, v, 2))
        self.assertEqual(u.hp, 1200)


class TwinForms(unittest.TestCase):
    def test_immunity_and_rearming_on_form_change(self):
        b, u, v = arena(1764)
        self.assertEqual(u.memory['形态'], 0)
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertEqual(b.damage(v, u, 75, '固定'), 0)
        self.assertEqual(b.damage(v, u, 75, '百分比'), 75)
        self.assertTrue(b.change(u, -1))
        self.assertEqual(group.priority_bonus(b, u, 36851), 1)
        self.assertEqual(group.priority_bonus(b, u, 28441), 0)
        self.assertTrue(u.value('必中'))
        u.spend('穿免攻')
        group.used(b, cast(u, v, invalid=True))
        self.assertEqual(group.priority_bonus(b, u, 36851), 0)
        self.assertFalse(u.value('必中'))
        self.assertFalse(v.memory['圣诰'])
        u.memory['形态'] = 1  # Skill 2064 writes this key, not the soul.
        group.used(b, cast(u, v, 3))
        self.assertFalse(b.change(u, -1))
        self.assertEqual(b.damage(v, u, 75, '百分比'), 0)
        self.assertEqual(b.damage(v, u, 75, '固定'), 75)
        self.assertTrue(b.inflict(v, u, '烧伤'))
        self.assertEqual(u.charges['穿免攻'], 1)
        next_turn(b)
        self.assertEqual(group.priority_bonus(b, u, 36851), 1)
        self.assertTrue(u.value('必中'))
        self.assertFalse(b.change(u, -1))
        u.temp['选择技能'] = True
        group.used(b, cast(u, v))
        self.assertEqual(v.memory['邪诲'], 1)

    def test_mark_targets_selected_attack_hit_only_and_persists(self):
        b, u, v = arena(1764)
        group.used(b, cast(u, v))
        u.temp['选择技能'] = True
        group.used(b, cast(u, v, 2))
        group.used(b, cast(u, v, missed=True))
        self.assertFalse(v.memory['圣诰'])
        for _ in range(4):
            group.used(b, cast(u, v, damage=0))
        v.reset_field()
        self.assertEqual(v.memory['圣诰'], 3)
        self.assertFalse(u.memory['圣诰'])
        self.assertFalse(v.memory['邪诲'])

    def test_skill_hit_grant_not_cleared(self):
        b, u, v = arena(1764)
        u.give('必中', 3, later=True)
        group.used(b, cast(u, v))
        next_turn(b)
        self.assertTrue(u.value('必中'))
        self.assertTrue(b.purge(u))
        self.assertTrue(b.immune(u, '固定'))


class Runes(unittest.TestCase):
    def test_slots_follow_the_loadout_and_only_ignore_positive_defense(self):
        b, u, v = arena(1791, moves=[37004, 36998, 28534, 28535])
        self.assertEqual(group.priority_bonus(b, u, 37004), 1)
        self.assertEqual(group.priority_bonus(b, u, 36998), 0)
        v.stages['spd'] = 3
        c = cast(u, v)
        group.prepare(b, c)
        self.assertEqual(attack_rules.stats(c, 'spa', 'spd')[1], v.base['spd'])
        self.assertEqual(v.stages['spd'], 3)
        group.used(b, c)
        self.assertFalse(u.value('无视强化'))
        group.prepare(b, cast(u, v, 2))
        self.assertFalse(u.value('无视强化'))
        u.give('无视强化', 1, removable=False)
        group.prepare(b, c)
        group.used(b, c)
        self.assertTrue(u.value('无视强化'))  # An independent effect survives.

    def test_second_slot_drains_each_positive_pp_into_current_move_only(self):
        b, u, v = arena(1791)
        u.pp[28534] = u.pp[28535] = 0
        v.pp[next(iter(v.pp))] = 0
        before = sum(v.pp.values())
        group.used(b, cast(u, v, 2, missed=True))
        self.assertEqual(sum(v.pp.values()), before)
        group.used(b, cast(u, v, 2))
        self.assertEqual((u.pp[28534], u.pp[28535]), (3, 0))
        self.assertEqual(sum(v.pp.values()), before-3)

    def test_fourth_drain_and_fifth_verdict(self):
        b, u, v = arena(1791)
        u.hp = 500
        v.cover = 300
        group.used(b, cast(u, v, 4, missed=True))
        self.assertEqual((u.hp, v.hp), (1160, 1740))
        group.verdict(b, cast(u, v, 5), False)
        self.assertEqual(u.maxhp, 2000)
        v.hp = 0
        group.verdict(b, cast(u, v, 4), True)
        self.assertEqual(u.maxhp, 2000)
        group.verdict(b, cast(u, v, 5), True)
        self.assertEqual((u.hp, u.maxhp), (1160, 1600))
        next_turn(b)
        self.assertEqual(u.temp['增伤'], .1)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 90)

    def test_pages_require_departed_units_and_use_individual_caps(self):
        b, u, v = arena(1791, bench=[3507, 4600], enemy_bench=[4532])
        dead, pending = b.teams[0][1:]
        other = b.teams[1][1]
        dead.hp = other.hp = pending.hp = v.hp = 0
        dead.out = other.out = v.out = True
        dead.maxhp, other.maxhp = 3000, 401
        u.memory['空妄诗章'] = 11
        group.start(b, u, v)
        self.assertEqual((u.maxhp, u.hp, u.memory['空妄诗章']), (2240, 2000, 12))
        self.assertEqual((dead.maxhp, other.maxhp), (0, 0))
        self.assertEqual((dead.memory['消逝'], other.memory['消逝']), (1, 1))
        self.assertFalse(pending.memory['消逝'] or v.memory['消逝'])
        group.start(b, u, v)
        self.assertEqual(u.maxhp, 2240)

    def test_no_contested_pages(self):
        b, u, v = arena(1791, bench=[3507], enemy_bench=[4586])
        dead = b.teams[0][1]
        dead.out, dead.hp = True, 0
        group.start(b, u, v)
        self.assertFalse(dead.memory['消逝'])
        self.assertFalse(u.memory['空妄诗章'])


class TwinCounters(unittest.TestCase):
    def test_exact_threshold_moves_one_level_and_sleep_can_convert(self):
        b, u, v = arena(1805, moves=[37089, 37130, 37131, 28583])
        self.assertEqual((u.memory['命起'], u.memory['魂落']), (2, 2))
        group.used(b, cast(u, v, 3))  # Undetermined random power.
        group.used(b, cast(u, v, 4))  # Non-attack.
        self.assertNotIn('睡眠', v.status)
        group.used(b, cast(u, v))
        self.assertIn('睡眠', v.status)
        self.assertEqual((u.memory['命起'], u.memory['魂落']), (3, 1))
        group.used(b, cast(u, v))  # Threshold now 40.
        self.assertEqual(v.hp, 2400)
        b.cleanse(v)
        b.party[v.side]['星执'] = '睡眠'
        group.used(b, cast(u, v, 2))
        self.assertIn('星赐', v.status)
        self.assertEqual((v.hp, u.memory['命起'], u.memory['魂落']), (1600, 4, 0))
        u.entries += 1
        group.enter(b, u, v)
        self.assertEqual(u.memory['魂落'], 0)

    def test_no_ko_thresholds_and_party_immunity(self):
        for up, hp, pp, immune in [(1, 400, 1, 0), (2, 900, 1, 1), (3, 900, 0, 0)]:
            with self.subTest(up=up):
                b, u, v = arena(1805)
                u.hp = 400
                b.pp(u, -99)
                u.memory['命起'], u.memory['魂落'] = up, 4-up
                group.verdict(b, cast(u, v), True)
                self.assertEqual(u.hp, 400)
                self.assertFalse(sum(u.pp.values()))
                group.verdict(b, cast(u, v), False)
                self.assertEqual((u.hp, set(u.pp.values())), (hp, {pp}))
                self.assertEqual(b.party[0].get('免异常次数', 0), immune)


class Links(unittest.TestCase):
    def test_only_first_opening_lead_grants_links_to_others(self):
        b, u, v = arena(1806, bench=[4532, 4554])
        self.assertEqual([p.memory['未来链接'] for p in b.teams[0]], [0, 3, 3])
        self.assertFalse(v.memory['未来链接'])
        b.teams[0][1].memory['未来链接'] = 1
        u.entries += 1
        group.enter(b, u, v)
        self.assertEqual(b.teams[0][1].memory['未来链接'], 1)

    def test_first_replacement_does_not_simulate_an_opening(self):
        b = Battle([4554, 4600], [2724], experimental=True, rules_version=4)
        b.switch(0, 1)
        b.rules_version = 5
        group.enter(b, b.front(0), b.front(1))
        self.assertFalse(b.teams[0][0].memory['未来链接'])


class Gaze(unittest.TestCase):
    def test_use_then_incoming_zero_damage_hit_converts_all_conditions(self):
        b, u, v = arena(1824, enemy=4532)
        u.hp, v.cover = 100, 50
        group.used(b, cast(u, v, 2))
        self.assertFalse(v.memory['窥目'])
        group.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp, v.memory['窥目']), (350, 2150, 1))
        b.inflict(u, v, '失明')
        b.inflict(u, v, '冻伤')
        v.give('免异常', 1)
        group.opponent_used(b, u, cast(v, u, missed=True))
        group.opponent_used(b, u, cast(v, u, invalid=True))
        group.opponent_used(b, u, cast(v, u, 2))
        self.assertEqual(v.memory['窥目'], 1)
        group.opponent_used(b, u, cast(v, u, damage=0))
        self.assertEqual(set(v.status), {'诅咒'})
        self.assertFalse(v.memory['窥目'])

    def test_clean_target_fears_and_fallen_target_is_skipped(self):
        b, u, v = arena(1824)
        v.memory['窥目'] = 1
        v.reset_field()
        group.used(b, cast(u, v))
        self.assertEqual(set(v.status), {'害怕'})
        v.hp = 0
        group.used(b, cast(u, v))
        self.assertFalse(v.memory['窥目'])


class WarSpirit(unittest.TestCase):
    def test_burn_and_damage_before_growth_with_persistent_fire_types(self):
        b, u, v = arena(1829, bench=[3954, 4649, 3507, 3407])
        b.teams[0][-1].memory['消逝'] = 1
        u.memory['战意'] = 4
        group.start(b, u, v)
        self.assertIn('烧伤', v.status)
        self.assertEqual(u.temp['增伤'], .2)
        self.assertEqual(b.damage(v, u, 100, '固定'), 84)
        self.assertEqual(b.damage(v, u, 100, '百分比'), 84)
        group.after_turn(b, u, v)
        self.assertEqual((v.hp, u.memory['战意']), (2360, 8))
        self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))
        u.reset_field()
        group.enter(b, u, v)
        self.assertEqual(b.damage(v, u, 100, '固定'), 68)
        self.assertEqual(u.temp['增伤'], .4)

    def test_no_true_damage_if_immune_or_expired_and_cap_is_twenty(self):
        b, u, v = arena(1829)
        u.memory['战意'] = 19
        v.give('免异常', 1)
        group.start(b, u, v)
        self.assertNotIn('烧伤', v.status)
        group.after_turn(b, u, v)
        self.assertEqual((u.memory['战意'], v.hp), (20, 2400))
        next_turn(b)
        b.finish_conditions()
        self.assertNotIn('烧伤', v.status)
        group.after_turn(b, u, v)
        self.assertEqual((u.memory['战意'], v.hp), (20, 2400))


if __name__ == '__main__':
    unittest.main()
