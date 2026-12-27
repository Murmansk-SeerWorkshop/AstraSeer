"""Real rule-5 G bindings and edge cases for EID 2057 onward."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_extra_g as extra
from pvp.catalog import loadout
from pvp.state import Cast
from pvp.terms import references, skill_args, trigger_tag
from tests.pvp.test_trial_extra_a import fixture


def hit(b, c, eid, size):
    return extra.hit(b, c, eid, skill_args(c.id, eid, size))


def isolated_battle(left, right, **options):
    # This branch predates clause_fixture. Start without rule-5 entry grants
    # for direct callbacks only. Joint tests below use real rule-5 openings.
    b = Battle(left, right, experimental=True, rules_version=4, **options)
    b.rules_version = 5
    return b


class GContract(unittest.TestCase):
    def test_only_reviewed_integer_combinations(self):
        signatures = set()
        for module in extra._MODULES:
            for eid, (tag, stages, skills) in module.CLAUSES.items():
                self.assertEqual(extra.TAGS[eid], trigger_tag(eid))
                self.assertEqual(extra.TAGS[eid], tag)
                phases = (stages,) if isinstance(stages, str) else stages
                self.assertTrue(phases and len(set(phases)) == len(phases))
                for phase in phases:
                    self.assertTrue(callable(getattr(extra, phase)))
                    self.assertTrue(callable(getattr(module, phase)))
                for sid, args in skills.items():
                    self.assertEqual(args, skill_args(sid, eid, len(args)))
                    self.assertEqual(extra.compile_clause(sid, eid, args), stages)
                    self.assertIsNone(extra.compile_clause(sid, eid, args + (0,)))
                    self.assertIsNone(extra.compile_clause(sid, eid, list(args)))
                    if args:
                        self.assertIsNone(extra.compile_clause(sid, eid, (float(args[0]), *args[1:])))
                    self.assertNotIn((sid, eid), signatures)
                    signatures.add((sid, eid))
        self.assertEqual((len(signatures), len(extra.TAGS), len({sid for sid, _ in signatures})),
                         (66, 55, 59))
        self.assertTrue({1078, 1277, 1367, 1952, 2240, 2336}.isdisjoint(extra.TAGS))
        for key, terms in references()['skills'].items():
            for eid, args in terms:
                sid = int(key)
                if (sid, eid) not in signatures:
                    self.assertIsNone(extra.compile_clause(sid, eid, tuple(args)))
        for invalid in ((28702, 2116, (1, 50)), (37671, 2116, (2, 100)),
                        (37750, 2148, (True,)), (38087., 2148, (3,)), (38087, 2148., (3,)),
                        (38087, 2148, None), (29107, 2303, (3, 8, 3, 1)), (37458, 2163, (2,))):
            self.assertIsNone(extra.compile_clause(*invalid))

    def test_v1_to_v4_and_standard_owner_never_dispatch(self):
        for version in range(1, 5):
            b, c = fixture(3847, 29011, enemy=3673, version=version)
            before = b.snapshot(), b.ledger.report(b), b.rng.getstate()
            self.assertFalse(hit(b, c, 2057, 1))
            self.assertEqual(extra.priority(b, c.user, c.id, 2058, ()), 0)
            self.assertEqual((b.snapshot(), b.ledger.report(b), b.rng.getstate()), before)
        b, c = fixture(3847, 29011, enemy=3673)
        c.user.trial_only = False
        self.assertFalse(hit(b, c, 2057, 1))
        self.assertEqual(extra.priority(b, c.user, c.id, 2058, ()), 0)

    def test_muted_missed_invalid_wrong_stage_and_stale_cast(self):
        for flag in ('hit_muted', 'missed', 'invalid'):
            b, c = fixture(4840, 38163)
            c.target.give('锁回合', 1)
            setattr(c, flag, True)
            before = b.snapshot(), b.ledger.report(b), b.rng.getstate()
            self.assertFalse(hit(b, c, 2163, 1))
            self.assertFalse(extra.invalid(b, c, 2163, (2,)))
            self.assertFalse(extra.prepare(b, c, 2163, (2,)))
            self.assertEqual((b.snapshot(), b.ledger.report(b), b.rng.getstate()), before)
        b, c = fixture(4800, 38088)
        self.assertFalse(hit(b, c, 2252, 1))
        c.user.entries += 1
        self.assertFalse(extra.verdict(b, c, 2252, (2,), True))

    def test_equipped_listener_needs_its_own_live_source_and_actual_user(self):
        for version in (4, 5):
            b = Battle([4004], [4732], experimental=True, rules_version=version)
            u, v = b.front(0), b.front(1)
            sid, eid, args = 38471, 994, (1, 3)
            source = (b, u, v, sid, eid, args)
            c = Cast(u, v, u.skills[sid], True)
            v.stages['atk'] = 1
            self.assertFalse(extra.start(*source))
            self.assertIs(extra.hit(b, c, eid, args), version == 5)
            self.assertFalse(extra.used(*source, c))
            u.turn += 1
            u.reset_turn()
            self.assertFalse(extra.start(b, u, v, 29412, eid, args))
            self.assertFalse(extra.start(b, u, v, sid, eid, (1, 2)))
            self.assertFalse(extra.start(b, u, u, sid, eid, args))
            self.assertIs(extra.start(*source), version == 5)
            before = u.temp['先制']
            self.assertFalse(extra.used(*source, Cast(v, u, v.skills[37812], True)))
            self.assertFalse(extra.used(*source, Cast(u, v, u.skills[29412], True, bonus=True)))
            self.assertEqual(u.temp['先制'], before)
            self.assertIs(extra.used(*source, Cast(u, v, u.skills[29412], True)), version == 5)
            self.assertEqual(u.temp['先制'], 0)


class GHigh(unittest.TestCase):
    def test_2057_2058_compare_user_to_target_and_priority_is_pure(self):
        for enemy, bonus in ((3673, 1), (3432, 0), (4946, 0)):
            b, c = fixture(3847, 29011, enemy=enemy)
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            for _ in range(3):
                result = extra.priority(b, c.user, c.id, 2058, ())
                self.assertIs(type(result), int)
                self.assertEqual(result, bonus)
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
            self.assertTrue(hit(b, c, 2057, 1))
            self.assertEqual(set(c.user.stages.values()), {bonus + 1})

    def test_2116_only_first_and_recipient_clock(self):
        for uid, sid, turns, percent in ((4633, 28702, 2, 100), (4706, 37671, 1, 50)):
            b, c = fixture(uid, sid)
            c.first = False
            self.assertFalse(hit(b, c, 2116, 2))
            self.assertFalse(c.target.value('受疗降低'))
            c.first = True
            self.assertTrue(hit(b, c, 2116, 2))
            self.assertFalse(c.user.value('受疗降低'))
            for _ in range(turns):
                self.assertEqual(c.target.value('受疗降低'), percent)
                b._finish_turn()
            self.assertFalse(c.target.value('受疗降低'))

    def test_2144_locks_only_voluntary_switches_for_next_two_turns(self):
        b, c = fixture(4921, 29390, bench=(2724,))
        self.assertTrue(hit(b, c, 2144, 1))
        self.assertIn('switch:1', b.actions(0))
        for _ in range(2):
            b._finish_turn()
            self.assertNotIn('switch:1', b.actions(0))
            self.assertTrue(c.target.value('禁换'))
        b._finish_turn()
        self.assertIn('switch:1', b.actions(0))
        self.assertFalse(c.target.value('禁换'))

    def test_2148_can_follow_a_sacrifice_and_protects_replacement(self):
        for uid, sid, count in ((4717, 37750, 1), (4800, 38087, 3)):
            # Real opening, a team grant to a replacement without entry immunity.
            moves = [m.id for m in loadout(uid, experimental=True)]
            if sid not in moves:
                moves[0] = sid
            b = Battle([dict(uid=uid, moves=moves), 3739], [4732], rules_version=5, experimental=True)
            u, v = b.front(0), b.front(1)
            c = Cast(u, v, u.skills[sid], True)
            c.user.sacrifice()
            self.assertTrue(hit(b, c, 2148, 1))
            b.switch(0, 1, replacement=True)
            for left in reversed(range(count)):
                self.assertFalse(b.inflict(c.target, b.front(0), '中毒'))
                self.assertEqual(b.party[0]['免异常次数'], left)
            self.assertTrue(b.inflict(c.target, b.front(0), '中毒'))

    def test_2163_requires_a_lock_not_an_empty_purge_and_samples_fifth(self):
        b, c = fixture(4840, 38163)
        v = c.target
        before = dict(v.pp), b.rng.getstate()
        self.assertFalse(hit(b, c, 2163, 1))
        v.give('先制', 1)
        self.assertTrue(hit(b, c, 2163, 1))
        self.assertFalse(v.value('先制'))
        self.assertEqual((v.pp, b.rng.getstate()), before)
        v.give('锁回合', 1)
        slots = list(v.pp)
        with patch.object(b.rng, 'sample', return_value=slots[-2:]) as sample:
            self.assertTrue(hit(b, c, 2163, 1))
            sample.assert_called_once_with(slots, 2)
        self.assertEqual([s for s in slots if not v.pp[s]], slots[-2:])
        self.assertTrue(v.value('锁回合'))

    def test_2164_counts_levels_and_doubles_only_once_using_fixed_drain(self):
        for mine, theirs in ((False, False), (True, False), (False, True), (True, True)):
            b, c = fixture(4765, 37906)
            u, v = c.user, c.target
            u.hp = 100
            v.resist['固定'] = 20
            if mine:
                u.status['中毒'] = 2
            if theirs:
                v.status['烧伤'] = 2
            self.assertFalse(hit(b, c, 2164, 1))
            u.stages.update(atk=2, acc=3, spe=-4)
            self.assertTrue(hit(b, c, 2164, 1))
            loss = 80 * (2 if mine or theirs else 1)
            self.assertEqual((u.hp, v.hp), (100 + loss, 3000 - loss))

    def test_2203_only_whole_move_invalidity_grants_attack_block(self):
        b = Battle([4706], [dict(uid=4732, moves=(10008, 10037, 20002, 20017))],
                   rules_version=5, experimental=True)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[37641], True)
        c.missed = True
        self.assertFalse(extra.invalid(b, c, 2203, ()))
        c.missed, c.hit_muted = False, True
        self.assertFalse(extra.invalid(b, c, 2203, ()))
        c.invalid = True
        self.assertTrue(extra.invalid(b, c, 2203, ()))
        self.assertEqual(c.user.charges, {'免攻': 1})
        self.assertFalse(b.execute(v, 20002, False).invalid)
        blocked = b.execute(v, 10008, False)
        self.assertTrue(blocked.invalid and blocked.blocked)
        self.assertFalse(c.user.charges['免攻'])

    def test_2226_cleanses_both_sides_before_one_reward(self):
        for mine, theirs in ((False, False), (True, False), (False, True), (True, True)):
            b, c = fixture(4921, 38450)
            if mine:
                c.user.status.update(中毒=3, 烧伤=2)
            if theirs:
                c.target.status['冻伤'] = 3
            self.assertIs(hit(b, c, 2226, 1), mine or theirs)
            self.assertFalse(c.user.status or c.target.status)
            self.assertEqual(c.user.charges['免攻'], int(mine or theirs))

    def test_2252_verdict_not_target_hp_and_two_personal_charges(self):
        b, c = fixture(4800, 38088)
        self.assertFalse(extra.verdict(b, c, 2252, (2,), False))
        self.assertFalse(c.user.charges['免异常'])
        c.hit_muted = True
        self.assertFalse(extra.verdict(b, c, 2252, (2,), True))
        c.bypass = True
        self.assertTrue(extra.verdict(b, c, 2252, (2,), True))
        self.assertFalse(b.party[0].get('免异常次数'))
        for _ in range(2):
            self.assertFalse(b.inflict(c.target, c.user, '中毒'))
        self.assertTrue(b.inflict(c.target, c.user, '中毒'))

    def test_2303_full_cost_even_on_immunity_no_pp_loss(self):
        for immune in (False, True):
            b, c = fixture(4761, 37929)
            v = c.target
            before = dict(v.pp)
            v.charges['免异常'] = int(immune)
            self.assertTrue(hit(b, c, 2303, 4))
            self.assertEqual((c.user.hp, v.hp, v.pp), (800, 3000, before))
            self.assertEqual('睡眠' in v.status, not immune)

    def test_2303_nonfull_percentage_drain_and_all_pp_even_when_absorbed(self):
        for immune in (False, True):
            b, c = fixture(4761, 37929)
            u, v = c.user, c.target
            u.hp = 100
            if immune:
                v.give('免百分比', 1)
            expected = {sid: pp - 1 for sid, pp in v.pp.items()}
            self.assertTrue(hit(b, c, 2303, 4))
            self.assertEqual((u.hp, v.hp), (100, 3000) if immune else (1100, 2000))
            self.assertEqual(v.pp, expected)
            self.assertNotIn('睡眠', v.status)

    def test_2342_removal_counts_positive_levels_even_if_damage_immune(self):
        for lock, immune in ((True, False), (False, False), (False, True)):
            b, c = fixture(4800, 38086)
            v = c.target
            v.stages.update(atk=5, acc=2, spe=-1)
            if lock:
                v.give('锁强化', 1)
            if immune:
                v.give('免固定', 1)
            self.assertIs(hit(b, c, 2342, 2), not lock)
            self.assertEqual(v.up, 2 if lock else 0)
            self.assertEqual(v.stages['spe'], -1)
            self.assertEqual(v.hp, 3000 if lock or immune else 2720)
