"""Real trial loadouts for the B group's 1194–1652 handlers."""
import unittest
from unittest.mock import patch

from tests.pvp.clause_fixture import clause_battle
from pvp import move_rules, trial_effects, trial_extra_b_late as late
from pvp.catalog import loadout, skill
from pvp.state import Cast
from pvp.terms import references, trigger_tag


def cast(uid, sid, *, hp=1200, opponent=2724, bench=()):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    owner = dict(uid=uid, panel={'hp': hp}, moves=moves)
    foe = dict(uid=opponent, panel={'hp': 1200})
    b = clause_battle([owner], [foe, *bench], experimental=True, audit=True, rules_version=5)
    u = b.front(0)
    move = u.skills[sid]
    return b, Cast(u, b.front(1), move, True, power=move.power)


class TrialExtraBLate(unittest.TestCase):
    def test_reviewed_rows_match_exact_slots_and_stay_out_of_old_plans(self):
        for eid, sid, slot in ((1194, 32668, 2), (1210, 30950, 2), (1235, 26244, 2), (1248, 28603, 3),
                               (1248, 37303, 1), (1280, 31528, 2), (1310, 33950, 2), (1423, 33208, 1),
                               (1491, 33206, 1), (1563, 37355, 1)):
            with self.subTest(sid=sid):
                tag, _, sources = late.CLAUSES[eid]
                self.assertEqual(trigger_tag(eid), tag)
                self.assertEqual(references()['skills'][str(sid)][slot-1], [eid, list(sources[sid])])
                for version in range(1, 5):
                    self.assertFalse(trial_effects.covered(sid, rules_version=version)[slot-1])
        self.assertNotIn(1538, late.CLAUSES)  # Zero declared args, but 37118 carries [0].

    def test_1194_only_successful_reversal_grants_four_active_turns(self):
        for acted in (False, True):
            b, c = cast(3740, 32668)
            u = c.user
            c.target.acted = acted
            self.assertFalse(late.hit(b, c, 1194, (4,)))
            u.stages.update(atk=-2, spe=-1, acc=3)
            u.give('锁弱化', 1)
            self.assertFalse(late.hit(b, c, 1194, (4,)))
            self.assertNotIn('免弱化', u.effects)
            u.turn += 1
            self.assertTrue(late.hit(b, c, 1194, (4,)))
            self.assertEqual([u.stages[k] for k in ('atk', 'spe', 'acc')], [2, 1, 3])
            self.assertEqual(bool(u.value('免弱化')), not acted)
            u.turn += int(acted) + 3
            self.assertFalse(b.change(u, -1))
            u.turn += 1
            self.assertTrue(b.change(u, -1))

    def test_1194_clearing_a_negative_stage_to_zero_does_not_earn_immunity(self):
        b, c = cast(3740, 32668)
        u = c.user
        u.stages.update(atk=-2, spe=1)
        u.give('禁止强化', 1)
        self.assertFalse(late.hit(b, c, 1194, (4,)))
        self.assertEqual(u.stages['atk'], 0)
        self.assertNotIn('免弱化', u.effects)

    def test_1210_compares_current_hp_and_rolls_only_once(self):
        for hp, roll, applied in ((601, .399, True), (600, .4, False),
                                  (599, .799, True), (599, .8, False)):
            b, c = cast(3407, 30950, hp=700)
            c.user.hp, c.target.hp = hp, 600
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertIs(late.hit(b, c, 1210, (40, 0)), applied)
                draw.assert_called_once_with()
            self.assertEqual('麻痹' in c.target.status, applied)

    def test_1235_exact_existing_evasion_marker_with_pp_fallback(self):
        args = (3, 70, 1)
        self.assertEqual(late.CLAUSES[1235][2], {26244: args})
        self.assertEqual(move_rules.params(31086, 1235), args)
        for acted in (False, True):
            for sure, roll in ((False, .699), (False, .70), (True, 0)):
                b, c = cast(4677, 26244)
                u, v = c.user, c.target
                v.acted = acted
                self.assertTrue(late.hit(b, c, 1235, args))
                self.assertEqual(bool(u.value('煞白之影')), not acted)
                u.turn += int(acted)+2
                reply = Cast(v, u, v.skills[12011], False)
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    move_rules.evade(b, reply, sure)
                self.assertEqual(draw.call_count, int(not sure))
                self.assertEqual(reply.missed, not sure and roll < .70)
                self.assertEqual(list(v.pp.values()).count(0), int(not reply.missed))
                u.turn += 1
                self.assertFalse(u.value('煞白之影'))

    def test_1248_checks_target_status_at_this_slot_for_both_move_types(self):
        for uid, sid in ((4600, 28603), (4633, 37303)):
            b, c = cast(uid, sid)
            u, v = c.user, c.target
            u.status['烧伤'] = 2
            self.assertFalse(late.hit(b, c, 1248, (100, 1)))
            self.assertFalse(u.attempts)
            b.inflict(u, v, '烧伤')
            v.charges['免异常'] = 1
            self.assertFalse(late.hit(b, c, 1248, (100, 1)))
            self.assertTrue(late.hit(b, c, 1248, (100, 1)))
            self.assertEqual(set(v.status), {'烧伤', '中毒'})
            self.assertFalse(b.rng.draws)

    def test_1280_current_hp_counts_uses_not_streak_and_caps_at_forty(self):
        b, c = cast(3516, 31528)
        u, v = c.user, c.target
        u.hp, u.streak = 509, 1
        for uses, raw in ((1, 101), (2, 152), (3, 203), (6, 203)):
            u.uses[c.id] = uses
            before = v.hp
            self.assertTrue(late.hit(b, c, 1280, (20, 10, 40)))
            self.assertEqual((before-v.hp, u.uses[c.id]), (raw, uses))
        v.cover = 203
        self.assertFalse(late.hit(b, c, 1280, (20, 10, 40)))
        self.assertEqual(v.cover, 0)
        event = b.ledger.report(b)['events'][-1]
        self.assertEqual((event['kind'], event['raw'], event['loss']), ('百分比', 203, 0))

    def test_1310_successful_steal_grants_only_next_turn_order(self):
        for case in ('empty', 'locked', 'forbidden', 'success', 'purged'):
            b, c = cast(3994, 33950)
            u, v = c.user, c.target
            v.stages['spe'] = 0 if case == 'empty' else 2
            if case == 'locked':
                v.give('锁强化', 1)
            if case == 'forbidden':
                u.give('禁止强化', 1)
            success = case in ('success', 'purged')
            self.assertIs(late.hit(b, c, 1310, (1,)), success)
            self.assertEqual(u.stages['spe'], 2 if success else 0)
            self.assertEqual(v.stages['spe'], 2 if case in ('locked', 'forbidden') else 0)
            self.assertFalse(u.value('必先'))
            u.turn += 1
            self.assertEqual(bool(u.value('必先')), success)
            self.assertEqual(b.priority(u.side, c.id), c.move.priority)
            if case == 'purged':
                self.assertTrue(b.purge(u))
                self.assertFalse(u.value('必先'))
            u.turn += 1
            self.assertFalse(u.value('必先'))

    def test_1423_purge_precedes_fear_and_gates_the_nested_fallback(self):
        for case in ('empty', 'locked', 'purged', 'immune', 'converted'):
            with self.subTest(case=case):
                bench = (dict(uid=4643, resist={'害怕': 1}),) if case == 'converted' else ()
                b, c = cast(3847, 33208, hp=1202, bench=bench)
                u, v = c.user, c.target
                u.hp = 200
                if case != 'empty':
                    v.give('免异常', 2)
                if case == 'locked':
                    v.give('锁回合', 1)
                if case == 'immune':
                    v.charges['免异常'] = 1
                purged = case not in ('empty', 'locked')
                self.assertIs(late.hit(b, c, 1423, (100, 6, 3)), purged)
                self.assertEqual(u.attempts, [('害怕', 1)] if purged else [])
                self.assertEqual('害怕' in v.status, case == 'purged')
                self.assertEqual('星赐' in v.status, case == 'converted')
                self.assertEqual(u.hp, 600 if case in ('immune', 'converted') else 200)

    def test_1491_uses_incoming_matchup_without_changing_state_or_rng(self):
        for opponent, bonus in ((4644, 1), (3740, 0), (2724, 0)):
            b, c = cast(3847, 33206, opponent=opponent)
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            for _ in range(2):
                self.assertEqual(late.priority(b, c.user, c.id, 1491, ()), bonus)
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)

    def test_1563_pays_first_and_doubles_fixed_damage_only_below_cost(self):
        for hp, raw in ((151, 300), (150, 300), (149, 600)):
            b, c = cast(4644, 37355, hp=hp)
            u, v = c.user, c.target
            u.cover, v.resist['固定'], v.cover = 200, 50, 10
            self.assertTrue(late.hit(b, c, 1563, (150, 300, 150)))
            self.assertEqual((u.hp, u.cover), (max(0, hp-150), 200))
            self.assertEqual(v.hp, 1200 - raw//2 + 10)
            report = b.ledger.report(b)
            self.assertEqual([(e['kind'], e['raw']) for e in report['events']],
                             [('消耗', min(hp, 150)), ('固定', raw)])
            self.assertTrue(all(n['residual'] == 0 for n in report['net']))

    def test_1563_blocked_damage_does_not_refund_cost_or_fire_from_zero_hp(self):
        b, c = cast(4644, 37355, hp=149)
        c.target.give('免固定', 1)
        self.assertTrue(late.hit(b, c, 1563, (150, 300, 150)))
        self.assertEqual((c.user.hp, c.target.hp), (0, 1200))
        b.purge(c.target)
        self.assertFalse(late.hit(b, c, 1563, (150, 300, 150)))
        self.assertEqual(c.target.hp, 1200)
