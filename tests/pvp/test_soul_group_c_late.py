"""Focused callback checks and end-to-end rule 5 battles for the late C group."""
import unittest

from pvp import soul_group_c_late as souls
from pvp.engine import Battle
from pvp.state import Cast


def duel(mark, rival=2724, *, bench=(), moves=None):
    # Skip automatic opening hooks, even after central registration.
    uid = souls.MARKS[mark][0]
    left = dict(uid=uid, soul=mark, moves=moves, panel={'hp': 2000})
    b = Battle([left, *bench], [dict(uid=rival, panel={'hp': 2000})],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, mid, first=True, **kw):
    return Cast(u, v, u.skills[mid], first, **kw)


def advance(b):
    b.turn += 1
    for u in map(b.front, (0, 1)):
        u.turn = b.turn
        u.reset_turn()


class LateC(unittest.TestCase):
    def test_1839_start_snapshots_two_independent_conditions(self):
        b, u, v = duel(1839, moves=(10113, 11238, 14389, 20147))
        u.hp = 1000
        v.resist['固定'] = 20
        souls.start(b, u, v)
        self.assertEqual(v.stages['spe'], -3)
        self.assertEqual(b.damage(v, u, 500, '攻击'), 165)
        v.status['流血'] = 4
        self.assertEqual(souls.priority_bonus(b, u, 20147), 1)
        souls.used(b, cast(u, v, 20147, invalid=True))
        self.assertEqual((u.hp, v.hp), (835 + 132, 2000 - 132))
        advance(b)
        souls.start(b, u, v)
        self.assertEqual((v.stages['spe'], u.value('承伤上限')), (-3, 0))
        self.assertEqual(souls.priority_bonus(b, u, 10113), 0)
        souls.used(b, cast(u, v, 10113))
        self.assertEqual(v.hp, 2000 - 132)

    def test_1839_each_gate_can_trigger_alone(self):
        b, u, v = duel(1839)
        v.stages['def'] = -1
        souls.start(b, u, v)
        self.assertEqual((souls.priority_bonus(b, u, 37300), v.stages['spe']), (1, 0))
        advance(b)
        v.stages['def'] = 0
        v.status['中毒'] = 4
        souls.start(b, u, v)
        self.assertEqual((souls.priority_bonus(b, u, 37300), v.stages['spe']), (0, -3))

    def test_1839_uses_status_result_and_caps_shortening_at_one(self):
        b, u, v = duel(1839)
        c = cast(v, u, next(iter(v.skills)))
        u.hp = 500
        souls.opponent_used(b, u, c)
        self.assertEqual((u.hp, v.status), (500, {}))
        u.stages['atk'] = -1
        v.give('免异常', 1)
        souls.opponent_used(b, u, c)
        self.assertEqual(u.hp, 700)
        u.status.update(流血=2, 中毒=3, 睡眠=6)
        souls.opponent_used(b, u, c)
        self.assertEqual((u.hp, u.status), (1100, dict(流血=2, 中毒=2, 睡眠=4)))
        v.effects.clear()
        souls.opponent_used(b, u, c)
        self.assertEqual(set(v.status), {'寄生', '流血'})
        self.assertEqual((u.hp, u.status['睡眠']), (1100, 4))

    def test_1841_reverse_or_bonuses_and_locked_weakness(self):
        b, u, v = duel(1841)
        u.hp, u.stages['spe'] = 500, -2
        u.give('锁弱化', 1)
        souls.start(b, u, v)
        self.assertEqual((u.hp, u.stages['spe'], u.temp['增伤']), (500, -2, 0))
        advance(b)
        souls.start(b, u, v)
        self.assertEqual((u.hp, u.stages['spe'], u.temp['增伤']), (1100, 2, 0))
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
        advance(b)
        souls.start(b, u, v)
        b.purge(u)
        self.assertEqual((u.temp['增伤'], b.damage(v, u, 100, '攻击')), (.5, 75))
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)

    def test_independent_reduction_slots_and_forced_return(self):
        for later in (True, False):
            b, u, v = duel(1841)
            u.give('减伤', 3, .75, later=later)
            old = u.effects['减伤']
            u.temp['增伤'] = .25
            souls.start(b, u, v)
            self.assertIs(u.effects['减伤'], old)
            self.assertEqual(u.temp['增伤'], .75)
            u.reset_field()
            u.entries += 1
            souls.enter(b, u, v)
            self.assertEqual(u.temp['增伤'], .25)

    def test_1845_distinct_first_hit_constructions_and_bench_reset(self):
        b, u, v = duel(1845)
        souls.start(b, u, v)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 60)
        for mid, opts in ((37354, {}), (37354, {}), (28725, dict(first=False)),
                          (28726, dict(hit_muted=True)), (37357, dict(invalid=True)),
                          (37357, dict(missed=True)), (37358, {})):
            souls.used(b, cast(u, v, mid, **opts))
        advance(b)
        souls.start(b, u, v)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 70)
        souls.used(b, cast(u, v, 28725))
        b.pp(u, -2)
        before = u.pp.copy()
        souls.after_turn(b, u, v)
        for mid, move in u.skills.items():
            self.assertEqual(u.pp[mid], before[mid] + int(move.attack))
        advance(b)
        souls.start(b, u, v)
        self.assertAlmostEqual(u.temp['增伤'], .30)
        self.assertEqual(souls.priority_bonus(b, u, 37358), 1)
        self.assertEqual(souls.priority_bonus(b, u, 28725), 0)
        before = u.pp.copy()
        souls.after_turn(b, u, v)
        self.assertEqual(before, u.pp)
        u.reset_field()
        advance(b)
        souls.start(b, u, v)
        self.assertEqual((u.temp['增伤'], b.damage(v, u, 100, '攻击')), (0, 60))

    def test_1847_entry_and_previous_entanglement_only(self):
        b, u, v = duel(1847)
        souls.enter(b, u, v)
        souls.used(b, cast(u, v, 28734))
        self.assertFalse(v.value('星芳之缠'))
        c = cast(u, v, 37375, damage=251)
        souls.used(b, c)
        self.assertEqual(v.hp, 2000)
        self.assertEqual(v.effects['星芳之缠'].stop, 4)
        advance(b)
        souls.used(b, cast(u, v, 37375, damage=251))
        self.assertEqual((v.hp, v.effects['星芳之缠'].stop), (1875, 5))
        b, u, v = duel(1847, 4648)
        souls.enter(b, u, v)
        b.purge(v)
        self.assertTrue(v.value('星芳之缠'))
        v.reset_field()
        self.assertFalse(v.value('星芳之缠'))

    def test_1847_compares_hp_once_and_excludes_equal(self):
        for own, other, damage, healed in ((1000, 900, 50, 0), (1000, 1000, 100, 0),
                                           (999, 1000, 100, 700)):
            b, u, v = duel(1847)
            u.hp, v.hp = own, other
            souls.start(b, u, v)
            self.assertEqual(b.damage(v, u, 100, '攻击'), damage)
            v.hp = 0
            souls.after_turn(b, u, v)
            self.assertEqual(u.hp, own - damage + healed)

    def test_1898_hits_and_pp_checked_at_callback(self):
        for mid, ailment in ((37683, '失明'), (28906, '失神')):
            b, u, v = duel(1898)
            souls.used(b, cast(u, v, mid, invalid=True))
            souls.used(b, cast(u, v, mid, missed=True))
            self.assertEqual(v.status, {})
            souls.used(b, cast(u, v, mid))
            self.assertEqual(set(v.status), {ailment})
            v.give('免异常', 2)
            u.spend_pp(mid)
            souls.used(b, cast(u, v, mid))
            self.assertEqual(set(v.status), {ailment})
            b.pp(u, 1)
            souls.used(b, cast(u, v, mid))
            self.assertEqual(set(v.status), {'睡眠'})

    def test_1898_nonfull_pp_existing_status_and_departed_target(self):
        b, u, v = duel(1898)
        v.status['中毒'] = 5
        u.spend_pp(28906)
        c = cast(u, v, 28906)
        souls.used(b, c)
        self.assertEqual(v.status, {'中毒': 5})
        v.reset_field()
        v.entries += 1
        souls.used(b, c)
        self.assertEqual(v.status, {})

    def test_1898_after_turn_threshold_and_expiry(self):
        for hp, bonus in ((649, 1), (650, 0), (651, 0)):
            b, u, v = duel(1898)
            u.hp = hp
            souls.after_turn(b, u, v)
            self.assertEqual(u.hp, hp + 350)
            self.assertEqual(souls.priority_bonus(b, u, 37683), 0)
            advance(b)
            self.assertEqual(souls.priority_bonus(b, u, 28906), bonus)
            advance(b)
            self.assertEqual(souls.priority_bonus(b, u, 28906), 0)

    def test_ophelia_unique_live_slot_and_local_fifth(self):
        for mark, power in ((1901, 0), (1940, 160)):
            b, u, v = duel(mark, 4706, bench=(4950,))
            original = v.skills[28886]
            ally = b.teams[0][1]
            u.hp = 200
            b.pp(u, -2)
            ally.hp = 0
            souls.enter(b, u, v)
            self.assertEqual((u.hp, u.pp[28886], u.skills[28886].attack), (200, 3, False))
            ally.reserve.hp = 0
            souls.enter(b, u, v)
            fifth = u.skills[28886]
            self.assertEqual((u.hp, u.pp[28886]), (2000, 5))
            self.assertTrue(fifth.fifth and fifth.attack and fifth.special)
            self.assertEqual((fifth.power, fifth.element, fifth.crit), (power, u.element, .0625))
            self.assertIs(v.skills[28886], original)
            self.assertFalse(original.attack)
            self.assertEqual(original.power, 0)
            # The transformed panel, not the cached status move, reaches strike.
            c = b.execute(u, 28886, True)
            self.assertTrue(c.move.attack and c.move.special)
            self.assertEqual(c.damage > 0, mark == 1940)
            self.assertEqual(u.pp[28886], 4)
            self.assertFalse(duel(mark)[1].skills[28886].attack)
            u.hp = 100
            u.reset_field()
            souls.enter(b, u, v)
            self.assertEqual((u.hp, u.pp[28886], u.skills[28886]), (100, 4, fifth))

    def test_ophelia_morning_stars_decay_only_before_after_turn(self):
        for mark, gain in ((1901, 0), (1940, 200)):
            b, u, v = duel(mark, bench=(2724,))
            u.memory['命运晨星'] = 3
            u.hp = 500
            souls.start(b, u, v)
            self.assertAlmostEqual(u.temp['增伤'], .3)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 70)
            souls.turn_end(b, u, v)
            self.assertEqual((u.hp, u.memory['命运晨星']), (430, 2))
            souls.after_turn(b, u, v)
            self.assertEqual(u.hp, 430 + gain)
            advance(b)
            souls.after_turn(b, u, v)
            self.assertEqual(u.hp, 430 + gain)

    def test_old_rules_and_dead_targets_do_not_receive_new_effects(self):
        for mark in souls.MARKS:
            b, u, v = duel(mark)
            b.rules_version = 4
            u.hp = 50
            before = b.snapshot()
            souls.enter(b, u, v)
            souls.start(b, u, v)
            souls.after_turn(b, u, v)
            self.assertEqual(b.snapshot(), before)
            b.rules_version = 5
            v.hp = 0
            before = v.info()
            souls.used(b, cast(u, v, next(iter(u.skills)), damage=100))
            self.assertEqual(v.info(), before)


def live(mark, rival=4636, *, bench=(), other=(), rules=5, side=0, seed=1):
    owner = dict(uid=souls.MARKS[mark][0], soul=mark, panel={'hp': 5000})
    teams = [[owner, *bench], [dict(uid=rival, panel={'hp': 5000}), *other]]
    if side:
        teams.reverse()
    b = Battle(*teams, experimental=True, rules_version=rules, seed=seed, audit=True)
    return b, b.front(side), b.front(1-side)


class LateCBattle(unittest.TestCase):
    def test_1839_multiple_attack_segments_only_drain_once(self):
        b = Battle([dict(uid=4633, moves=(10113, 11238, 14389, 20147))],
                   [dict(uid=4636, panel={'hp': 5000})], experimental=True, rules_version=5, audit=True)
        u, v = b.front(0), b.front(1)
        u.give('必中', 1)
        c = b.execute(u, 11238, True)
        self.assertGreater(c.hits, 1)
        self.assertEqual(v.maxhp - v.hp, c.damage + 165)
        fixed = [x['raw'] for x in b.ledger.report(b)['events'] if x['kind'] == '固定']
        self.assertEqual(fixed, [165])

    def test_1841_fall_clears_only_benefits_and_covers_both_replacements(self):
        for side in (0, 1):
            b, u, v = live(1841, 4647, bench=(4706, 4644), other=(4697,), side=side)
            v.stages.update(atk=2, spe=-1)
            v.give('增伤', 5, .3)
            v.give('不可消', 5, removable=False)
            b.ko(v, u)
            b.resolve_ko()
            self.assertEqual((v.stages['atk'], v.stages['spe']), (0, -1))
            self.assertEqual((v.value('增伤'), v.value('不可消')), (0, 1))
            self.assertNotIn('辛之印记', b.party[side])
            b.step(*(('wait', 'switch:1') if side else ('switch:1', 'wait')))
            ally = b.front(side)
            self.assertEqual((b.turn, ally.value('必暴')), (2, 1))
            attack = b.execute(ally, 37641, True)
            self.assertTrue(attack.crit)
            b.step('switch:2' if not side else 'switch:1', 'switch:1' if not side else 'switch:2')
            self.assertEqual((b.turn, b.front(side).value('必暴')), (3, 1))
            self.assertFalse(b.front(1-side).value('必暴'))
            for turn, expected in ((4, 1), (5, 0)):
                for x in map(b.front, (0, 1)):
                    x.give('停动', 1)
                b.step(*(next(iter(b.actions(s))) for s in (0, 1)))
                self.assertEqual((b.turn, b.front(side).value('必暴')), (turn, expected))

    def test_1841_no_wish_abandonment_and_occupied_slots(self):
        for key in ('不触发遗愿', '主动退场', '消逝'):
            b, u, v = live(1841, 4647, bench=(4706,))
            v.give('增伤', 5, .3)
            (u.memory if key == '消逝' else u.temp)[key] = 1
            b.ko(v, u)
            b.resolve_ko()
            self.assertEqual(v.value('增伤'), .3)
            self.assertNotIn('必暴', b.front(0).effects)
        b, u, v = live(1841, 4647, bench=(4706, 4644))
        one, two = b.teams[0][1:]
        one.give('必暴', 5)
        two.give('必暴', 7, later=True, removable=False)
        v.stages['spe'] = 1
        v.give('锁强化', 5)
        v.give('锁回合', 5)
        b.ko(v, u)
        b.resolve_ko()
        self.assertEqual((v.stages['spe'], v.value('锁回合')), (1, 1))
        self.assertTrue(one.effects['必暴'].removable)
        self.assertEqual((one.effects['必暴'].stop, two.effects['必暴'].stop), (6, 9))

    def test_1845_defensive_extra_action_once_even_if_paralysis_blocked(self):
        for immune in (True, False):
            b, u, v = live(1845)
            v.give('停动', 1)
            if immune:
                v.give('免异常', 1)
            u.status['睡眠'] = 2
            before = u.pp.copy()
            # Their action has already elapsed, so a one-action paralysis
            # is still observable at the next selection.
            b.step(28726, 37321)
            self.assertEqual((u.shield, u.uses[28726], u.pp), (300, 0, before))
            self.assertEqual('麻痹' in v.status, not immune)
            self.assertEqual(u.hp, u.maxhp)

    def test_1845_activated_extra_action_type_cover_and_no_second_skill(self):
        for enemy, raw in ((4648, 600), (4647, 300), (4706, 375)):
            b, u, v = live(1845, enemy)
            u.charges.update(构造I=1, 构造IV=1)
            u.give('停动', 1)
            v.give('停动', 1)
            v.cover = 100
            b.step(28725, next(iter(v.skills)))
            events = b.ledger.report(b)['events']
            attacks = [x for x in events if x['reason'] == '核威强袭']
            self.assertEqual(len(attacks), 1)
            event = attacks[0]
            self.assertEqual((event['phase'], event['raw'], event['cover'], event['loss']),
                             ('行动结束', raw, 100, raw - 100))
            self.assertTrue(event['bonus'])
            self.assertEqual((u.shield, u.uses[28725], u.charges['构造II']), (0, 0, 0))

    def test_1845_first_strikes_unlock_counter_and_departure_resets_it(self):
        b, u, v = live(1845, 4648, bench=(4636,))
        u.give('必中', 4)
        for mid in (37354, 28725):
            v.give('停动', 1)
            b.step(mid, 37381)
        self.assertEqual((u.charges['构造I'], u.charges['构造II'], u.value('德莱赫默激发')), (1, 1, 1))
        before = v.hp
        for x in (u, v):
            x.give('停动', 1)
        b.step(37358, 37381)
        self.assertEqual((before - v.hp, u.uses[37358]), (600, 0))
        b.switch(0, 1, entering=True)
        b.switch(0, 0, entering=True)
        for x in (u, v):
            x.give('停动', 1)
        b.step(37358, 37381)
        self.assertEqual((before - v.hp, u.shield), (600, 300))

    def test_1845_invalid_skill_empty_pp_switch_and_defeat_do_not_trigger(self):
        b, u, v = live(1845, bench=(4636,))
        u.give('技能无效', 1)
        v.give('停动', 1)
        b.step(37354, 37325)
        self.assertEqual((u.uses[37354], u.shield), (1, 0))
        u.temp.update(选择编号=37354, 选择技能=True, 行动开始=1)
        u.pp[37354] = 0
        self.assertIsNone(b.execute(u, 37354, True))
        u.acted = True
        b.action_end(u)
        self.assertFalse(u.shield)
        b.switch(0, 1, entering=True)
        b.switch(0, 0, entering=True)
        u.give('停动', 1)
        b.action_end(u)
        self.assertFalse(u.shield)
        u.temp.update(选择编号=37354, 选择技能=True, 行动开始=1)
        b.ko(u, v)
        b.action_end(u)
        self.assertFalse(u.shield)

    def test_1847_existing_mark_reacts_once_then_switch_clears_it(self):
        b, u, v = live(1847, 4648, other=(4636,))
        u.give('必中', 1)
        c = b.execute(u, 37375, True)
        self.assertGreater(c.damage, 0)
        extra = [x['raw'] for x in b.ledger.report(b)['events'] if x['reason'] == '星芳之缠']
        self.assertEqual(extra, [c.damage // 2])
        b.switch(1, 1, entering=True)
        self.assertFalse(v.value('星芳之缠'))
        self.assertFalse(b.front(1).value('星芳之缠'))

    def test_1847_only_a_preexisting_tangle_reacts_to_the_original_hit(self):
        for rival, marked in ((4636, False), (4648, True)):
            b, owner, target = live(1847, rival)
            owner.give('必中', 1)
            c = b.execute(owner, 37375, True)
            self.assertTrue(target.value('星芳之缠'))
            self.assertTrue(c._tangle_checked)
            souls.tangle_hit(b, target, owner, c)
            extra = [e for e in b.ledger.report(b)['events'] if e['reason'] == '星芳之缠']
            self.assertEqual(len(extra), int(marked))

    def test_pending_tangle_recipient_query_distinguishes_pure_and_dual_fire(self):
        for ally, mid, pure in ((4649, 37388, True), (4622, 37218, False)):
            b, owner, target = live(1847, 4648, bench=(ally,))
            b.switch(0, 1, entering=True)
            attacker = b.front(0)
            attacker.give('必中', 1)
            c = b.execute(attacker, mid, True)
            self.assertGreater(c.damage, 0)
            for _ in range(2):
                souls.tangle_hit(b, target, attacker, c)
            extra = [(e['kind'], e['raw']) for e in b.ledger.report(b)['events']
                     if e['reason'].startswith('星芳之缠')]
            expected = [('百分比', c.damage // 2)]
            if pure:
                expected.append(('真实', c.damage))
            self.assertEqual(extra, expected)
            self.assertEqual(bool(target.value('星芳之缠')), not pure)
            self.assertIsNot(owner, attacker)

    def test_tangle_rejects_unverified_source_stale_extra_or_blocked_attack(self):
        b, owner, target = live(1847, 4648, bench=(4649,))
        b.switch(0, 1, entering=True)
        attacker = b.front(0)
        for opts in (dict(bonus=True), dict(invalid=True), dict(missed=True)):
            c = cast(attacker, target, 37388, damage=200, **opts)
            souls.tangle_hit(b, target, attacker, c)
        c = cast(attacker, target, 37388, damage=200)
        b.rules_version = 4
        souls.tangle_hit(b, target, attacker, c)
        b.rules_version = 5
        original = owner.soul_eid
        owner.soul_eid = 0
        souls.tangle_hit(b, target, attacker, c)
        owner.soul_eid = original
        b.switch(0, 0, entering=True)
        b.switch(0, 1, entering=True)
        souls.tangle_hit(b, target, attacker, c)
        self.assertTrue(target.value('星芳之缠'))
        self.assertEqual(target.hp, target.maxhp)

    def test_1898_hit_and_invalid_attack_or_status_move(self):
        for mid, name in ((37683, '失明'), (28907, '失神')):
            b, u, v = live(1898)
            u.give('必中', 1)
            u.charges['技能无效'] = 1
            self.assertTrue(b.execute(u, mid, True).invalid)
            self.assertFalse(v.status)
            b.execute(u, mid, True)
            self.assertEqual(set(v.status), {name})

    def test_star_reduction_after_resistance_before_cover_and_only_in_front(self):
        for mark in (1901, 1940):
            b, u, v = live(mark, bench=(4647,))
            u.memory['命运晨星'] = 3
            u.cover = 20
            u.resist['固定'] = 25
            self.assertEqual(b.damage(v, u, 200, '固定'), 85)
            self.assertEqual(b.damage(v, u, 101, '百分比'), 70)
            self.assertEqual(b.damage(v, u, 101, '真实'), 101)
            b.switch(0, 1, entering=True)
            self.assertEqual(b.damage(v, u, 100, '百分比'), 100)
            b.switch(0, 0, entering=True)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 70)

    def test_pending_star_control_query_is_pure_and_excludes_other_statuses(self):
        # The engine's actual immunity check is a separate integration step.
        from pvp import soul_group_c
        from pvp.state import CONTROL
        for mark in (1901, 1940):
            b, u, v = live(mark, bench=(4647,))
            self.assertFalse(soul_group_c.blocks_status(b, u, v, '麻痹'))
            u.memory['命运晨星'] = 1
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            for status in (*CONTROL, '狂信'):
                self.assertIs(soul_group_c.blocks_status(b, u, v, status), True)
            for status in ('中毒', '失明', '失神', '凝滞', '流血'):
                self.assertIs(soul_group_c.blocks_status(b, u, v, status), False)
            self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.ledger.report(b)))
            b.switch(0, 1, entering=True)
            self.assertFalse(soul_group_c.blocks_status(b, u, v, '睡眠'))

    def test_1940_crit_support_queries_are_pure_and_commit_once(self):
        from pvp import registry
        b, u, v = live(1940)
        c = cast(u, v, 37641, crit=True)
        before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
        self.assertEqual([registry.damage_bonus(b, c) for _ in range(3)], [.35] * 3)
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.ledger.report(b)))
        u.give('必暴', 1)
        u.give('必中', 1)
        c = b.execute(u, 37641, True)
        self.assertAlmostEqual(c.multiplier, 1.35)
        souls.used(b, c)
        self.assertEqual(u.memory['命运晨星'], 1)
        self.assertTrue(u.value('免控制类异常'))
        self.assertFalse(u.value('固有免控'))
        self.assertEqual(b.damage(v, u, 100, '攻击'), 90)
        self.assertEqual(b.damage(v, u, 100, '百分比'), 90)
        b.end_phase()
        self.assertEqual((u.memory['命运晨星'], b.damage(v, u, 100, '攻击')), (0, 100))
        self.assertFalse(u.value('免控制类异常'))

    def test_1940_decaying_stars_preserve_independent_reduction(self):
        b, u, v = live(1940)
        u.give('必暴', 1)
        u.give('必中', 1)
        u.give('减伤', 3, .6)
        u.give('免控制类异常', 3, later=True)
        original = u.effects['减伤']
        immunity = u.effects['免控制类异常']
        b.execute(u, 37641, True)
        self.assertEqual(u.memory['命运晨星'], 1)
        b.end_phase()
        self.assertIs(u.effects['减伤'], original)
        self.assertIs(u.effects['免控制类异常'], immunity)
        self.assertEqual((immunity.start, immunity.stop, immunity.removable), (2, 5, True))
        self.assertEqual((original.stop, original.value, original.removable), (4, .6, True))

    def test_1940_support_requires_transformation_landed_critical_and_room(self):
        for mark, bench, layers, invalid in ((1901, (), 0, False), (1940, (4644,), 0, False),
                                              (1940, (), 5, False), (1940, (), 0, True)):
            b, u, v = live(mark, bench=bench)
            u.memory['命运晨星'] = layers
            u.give('必暴', 1)
            u.give('必中', 1)
            if invalid:
                v.give('免暴', 1)
            c = b.execute(u, 37641, True)
            self.assertEqual((c.crit, c.invalid), (True, invalid))
            self.assertEqual(u.memory['命运晨星'], layers)
            if not invalid:
                self.assertEqual(c.multiplier, 1)

    def test_ophelia_final_wish_is_versioned_and_uses_battle_rng(self):
        import random
        for mark, bench, layers, purge in ((1901, (), 0, True), (1940, (), 4, True),
                                           (1940, (), 5, False), (1940, (4644,), 0, False)):
            b, u, v = live(mark, bench=bench, seed=17)
            u.memory['命运晨星'] = layers
            v.give('增伤', 5, .5)
            expected, rng = v.pp.copy(), random.Random()
            rng.setstate(b.rng.getstate())
            if purge and mark == 1940:
                expected[rng.choice(tuple(v.skills))] = 0
            b.damage(v, u, u.hp, '真实')
            b.resolve_ko()
            self.assertEqual(bool(v.value('增伤')), not purge)
            self.assertEqual((v.pp, b.rng.getstate()), (expected, rng.getstate()))

    def test_new_events_do_not_run_in_rules_1_to_4(self):
        for rules in range(1, 5):
            b, u, v = live(1845, rules=rules)
            u.give('停动', 1)
            v.give('停动', 1)
            b.step(37354, 37325)
            self.assertFalse(u.shield)
            for mark in (1841, 1901, 1940):
                b, u, v = live(mark, rules=rules)
                u.memory.update(命运晨星=3, 赫星黎明转化=1)
                self.assertEqual(b.damage(v, u, 100, '固定'), 100)
                v.give('增伤', 3, .5)
                b.ko(v, u)
                b.resolve_ko()
                self.assertEqual(v.value('增伤'), .5)


if __name__ == '__main__':
    unittest.main()
