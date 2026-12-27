"""B 组 561～957 的真实学习表、阶段与效果边界。"""
import unittest
from unittest.mock import patch

from tests.pvp.clause_fixture import clause_battle
from pvp import trial_extra_b_middle as clauses
from pvp.catalog import loadout
from pvp.state import CONTROL, WEAK, Cast
from pvp.terms import references, trigger_tag
from pvp.trial_effects import covered


def cast(uid, sid, *, opponent=2724, audit=True):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[0] = sid
    b = clause_battle([dict(uid=uid, moves=moves, panel={'hp': 1200, 'atk': 333})],
               [dict(uid=opponent, panel={'hp': 1600})], experimental=True, audit=audit)
    u, v = b.front(0), b.front(1)
    move = u.skills[sid]
    return b, Cast(u, v, move, True, power=move.power)


def hit(b, c, eid):
    return clauses.hit(b, c, eid, clauses.CLAUSES[eid][2][c.id])


class MiddleClauses(unittest.TestCase):
    def test_exact_rows_and_legacy_isolation(self):
        for eid, (tag, phase, signatures) in clauses.CLAUSES.items():
            self.assertEqual(tag, trigger_tag(eid))
            self.assertEqual(phase, {609: 'prepare', 616: 'priority'}.get(eid, 'hit'))
            for sid, args in signatures.items():
                with self.subTest(sid=sid, eid=eid):
                    slot = references()['skills'][str(sid)].index([eid, list(args)])
                    for version in range(1, 5):
                        self.assertFalse(covered(sid, rules_version=version)[slot])
        for eid in (580, 678, 714, 746, 771, 861, 910):
            self.assertNotIn(eid, clauses.CLAUSES)

    def test_561_first_only_revival_after_opponent_skill_and_before_verdict(self):
        for case in ('later', 'first', 'expired', 'purged', 'blocked'):
            with self.subTest(case=case):
                b, c = cast(4677, 37558)
                u, v = c.user, c.target
                c.first = case != 'later'
                b.set_hp(u, 1, '测试')
                u.give('禁疗', 2, removable=False)
                self.assertIs(hit(b, c, 561), c.first)
                if case == 'expired':
                    u.turn += 1
                if case == 'purged':
                    b.purge(u)
                if case == 'blocked':
                    u.temp['不触发遗愿'] = 1
                v.give('必中', 1)
                reply = b.execute(v, 12011, False)
                self.assertEqual(reply.damage, 1)
                self.assertEqual(u.hp, u.maxhp if case == 'first' else 0)
                report = b.ledger.report(b)
                self.assertEqual(sum(e['kind'] == '复活' for e in report['events']), int(case == 'first'))
                self.assertFalse(any(n['residual'] for n in report['net']))

    def test_593_uses_current_attack_and_percent_mitigation_on_zero_power_move(self):
        b, c = cast(3886, 33403)
        self.assertEqual(c.power, 0)
        c.user.stages['atk'] = 1
        c.target.resist['百分比'] = 20
        self.assertTrue(hit(b, c, 593))
        event = b.ledger.report(b)['events'][-1]
        self.assertEqual((event['kind'], event['raw'], event['loss']), ('百分比', 249, 199))
        c.target.give('免百分比', 1)
        self.assertFalse(hit(b, c, 593))

    def test_609_doubles_only_power_against_fatigue(self):
        b, c = cast(13311, 16688)
        c.target.status['睡眠'] = 2
        self.assertFalse(clauses.prepare(b, c, 609, (7,)))
        self.assertEqual(c.power, 150)
        c.target.status['疲惫'] = 2
        self.assertTrue(clauses.prepare(b, c, 609, (7,)))
        self.assertEqual((c.power, c.multiplier), (300, 1))

    def test_616_strict_priority_without_executing_705(self):
        b, c = cast(3237, 23836)
        for hp, bonus in ((401, 0), (400, 0), (399, 2), (0, 0)):
            c.user.hp = hp
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            for _ in range(2):
                self.assertEqual(clauses.priority(b, c.user, c.id, 616, (3, 2)), bonus)
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)

    def test_640_half_chance_or_guaranteed_against_counter_element(self):
        b, c = cast(4706, 37646)
        with patch.object(b.rng, 'random', side_effect=(.5, .499)) as draw:
            self.assertFalse(hit(b, c, 640))
            self.assertTrue(hit(b, c, 640))
            self.assertEqual(draw.call_count, 2)
        self.assertEqual(c.target.status['疲惫'], c.target.turn+2)
        b, c = cast(4706, 37646, opponent=3886)
        c.target.acted = True
        before = b.rng.getstate()
        self.assertTrue(hit(b, c, 640))
        self.assertEqual(c.target.status['疲惫'], c.target.turn+3)
        self.assertEqual(before, b.rng.getstate())
        c.target.status.clear()
        c.target.give('免异常', 1)
        self.assertFalse(hit(b, c, 640))

    def test_656_one_roll_before_distinct_pp_choices_including_empty_slots(self):
        for uid, sid, chance, n in ((4288, 16400, .45, 1), (4364, 35843, .30, 3)):
            for audit in (False, True):
                b, c = cast(uid, sid, audit=audit)
                ids = list(c.target.pp)
                with patch.object(b.rng, 'random', side_effect=(chance, 0, 0)), \
                     patch.object(b.rng, 'sample', return_value=ids[:n]) as sample:
                    self.assertFalse(hit(b, c, 656))
                    sample.assert_not_called()
                    self.assertTrue(hit(b, c, 656))
                    sample.assert_called_once_with(ids, n)
                    self.assertEqual([k for k, pp in c.target.pp.items() if not pp], ids[:n])
                    self.assertFalse(hit(b, c, 656))
                    self.assertEqual(sample.call_count, 2)

    def test_705_exchanges_absolute_hp_with_caps_bypassing_heal_and_shield(self):
        b, c = cast(3237, 23836)
        u, v = c.user, c.target
        b.set_hp(u, 399, '消耗')
        u.give('禁疗', 1)
        v.shield = 400
        self.assertTrue(hit(b, c, 705))
        self.assertEqual((u.hp, v.hp, v.shield), (1200, 399, 400))
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))
        v.hp = 0
        self.assertFalse(hit(b, c, 705))
        self.assertEqual((u.hp, v.hp), (1200, 0))

    def test_763_positive_stages_only_prevent_the_boost(self):
        b, c = cast(4125, 30753)
        u = c.user
        u.stages['acc'] = 1
        self.assertFalse(hit(b, c, 763))
        u.stages['acc'] = -2
        self.assertTrue(hit(b, c, 763))
        self.assertEqual((u.stages['atk'], u.stages['spe'], u.stages['acc'], u.up), (1, 1, -2, 2))
        b.clear_stages(u)
        u.give('禁止强化', 1)
        self.assertFalse(hit(b, c, 763))

    def test_786_distinct_attempts_do_not_stop_after_first_success_or_retry_immunity(self):
        for uid, sid, n in ((3532, 24507, 2), (3847, 30814, 2), (3577, 31845, 1),
                            (4358, 35812, 1), (4622, 37220, 1), (4677, 37554, 1)):
            with self.subTest(sid=sid):
                b, c = cast(uid, sid)
                self.assertTrue(hit(b, c, 786))
                self.assertEqual(len(c.target.status), n)
                self.assertTrue(set(c.target.status) <= set(CONTROL) | WEAK)
                c.target.give('免异常', 1)
                self.assertFalse(hit(b, c, 786))
                self.assertEqual(len(c.user.attempts), n*2)

    def test_786_reflection_still_allows_the_second_status(self):
        for roll in (.49, .5):
            b, c = cast(3532, 24507)
            c.target.charges['反弹异常'] = 1
            # 841 may resist the returned sleep but cannot send it back twice.
            with patch.object(b.rng, 'sample', return_value=['睡眠', '中毒']), \
                    patch.object(b.rng, 'random', return_value=roll):
                self.assertTrue(hit(b, c, 786))
            self.assertEqual('睡眠' in c.user.status, roll >= .5)
            self.assertEqual(set(c.target.status), {'中毒'})

    def test_808_counts_positive_stats_not_total_levels(self):
        b, c = cast(3407, 30952)
        c.user.stages['spe'] = -2
        self.assertFalse(hit(b, c, 808))
        c.user.stages.update(atk=6, acc=1)
        c.target.resist['固定'] = 25
        self.assertTrue(hit(b, c, 808))
        self.assertEqual(c.target.hp, 1600-120)
        c.target.cover = 120
        self.assertFalse(hit(b, c, 808))
        self.assertEqual(c.target.cover, 0)

    def test_831_uses_own_maximum_hp_for_both_signatures(self):
        for uid, sid, amount in ((3896, 33460, 360), (4186, 38147, 240)):
            b, c = cast(uid, sid)
            c.user.hp = 1
            self.assertTrue(hit(b, c, 831))
            self.assertEqual(c.target.hp, 1600-amount)
            c.target.resist['百分比'] = 100
            self.assertFalse(hit(b, c, 831))

    def test_957_extra_boost_depends_on_fatigue_not_on_successful_debuff(self):
        for immune in (False, True):
            for tired in (False, True):
                b, c = cast(4706, 37643)
                if immune:
                    c.target.give('免弱化', 1)
                if tired:
                    c.target.status['疲惫'] = 2
                self.assertEqual(hit(b, c, 957), tired or not immune)
                self.assertEqual(set(c.target.stages.values()), {0 if immune else -1})
                self.assertEqual(set(c.user.stages.values()), {1 if tired else 0})
