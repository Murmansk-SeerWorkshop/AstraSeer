"""Special trial marks. Exercise the hooks independently of central registration."""
import unittest
from unittest.mock import patch

from pvp import Battle, soul_group_a_special as special
from pvp.soul_terms import _verified
from pvp.state import Cast


def duel(uid, *, seed=1):
    # Keep the opening independent of the rule-5 hooks. For 841 use a legal
    # set without 神暮 so 2190 cannot override the base 50% in this fixture.
    spec = dict(uid=uid, panel={'hp': 1000})
    if uid == 3532:
        spec['moves'] = [10127, 25916, 25915, 31615, 31616]
    b = Battle([spec, 2724, 3586], [3389, 2724], seed=seed,
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def advance(b):
    b.turn += 1
    for side in b.order:
        p = b.front(side)
        p.turn = b.turn
        p.reset_turn()


class Binding(unittest.TestCase):
    def test_actual_forms_and_parameters(self):
        self.assertEqual(set(special.MARKS), {707, 841})
        for sid, (uid, eid, args, active, missing) in special.MARKS.items():
            with self.subTest(sid=sid):
                _, u, _ = duel(uid)
                self.assertEqual((u.soul, u.soul_eid), (sid, eid))
                self.assertEqual(_verified(sid, eid, args), args)
                self.assertTrue(active and missing)

    def test_old_rules_and_unrelated_units_are_inert(self):
        for uid in (3389, 3532):
            for attr, value in (('soul', 128), ('soul_eid', 349), ('uid', 2724),
                                ('trial_only', False), ('bench', True), ('experimental', False),
                                *(('rules_version', n) for n in range(1, 5))):
                with self.subTest(uid=uid, attr=attr, value=value):
                    b, u, v = duel(uid)
                    if attr == 'bench':
                        b.index[0] = 1
                    elif attr in ('rules_version', 'experimental'):
                        setattr(b, attr, value)
                    else:
                        setattr(u, attr, value)
                    before = b.snapshot(), b.rng.getstate()
                    special.enter(b, u, v)
                    self.assertIs(special.reflect_status(b, u, v, '麻痹'), False)
                    special.finish(b, u, v)
                    self.assertEqual((b.snapshot(), b.rng.getstate()), before)
                    u.hp, u.out = 0, uid == 3389
                    with patch.object(b, 'grant_successor_boost', create=True) as grant:
                        special.opponent_action_end(b, u, v)
                        special.defeated(b, u, v)
                        grant.assert_not_called()
                    self.assertEqual(u.hp, 0)
                    self.assertFalse(v.effects or v.charges)
                    self.assertFalse(b.ledger.report(b)['rules'])


class Successor(unittest.TestCase):
    def test_real_retirement_pending_and_two_uses_on_either_kind_of_successor(self):
        for slot, moves in ((1, (25915, 31615, 31615)), (2, (26056, 31894, 31894))):
            with self.subTest(slot=slot):
                def make_battle():
                    return Battle([dict(uid=3389, panel={'hp': 1, 'spe': 1}), 3532, 3586],
                                  [dict(uid=3389, panel={'hp': 3000, 'spe': 999})],
                                  seed=1, experimental=True, rules_version=5, audit=True)

                b, control = make_battle(), make_battle()
                for match in (b, control):
                    match.step(25534, 30854)
                    self.assertEqual(match.pending, (0,))
                    self.assertTrue(match.front(0).out)
                    self.assertEqual(match.party[0]['后继技能强化'], 2)
                    self.assertFalse(match.front(1).value('降先制'))
                    match.step(f'switch:{slot}', 'wait')
                    self.assertEqual(match.front(1).value('降先制'), 2)
                    self.assertEqual(match.front(1).value('输出降低'), .5)
                u, plain = b.front(0), control.front(0)
                self.assertEqual(u.trial_only, slot == 1)
                plain.charges.pop('后继技能强化')
                for index, mid in enumerate(moves):
                    delta = b.priority(0, mid) - control.priority(0, mid)
                    self.assertEqual(delta, 2 if index < 2 else 0)
                    boosted = b.execute(u, mid, True)
                    original = control.execute(plain, mid, True)
                    self.assertEqual(boosted.multiplier, original.multiplier*(2 if index == 1 else 1))
                    self.assertEqual(u.charges['后继技能强化'], max(1-index, 0))

    def test_707_final_death_grant_and_two_delayed_turns(self):
        b, u, v = duel(3389)
        u.hp, u.out = 0, True  # Already retired, still occupying the front.
        with patch.object(b, 'grant_successor_boost', create=True, return_value=True) as grant:
            special.defeated(b, u, v)
            grant.assert_called_once_with(u, 2, 2, 2)
        self.assertFalse(v.value('降先制') or v.value('输出降低'))
        # A decision to replace does not use up either turn of the penalty.
        b.switch(0, 1, replacement=True)
        for turn in (2, 3, 4):
            advance(b)
            for mid in (30852, 25534):
                self.assertEqual(b.priority(1, mid), v.skills[mid].priority - (2 if turn < 4 else 0))
            move = v.skills[30852]
            c = Cast(v, b.front(0), move, True, power=move.power, checked_crit=True)
            b.strike(c)
            self.assertEqual(c.multiplier, .5 if turn < 4 else 1)

    def test_707_does_not_depend_on_grant_success_or_retarget_dead_foe(self):
        for dead in (True, False):
            b, u, v = duel(3389)
            u.hp, u.out = 0, True
            if dead:
                v.hp = 0
            with patch.object(b, 'grant_successor_boost', create=True, return_value=False) as grant:
                special.defeated(b, u, v)
                grant.assert_called_once_with(u, 2, 2, 2)
            self.assertEqual(set(v.effects), set() if dead else {'降先制', '输出降低'})
            self.assertFalse(b.teams[1][1].effects)

    def test_707_no_grant_for_live_reserve_suppressed_or_vanished(self):
        for case in ('存活', '未判定', '副位', '消逝', '不触发遗愿'):
            with self.subTest(case=case):
                b, u, v = duel(3389)
                if case != '存活':
                    u.hp = 0
                u.out = case not in ('存活', '未判定')
                if case == '副位':
                    u.reserve = u._body('副位')
                elif case == '消逝':
                    u.memory[case] = 1
                elif case == '不触发遗愿':
                    u.temp[case] = 1
                with patch.object(b, 'grant_successor_boost', create=True) as grant:
                    special.defeated(b, u, v)
                    grant.assert_not_called()
                self.assertFalse(v.effects)


class Titan(unittest.TestCase):
    def test_equipped_shenmu_reflects_without_spending_pp_or_drawing(self):
        for version in range(1, 6):
            with self.subTest(version=version):
                b = Battle([3532], [3389], experimental=True, rules_version=version,
                           seed=2, audit=True)
                u, v = b.front(0), b.front(1)
                self.assertIn(38064, u.skills)
                u.pp[38064] = 0
                before = b.rng.getstate()
                result = b.inflict(v, u, '麻痹', 2)
                self.assertEqual(result, version < 5)
                self.assertEqual('麻痹' in v.status, version == 5)
                self.assertEqual('麻痹' in u.status, version < 5)
                self.assertEqual(b.rng.getstate(), before)
                self.assertEqual(u.pp[38064], 0)
                b.end_phase()
                self.assertFalse(v.down)

    def test_shenmu_does_not_rebounce_or_bypass_prior_reflection(self):
        b = Battle([3532], [3532], experimental=True, rules_version=5, audit=True, seed=2)
        u, v = b.front(0), b.front(1)
        before = b.rng.getstate()
        u.charges['反弹异常'] = 1
        self.assertFalse(b.inflict(v, u, '睡眠'))
        self.assertFalse(u.charges['反弹异常'])
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertEqual((u.status, v.status), ({}, {}))
        self.assertEqual(b.rng.getstate(), before)
        rolls = [r for r in b.ledger.report(b)['rules'] if r['name'] == '试验·魂印·堕落泰坦反弹异常']
        self.assertEqual(len(rolls), 3)

    def test_without_shenmu_a_real_failed_roll_weakens_only_at_battle_end(self):
        b = Battle([dict(uid=3532, moves=[10127, 25916, 25915, 31615, 31616])],
                   [3389], experimental=True, rules_version=5, seed=2, audit=True)
        u, v = b.front(0), b.front(1)
        self.assertTrue(b.inflict(v, u, '麻痹', 2))
        self.assertEqual((len(b.rng.draws), v.down), (1, 0))
        b.end_phase()
        self.assertEqual(v.down, 6)

    def test_841_each_of_first_two_turns_resets_only_hp_and_counters(self):
        b, u, v = duel(3532)
        special.enter(b, u, v)
        self.assertFalse(b.purge(u))
        b.limit_hp(u, 701)
        u.give('禁疗', 3)
        u.give('受疗降低', 3, 100)
        u.status['烧伤'] = 9
        u.stages['atk'] = -1
        u.pp[25915] = 0
        for turn in (1, 2, 3):
            b.set_hp(u, 0, '归零')
            v.give('必中', 2)
            v.give('免固定', 5, removable=False)
            v.stages.update(atk=2, spa=-2)
            v.charges.clear()
            special.opponent_action_end(b, u, v)
            self.assertEqual(u.hp, 701 if turn <= 2 else 0)
            self.assertEqual((u.pp[25915], u.status, u.stages['atk']), (0, {'烧伤': 9}, -1))
            self.assertEqual(v.charges['封攻'], int(turn <= 2))
            self.assertEqual(v.stages['atk'], 0 if turn <= 2 else 2)
            self.assertEqual(v.stages['spa'], -2)
            self.assertEqual(bool(v.value('必中')), turn == 3)
            self.assertTrue(v.value('免固定'))
            advance(b)
        report = b.ledger.report(b)
        self.assertTrue(all(row['residual'] == 0 for row in report['net']))
        self.assertEqual(sum(row['kind'] == '重置' for row in report['events']), 2)

    def test_841_respects_locks_and_status_moves_do_not_spend_attack_block(self):
        b, u, v = duel(3532)
        special.enter(b, u, v)
        v.give('锁回合', 1)
        v.give('锁强化', 1)
        v.stages['def'] = 3
        v.charges['封攻'] = 2
        u.hp = 0
        special.opponent_action_end(b, u, v)
        self.assertEqual(v.stages['def'], 3)
        self.assertTrue(v.value('锁回合'))
        self.assertEqual(v.charges['封攻'], 2)
        b.execute(v, 25534, True)
        self.assertEqual(v.charges['封攻'], 2)
        self.assertTrue(b.execute(v, 30852, True).invalid)
        self.assertEqual(v.charges['封攻'], 1)

    def test_841_first_entry_replacement_clock_and_switch_reset(self):
        b = Battle([3389, 3532], [3389], experimental=True, rules_version=4)
        b.switch(0, 1, replacement=True)
        b.rules_version = 5
        u, v = b.front(0), b.front(1)
        self.assertEqual(u.turn, b.turn+1)
        special.enter(b, u, v)
        for _ in range(2):
            advance(b)
            u.hp = 0
            special.opponent_action_end(b, u, v)
            self.assertEqual(u.hp, u.maxhp)
        b.switch(0, 0)
        b.switch(0, 1)
        special.enter(b, u, v)
        u.hp = 0
        special.opponent_action_end(b, u, v)
        self.assertEqual(u.hp, 0)

    def test_841_no_reset_if_alive_already_out_or_suppressed(self):
        for case in ('存活', '退场', '消逝', '不触发遗愿', '主动退场'):
            with self.subTest(case=case):
                b, u, v = duel(3532)
                special.enter(b, u, v)
                u.hp = int(case == '存活')
                if case == '退场':
                    u.out = True
                elif case == '消逝':
                    u.memory[case] = 1
                elif case in ('不触发遗愿', '主动退场'):
                    u.temp[case] = 1
                before = b.snapshot()
                special.opponent_action_end(b, u, v)
                self.assertEqual(b.snapshot(), before)

    def test_841_may_reset_without_hitting_a_dead_foe(self):
        b, u, v = duel(3532)
        special.enter(b, u, v)
        v.stages['atk'] = 1
        u.hp = v.hp = 0
        special.opponent_action_end(b, u, v)
        self.assertEqual((u.hp, v.hp, v.stages['atk'], v.charges['封攻']), (u.maxhp, 0, 1, 0))

    def test_841_exact_half_roll_one_attempt_no_recursive_reflection(self):
        b, u, v = duel(3532)
        # The status branch is permanent and needs no first-entry marker.
        with patch.object(b.rng, 'random', side_effect=[.4999, .5]) as draw, \
                patch.object(b, 'inflict') as inflict:
            self.assertIs(special.reflect_status(b, u, v, '麻痹'), True)
            special.finish(b, u, v)
            self.assertFalse(v.down)
            self.assertIs(special.reflect_status(b, u, v, '中毒'), False)
            inflict.assert_not_called()
            self.assertEqual(draw.call_count, 2)
        self.assertFalse(v.down)
        special.finish(b, u, v)
        self.assertEqual(list(v.stages.values()), [-1]*6)

    def test_841_no_roll_for_self_stale_opponent_or_dead_owner(self):
        b, u, v = duel(3532)
        before = b.rng.getstate()
        for wrong in (u, b.teams[1][1]):
            self.assertFalse(special.reflect_status(b, u, wrong, '中毒'))
        u.hp = 0
        self.assertFalse(special.reflect_status(b, u, v, '中毒'))
        self.assertEqual(b.rng.getstate(), before)
        u.hp = 1
        special.finish(b, u, v)
        self.assertEqual(v.down, 0)

    def test_841_failures_coalesce_and_success_does_not_erase_failure(self):
        b, u, v = duel(3532)
        with patch.object(b, 'chance', side_effect=(False, False, True)):
            for name in ('麻痹', '疲惫', '害怕'):
                special.reflect_status(b, u, v, name)
        b.purge(u)
        u.reset_turn()  # Opening / replacement before the same turn's start.
        special.finish(b, u, v)
        special.finish(b, u, v)
        self.assertEqual(list(v.stages.values()), [-1]*6)

    def test_841_no_delayed_penalty_after_interruption_switch_or_immunity(self):
        for case in ('中断', '离场', '免弱化', '阵亡'):
            with self.subTest(case=case):
                b, u, v = duel(3532, seed=2)
                self.assertFalse(special.reflect_status(b, u, v, '害怕'))
                if case == '中断':
                    advance(b)
                elif case == '离场':
                    b.switch(0, 1)
                    b.switch(0, 0)
                elif case == '免弱化':
                    v.give('免弱化', 1)
                else:
                    v.hp = 0
                special.finish(b, u, v)
                self.assertFalse(v.down)
                v.hp = v.maxhp
                v.effects.clear()
                special.finish(b, u, v)
                self.assertFalse(v.down)
