"""Isolated group C branches with real units, clocks, damage and healing."""
import unittest

from pvp import attack_rules, soul_group_c_early as souls
from pvp.engine import Battle
from pvp.state import Cast


def pair(mark, *, reserve=False):
    # Leave the opening callbacks to each test even after central registration.
    uid = souls.MARKS[mark][0]
    team = [dict(uid=uid, soul=mark, panel={'hp': 3000})]
    if reserve:
        team.append(2724)
    b = Battle(team, [dict(uid=4502, panel={'hp': 3000}), 2724],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, mid, **fields):
    return Cast(u, v, u.skills[mid], True, **fields)


def advance(b, turn):
    b.turn = turn
    for team in b.teams:
        for p in team:
            p.turn = turn
            p.reset_turn()


class GroupCLight(unittest.TestCase):
    def test_both_forms_heal_by_slot_category_then_spend_only_on_an_attack(self):
        for mark in (1588, 2080):
            with self.subTest(mark=mark):
                b, u, v = pair(mark)
                souls.enter(b, u, v)
                u.hp = 100
                for fields in ({'missed': True}, {'invalid': True}):
                    souls.opponent_used(b, u, cast(v, u, 36571, **fields))
                self.assertEqual(u.hp, 100)
                # 迹 carries three status skills plus one physical and one special.
                souls.opponent_used(b, u, cast(v, u, 28295))
                self.assertEqual(u.hp, 340)
                self.assertEqual(u.charges['群辉加护'], 1)
                u.give('受疗降低', 1, 50)
                souls.opponent_used(b, u, cast(v, u, 36572, damage=0))
                self.assertEqual(u.hp, 580)
                self.assertFalse(u.charges['群辉加护'])
                self.assertFalse(v.value('禁换') or v.value('失先'))
                souls.opponent_used(b, u, cast(v, u, 36571))
                self.assertEqual(u.hp, 580)
                advance(b, 2)
                self.assertEqual(b.priority(1, 36572), 0)
                self.assertNotIn('switch:1', b.actions(1))
                self.assertTrue(b.purge(v))
                self.assertIn('switch:1', b.actions(1))
                self.assertEqual(b.priority(1, 36572), 0)
                advance(b, 3)
                self.assertEqual(b.priority(1, 36572), 3)

    def test_only_advanced_form_has_flowers_damage_and_cap_per_distinct_ally(self):
        for mark in (1588, 2080):
            with self.subTest(mark=mark):
                b, u, v = pair(mark, reserve=True)
                b.teams[0][1].entries = 3
                souls.enter(b, u, v)
                v.cover = 2
                souls.used(b, cast(u, v, 27949))
                souls.opponent_used(b, u, cast(v, u, 28295))
                self.assertEqual(v.hp, 3000)
                self.assertEqual(v.cover, 0 if mark == 2080 else 2)
                self.assertEqual(u.temp['增伤'], .2 if mark == 2080 else 0)
                advance(b, 2)
                souls.start(b, u, v)
                souls.used(b, cast(u, v, 35842))
                if mark == 2080:
                    self.assertEqual((u.hp, v.hp), (2998, 2999))
                    self.assertEqual(u.temp['增伤'], .2)
                    self.assertTrue(all(n['residual'] == 0 for n in b.ledger.report(b)['net']))
                else:
                    self.assertEqual((u.hp, v.hp), (3000, 3000))

    def test_old_cast_cannot_consume_a_new_guard_or_heal_a_fallen_owner(self):
        b, u, v = pair(2080)
        souls.enter(b, u, v)
        u.hp = 0
        souls.opponent_used(b, u, cast(v, u, 36571))
        self.assertEqual(u.hp, 0)
        u.hp = 100
        c = cast(v, u, 36571)
        v.entries += 1
        souls.opponent_used(b, u, c)
        self.assertEqual((u.hp, u.charges['群辉加护']), (100, 1))


class GroupCFieldAndStages(unittest.TestCase):
    def test_odd_pool_five_turns_unpurgeable_and_switch_resets(self):
        b, u, v = pair(1601)
        souls.enter(b, u, v)
        self.assertFalse(b.purge(u))
        u.hp = 100
        advance(b, 5)
        self.assertTrue(u.value('必中'))
        c = cast(u, v, 35911)
        souls.prepare(b, c)
        self.assertEqual(c.multiplier, 1)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 400)
        advance(b, 6)
        self.assertFalse(u.value('必中'))
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 400)
        souls.enter(b, u, v)
        u.reset_field()
        self.assertFalse(u.value('星璨舞台'))

    def test_between_turn_replacement_uses_incoming_even_turn_and_stage_is_extra(self):
        b, u, v = pair(1601)
        u.turn = 2
        souls.enter(b, u, v)
        self.assertFalse(u.value('必中'))
        for fields in ({'invalid': True}, {'missed': True}, {}):
            c = cast(u, v, 35911, multiplier=2, **fields)
            souls.prepare(b, c)
            self.assertAlmostEqual(c.multiplier, 2 if fields else 4.6)
        u.hp = 10
        u.pp[27982] = u.pp[35916] = 0
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.pp[27982], u.pp[35916]), (10, 1, 1))
        advance(b, 7)
        souls.finish(b, u, v)
        self.assertEqual(u.pp[27982], 1)

    def test_trace_ignores_only_positive_defense_on_each_entry_turn(self):
        b, u, v = pair(1716)
        for turn, stage in ((1, 3), (3, -2)):
            advance(b, turn)
            souls.enter(b, u, v)
            v.stages['spd'] = stage
            c = cast(u, v, 36572)
            defense = attack_rules.stats(c, 'spa', 'spd')[1]
            self.assertEqual(defense, v.stat('spd', ignore_boost=True))
            self.assertEqual(v.stages['spd'], stage)
            self.assertFalse(b.purge(u))
            advance(b, turn + 1)
            self.assertEqual(attack_rules.stats(c, 'spa', 'spd')[1], v.stat('spd'))

    def test_zhao_priority_snapshots_the_opening_and_immunity_is_not_permanent(self):
        b, u, v = pair(1638)
        souls.enter(b, u, v)
        self.assertFalse(b.inflict(v, u, '烧伤'))
        souls.start(b, u, v)
        u.stages['spe'] = 2
        self.assertEqual(souls.priority_bonus(b, u, 36127), 0)
        advance(b, 2)
        self.assertTrue(b.inflict(v, u, '烧伤'))
        souls.start(b, u, v)
        b.cleanse(u)
        b.clear_stages(u)
        self.assertEqual(souls.priority_bonus(b, u, 28088), 2)
        self.assertEqual(souls.priority_bonus(b, u, 36127), 2)
        self.assertEqual(souls.priority_bonus(b, u, -1), 0)
        advance(b, 3)
        souls.start(b, u, v)
        self.assertEqual(souls.priority_bonus(b, u, 36127), 0)

    def test_zhao_transfers_only_lost_stages_and_immunity_starts_at_turn_end(self):
        b, u, v = pair(1638)
        before = b.rng.getstate()
        souls.used(b, cast(u, v, 36127, missed=True))
        self.assertEqual(b.rng.getstate(), before)
        souls.used(b, cast(u, v, 28088))
        self.assertEqual(v.down, 3)
        self.assertEqual(u.stages, {k: -n for k, n in v.stages.items()})
        self.assertEqual(u.memory['龙胆'], 1)
        self.assertFalse(b.immune(u, '异常'))
        souls.turn_end(b, u, v)
        for t in (2, 3, 4):
            advance(b, t)
            self.assertEqual(b.immune(u, '异常'), t != 4)
        souls.enter(b, u, v)
        self.assertEqual(u.memory['龙胆'], 0)

    def test_zhao_failure_checks_current_drops_at_finish_and_modifiers_accumulate(self):
        b, u, v = pair(1638)
        u.hp = 500
        u.stages.update(spe=-1, acc=-2)
        v.give('免弱化', 1)
        b.inflict(v, u, '烧伤')
        souls.used(b, cast(u, v, 36127))
        self.assertEqual((u.hp, v.hp), (1250, 2190))
        self.assertEqual(v.down, 0)
        u.stages['spe'] = -3
        souls.finish(b, u, v)
        self.assertEqual((u.stages['spe'], u.stages['acc']), (3, 2))
        advance(b, 2)
        v.stages['atk'] = -6
        souls.used(b, cast(u, v, 36127))
        self.assertEqual(v.down, 6)
        self.assertEqual((u.stages['atk'], u.up), (0, 5))


class GroupCGhosts(unittest.TestCase):
    def test_only_effective_attached_status_converts_and_bypasses_reflection(self):
        b, u, v = pair(2085)
        v.status = {'烧伤': 4, '异常免疫': 4}
        souls.enter(b, u, v)
        c = cast(u, v, 38382)
        souls.prepare(b, c)
        self.assertEqual(c.ignore_reduction, 0)
        v.give('弹控', 4)
        v.status.update(星赐=2, 雷解=3)
        souls.enter(b, u, v)
        self.assertEqual(v.status, {'烧伤': 4, '异常免疫': 4, '诅咒': 5})
        self.assertFalse(u.status)
        b.cleanse(v)
        souls.prepare(b, c)
        self.assertEqual(c.ignore_reduction, 1)
        v.give('减伤', 1, .7)
        self.assertEqual(b.damage(u, v, 100, '攻击', cast=c), 100)

    def test_incoming_damage_strict_thresholds_overlap_and_expire(self):
        for n in (0, 200, 201, 299, 300):
            with self.subTest(damage=n):
                b, u, v = pair(2085)
                souls.opponent_used(b, u, cast(v, u, 28295))
                self.assertFalse(u.effects)
                souls.opponent_used(b, u, cast(v, u, 36571, damage=n))
                advance(b, 2)
                c = cast(u, v, 38382)
                souls.prepare(b, c)
                self.assertEqual(c.multiplier, 2 if n < 300 else 1)
                self.assertEqual(b.damage(v, u, 50, '攻击'), 0 if n > 200 else 50)
                self.assertEqual(b.damage(v, u, 50, '固定'), 50)
                advance(b, 3)
                self.assertFalse(u.value('鬼祰·魑') or u.value('免攻击'))

    def test_outgoing_pierces_caps_strictly_above_two_hundred(self):
        b, u, v = pair(2085)
        v.give('承伤上限', 5, 10)
        for n, expected in ((200, 10), (201, 80)):
            souls.used(b, cast(u, v, 38382, damage=n))
            self.assertEqual(b.damage(u, v, 80, '攻击'), expected)
        advance(b, 3)
        self.assertEqual(b.damage(u, v, 80, '攻击'), 10)


class GroupCSeals(unittest.TestCase):
    def test_next_switch_ban_does_not_cancel_or_shorten_an_existing_ban(self):
        b, u, v = pair(1678)
        v.give('禁换', 3)
        u.charges['永昌玺'] = 6
        souls.start(b, u, v)
        self.assertNotIn('switch:1', b.actions(1))
        advance(b, 3)
        self.assertNotIn('switch:1', b.actions(1))
        advance(b, 4)
        self.assertIn('switch:1', b.actions(1))

    def test_first_entry_only_submission_and_snapshot_not_current_count(self):
        b, u, v = pair(1678)
        souls.enter(b, u, v)
        self.assertIn('臣服', v.status)
        souls.start(b, u, v)
        self.assertEqual(u.temp['增伤'], .22)
        souls.used(b, cast(u, v, 28211))
        self.assertEqual(v.hp, 3000)
        souls.used(b, cast(u, v, 36386))
        self.assertEqual(v.hp, 2926)
        u.hp = 100
        u.pp[36392], u.pp[36391] = 0, 2
        souls.finish(b, u, v)
        self.assertEqual((u.charges['永昌玺'], u.hp, u.pp[36392]), (3, 100, 0))
        advance(b, 2)
        souls.start(b, u, v)
        v.temp['使用技能'] = 1
        souls.finish(b, u, v)
        self.assertEqual((u.charges['永昌玺'], u.hp, u.pp[36392], u.pp[36391]), (2, 321, 1, 2))
        u.entries += 1
        souls.enter(b, u, v)
        self.assertNotIn('臣服', v.status)

    def test_six_seals_grant_once_per_stay_and_end_on_sixth_turn(self):
        b, u, v = pair(1678)
        u.charges['永昌玺'] = 6
        souls.start(b, u, v)
        self.assertTrue(u.value('必中'))
        self.assertIn('switch:1', b.actions(1))
        c = cast(u, v, 36386)
        self.assertTrue(u.value('必暴'))
        souls.used(b, c)
        self.assertEqual(v.hp, 3000 - 6 * 37 - 221)
        advance(b, 2)
        self.assertNotIn('switch:1', b.actions(1))
        souls.start(b, u, v)
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 3000)
        advance(b, 6)
        souls.after_turn(b, u, v)
        self.assertEqual((u.hp, sum(u.pp.values())), (1, 0))
        advance(b, 7)
        souls.start(b, u, v)
        self.assertTrue(u.value('禁换'))
        self.assertFalse(u.value('君临天下'))
        self.assertFalse(u.value('必暴'))
        self.assertFalse(u.value('必中'))
        self.assertTrue(all(n['residual'] == 0 for n in b.ledger.report(b)['net']))

    def test_six_seals_do_not_make_custom_status_moves_sure_hit(self):
        b = Battle([dict(uid=4468, moves=(28206, 28211, 28212, 36391))],
                   [2724], experimental=True, rules_version=4)
        b.rules_version = 5
        u, v = b.front(0), b.front(1)
        self.assertFalse(u.skills[28206].sure)
        u.charges['永昌玺'] = 6
        souls.start(b, u, v)
        self.assertTrue(u.value('君临天下'))
        self.assertFalse(u.value('必中'))

    def test_verdict_clears_only_on_actual_defeat(self):
        b, u, v = pair(1678)
        souls.enter(b, u, v)
        c = cast(u, v, 36386)
        souls.verdict(b, c, True)
        self.assertEqual(u.charges['永昌玺'], 2)
        v.hp = 0
        souls.verdict(b, c, False)
        self.assertEqual(u.charges['永昌玺'], 2)
        souls.verdict(b, c, True)
        self.assertEqual(u.charges['永昌玺'], 0)
