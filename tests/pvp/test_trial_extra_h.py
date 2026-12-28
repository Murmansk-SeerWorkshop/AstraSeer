"""H compiler contract and final-row behaviour without editing the dispatcher."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pvp import Battle, registry, soul_group_d_late, trial_effects, trial_extra_h as extra
from pvp.catalog import DEFAULT, loadout
from pvp.session import Match
from pvp.state import Cast
from pvp.terms import references, trial_table, trigger_tag
from tests.pvp.clause_fixture import clause_battle
from tools.exercise_roster import _replay


def isolated_battle(left, right, *, version=5, seed=8):
    return clause_battle(left, right, seed=seed, experimental=True, audit=True, rules_version=version)


def fixture(uid=4444, sid=38383, *, enemies=(4422,), version=5):
    b = isolated_battle([dict(uid=uid, panel={'hp': 1000})],
                        [dict(uid=i, panel={'hp': 1500}) for i in enemies], version=version)
    u = b.front(0)
    return b, Cast(u, b.front(1), u.skills[sid], True)


class HContract(unittest.TestCase):
    @unittest.skipUnless(hasattr(soul_group_d_late, 'immune'), 'Requires soul 2144 instant-KO immunity')
    def test_584_cannot_bypass_active_2144_immunity_on_a_zero_damage_hit(self):
        left = dict(uid=4762, panel={'hp': 8000, 'spe': 1800})
        right = dict(uid=4995, panel={'hp': 16000, 'spe': 200})
        game = Match([left], [right], experimental=True, rules_version=5, seed=5)
        game.play(29047, 38548)
        b = game.battle
        self.assertTrue(b.front(0).value('攻击概率秒杀'))
        self.assertTrue(b.immune(b.front(1), '秒杀'))
        game.play(37912, 38548)
        events = game.steps[-1]['trace']['events']
        self.assertEqual([(e['kind'], e['loss']) for e in events if e['skill'] == 37912], [('攻击', 0)])
        self.assertTrue(b.front(1).hp)
        self.assertTrue(_replay(game))

    def test_2035_granted_before_switch_spends_even_if_new_hit_clauses_are_muted(self):
        # 4421's 1638 suppresses hit clauses on entry. 4422 is the control.
        for enemy in (4421, 4422):
            owner = dict(uid=4902, moves=[10006, 29349, 29350, 38389, 38390],
                         panel={'hp': 8000, 'spe': 100})
            rival = dict(uid=3056, panel={'hp': 16000, 'spe': 1100})
            game = Match([owner], [rival, dict(uid=enemy, panel={'hp': 16000})],
                         seed=7, experimental=True, rules_version=5)
            game.play(29349, 24780)
            u = game.battle.front(0)
            self.assertEqual(u.charges['命中耗尽PP·29349'], 1)
            game.play(10006, 'switch:1')
            trace = game.steps[-1]['trace']
            self.assertTrue(any(e['skill'] == 10006 and e['loss'] for e in trace['events']))
            self.assertEqual([(e['before'], e['after']) for e in trace['pp'] if e['skill'] == 10006],
                             [(5, 4), (4, 0)])
            self.assertFalse(u.charges['命中耗尽PP·29349'])
            self.assertTrue(_replay(game))

    def test_exact_skill_tag_args_and_all_callbacks(self):
        sources = {sid for key, pet in trial_table()['pets'].items() if int(key) not in DEFAULT
                   for sid, *_ in pet['moves']}
        for eid, (tag, result, combos) in extra._CLAUSES.items():
            phases = (result,) if isinstance(result, str) else result
            self.assertEqual(trigger_tag(eid), extra.TAGS[eid])
            self.assertEqual(tag, extra.TAGS[eid])
            self.assertTrue(phases and len(phases) == len(set(phases)))
            if tag == 'iconHit':
                self.assertTrue({'hit', 'prepare', 'verdict'}.intersection(phases))
            for phase in phases:
                self.assertTrue(callable(getattr(extra, phase)), (eid, phase))
            for sid, args in combos.items():
                with self.subTest(sid=sid, eid=eid):
                    self.assertIn(sid, sources)
                    slot = references()['skills'][str(sid)].index([eid, list(args)])
                    for n in range(1, 5):
                        self.assertFalse(trial_effects.covered(sid, rules_version=n)[slot])
                    expected = None if eid == 2388 and not hasattr(Battle, 'element_damage') else result
                    self.assertEqual(extra.compile_clause(sid, eid, args), expected)
                    complete = set(phases) <= trial_effects.EXTRA_EVENTS | {'hit', 'prepare', 'verdict'}
                    self.assertEqual(trial_effects.covered(sid, rules_version=5)[slot],
                                     expected is not None and complete)
                    for bad in ((-sid, eid, args), (float(sid), eid, args),
                                (sid, float(eid), args), (sid, eid, list(args)),
                                (sid, eid, args+(0,))):
                        self.assertIsNone(extra.compile_clause(*bad))
                    if args:
                        self.assertIsNone(extra.compile_clause(sid, eid, (float(args[0]), *args[1:])))

    def test_rejects_wrong_owners_partial_rows_and_cross_binding(self):
        for row in ((38383, 2472, ()), (38408, 2485, (False, 22)), (38383, 2471, (100, 14, 31)),
                    (38249, 2397, ()), (29253, 2398, (1, 3)), (38248, 2399, ()),
                    (38248, 2401, ()), (38384, 2469, ()), (38382, 2473, ())):
            self.assertIsNone(extra.compile_clause(*row))
        b, c = fixture()
        for uid in (4422, 4125):
            other = Battle([uid], [2724], experimental=True, rules_version=5)
            wrong = Cast(other.front(0), other.front(1), c.move, True)
            wrong.user.stages['def'] = -1
            self.assertFalse(extra.hit(other, wrong, 2470, ()))
            self.assertEqual(wrong.user.stages['def'], -1)
        self.assertFalse(extra.used(b, c.user, c.target, c.id, 2470, (), c))
        self.assertFalse(extra.verdict(b, c, 2470, (), False))

    def test_cast_and_event_gates_leave_no_state_or_rng_changes(self):
        for version in range(1, 6):
            b, c = fixture(version=version)
            u, v = c.user, c.target
            u.hp, c.damage = 500, 200
            before = b.snapshot(), b.rng.getstate()
            for flag in ('missed', 'invalid', 'hit_muted', 'bonus'):
                setattr(c, flag, version == 5)
                self.assertIs(extra.hit(b, c, 2471, (100, 31, 14)), False)
                self.assertIs(extra.verdict(b, c, 2440, (100, 1), False), False)
                setattr(c, flag, False)
            c.target_entry -= 1
            self.assertFalse(extra.hit(b, c, 2471, (100, 31, 14)))
            self.assertEqual(extra.incoming_damage(b, u, v, c.id, 2470, (), '攻击', 473, c), 473)
            self.assertEqual(extra.damage_bonus(b, u, v, c.id, 2470, (), c), 0)
            self.assertEqual(before, (b.snapshot(), b.rng.getstate()))

    def test_incoming_damage_keeps_real_damage_and_rejects_stale_or_reversed_casts(self):
        b = isolated_battle([4902], [4422])
        u, v = b.front(0), b.front(1)
        source = Cast(u, v, u.skills[29349], True)
        attack = Cast(v, u, v.skills[36146], False)
        args = (3, 300, 300)

        def damage(c, kind='攻击'):
            return extra.incoming_damage(b, u, v, source.id, 1226, args, kind, 480, c)

        self.assertEqual(damage(attack), 480)
        self.assertTrue(extra.hit(b, source, 1226, args))
        self.assertEqual(damage(None), 180)
        self.assertEqual(damage(attack, '真实'), 480)
        self.assertEqual(damage(source), 480)
        self.assertEqual(damage(replace(attack, missed=True)), 480)
        self.assertEqual(damage(replace(attack, hit_muted=True)), 180)
        v.entries += 1
        self.assertEqual(damage(attack), 480)
        self.assertEqual(damage(replace(attack)), 180)
        b.purge(u)
        self.assertEqual(damage(None), 480)


class HRealOpening(unittest.TestCase):
    def test_726_mirror_only_invalidates_the_first_attacker_in_the_next_two_turns(self):
        for first in (0, 1):
            teams = [[dict(uid=4444, panel={'hp': 6000, 'spe': 500 if i == first else 200,
                                            'atk': 80, 'spa': 80})] for i in range(2)]
            m = Match(*teams, seed=11, experimental=True, rules_version=5)
            for turn, move in enumerate((38384, 38383, 38383, 38382), 1):
                with self.subTest(first=first, turn=turn):
                    m.play(move, move)
                    trace = m.steps[-1]['trace']
                    vetoes = [r['source']['side'] for r in trace['rules']
                              if r.get('source_skill') == 38384 and
                              r.get('seerapi') == [dict(effect_id=726, args=[2])]]
                    blocked = [e['source']['side'] for e in trace['events']
                               if e['kind'] == '攻击' and e['reason'] == '技能无效']
                    live = turn in (2, 3)
                    self.assertEqual(vetoes, [1-first] if live else [])
                    self.assertEqual(blocked, [first] if live else [])
                    self.assertFalse(any(m.battle.front(i).charges['封攻'] for i in (0, 1)))
            self.assertTrue(_replay(m))

    def test_1162_one_reduction_and_1226_all_segments_then_drain(self):
        for uid, sid, eid in ((4586, 28533, 1162), (4902, 29349, 1226)):
            with self.subTest(eid=eid):
                moves = [m.id for m in loadout(uid, experimental=True)]
                if sid not in moves:
                    moves[0] = sid
                b = Battle([dict(uid=uid, moves=moves, panel={'hp': 10000})],
                           [dict(uid=4422, panel={'hp': 10000})], seed=7, audit=True,
                           experimental=True, rules_version=5)
                u, v = b.front(0), b.front(1)
                u.give('必中', 1)
                v.give('免异常', 2, removable=False)
                b.execute(u, sid, True)
                v.give('必中', 1)
                attack = b.execute(v, 36147, False)
                report = b.ledger.report(b)
                hits = [e for e in report['events'] if e['kind'] == '攻击']
                self.assertEqual(len(hits), attack.hits)
                self.assertGreater(len(hits), 1)
                self.assertTrue(all(0 < e['raw'] <= 300 for e in hits))
                reduced = 1 if eid == 1162 else attack.hits
                self.assertEqual([e['loss'] for e in hits],
                                 [0] * reduced + [e['raw'] for e in hits[reduced:]])
                self.assertEqual(attack.damage, u.temp['技能承伤'])
                # 36147 also deals fixed damage. This neither consumes a
                # reduction nor vetoes 1226's attack-only end condition.
                self.assertTrue(any(e['kind'] == '固定' and e['loss'] for e in report['events']))
                hp = v.hp
                b.finish_conditions(with_hooks=True)
                self.assertEqual(hp-v.hp, 300 if eid == 1226 else 0)

    def test_interrupted_726_does_not_leave_a_charge_for_a_different_attack(self):
        b = Battle([4444], [dict(uid=3056, panel={'hp': 5500})], seed=9, experimental=True,
                   audit=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        u.give('必中', 1)
        b.execute(u, 38384, False)
        b.turn = u.turn = v.turn = 2
        move = next(m for m in v.skills.values() if m.attack)
        incoming = Cast(v, u, move, True)
        registry.opponent_use(b, incoming)
        self.assertTrue(incoming.invalid)
        self.assertFalse(v.charges['封攻'])
        # Interrupt before the regular seal check. The next use is independent.
        b.purge(u)
        self.assertFalse(b.execute(v, move.id, True).invalid)

    def test_38248_real_record_and_soul_history_before_and_after_verdict(self):
        b = Battle([4125], [dict(uid=3056, panel={'hp': 7000})], seed=28, audit=True,
                   experimental=True, rules_version=5)
        u = b.front(0)
        u.give('必中', 1)
        c = b.execute(u, 38248, True)
        self.assertTrue(c.damage and c.target.hp)
        self.assertEqual((u.last_move, u.streak), (c.id, 1))
        # The joint engine also tracks skill type for soul 2051.
        self.assertEqual(u.memory['旧日之晷'], 1)
        self.assertEqual(u.charges['洪荒上次技能'], c.id)
        b.verdict(c)
        self.assertEqual((u.last_move, u.streak, u.charges['洪荒上次技能']), (0, 0, 0))
        b.execute(u, 38248, True)
        self.assertEqual((u.uses[c.id], u.streak), (2, 1))
        self.assertEqual(u.memory['旧日之晷'], 2)

    def test_38384_first_attack_ban_is_lost_to_the_invalid_attacks_inherent_purge(self):
        b = Battle([4444], [4422], seed=8, experimental=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[38384], False)
        incoming = Cast(v, u, v.skills[36141], True)

        def trigger():
            return extra.opponent_use(b, u, v, c.id, 726, (2,), replace(incoming))

        self.assertFalse(trigger())
        self.assertTrue(extra.hit(b, c, 726, (2,)))
        self.assertFalse(trigger())
        u.turn = v.turn = b.turn = 2
        self.assertTrue(trigger())
        self.assertTrue(b.execute(v, incoming.id, True).invalid)
        self.assertIn('沉默', u.status)
        u.turn = v.turn = b.turn = 3
        self.assertFalse(trigger())


class HFinalClauses(unittest.TestCase):
    def test_2400_only_the_current_skill_record_at_a_failed_ko(self):
        b, c = fixture(4125, 38248)
        u = c.user
        u.last_move = u.charges['洪荒上次技能'] = c.id
        u.streak, u.uses[c.id], u.memory['旧日之晷'] = 2, 4, 3
        before = u.pp.copy()
        self.assertFalse(extra.verdict(b, c, 2400, (), True))
        self.assertEqual(u.charges['洪荒上次技能'], c.id)
        self.assertTrue(extra.verdict(b, c, 2400, (), False))
        self.assertEqual((u.last_move, u.streak, u.charges['洪荒上次技能']), (0, 0, 0))
        self.assertEqual((u.uses[c.id], u.memory['旧日之晷'], u.pp), (4, 3, before))
        u.last_move = u.charges['洪荒上次技能'] = 38247
        self.assertFalse(extra.verdict(b, c, 2400, (), False))
        self.assertEqual(u.last_move, 38247)

    def test_2440_uses_attack_loss_and_never_treats_failed_healing_as_no_damage(self):
        b, c = fixture()
        u, v = c.user, c.target
        u.hp, c.raw, c.damage, u.temp['造成伤害'] = 250, 1200, 320, 700
        self.assertFalse(extra.verdict(b, c, 2440, (100, 1), True))
        self.assertTrue(extra.verdict(b, c, 2440, (100, 1), False))
        self.assertEqual(u.hp, 570)
        u.hp = u.maxhp
        self.assertFalse(extra.verdict(b, c, 2440, (100, 1), False))
        self.assertNotIn('禁换', v.effects)
        c.damage = 0
        self.assertTrue(extra.verdict(b, c, 2440, (100, 1), False))
        self.assertFalse(v.value('禁换'))
        v.turn += 1
        self.assertTrue(v.value('禁换'))
        v.turn += 1
        self.assertFalse(v.value('禁换'))

    def test_2470_switches_branches_only_when_no_debuff_was_present(self):
        b, c = fixture()
        u, v = c.user, c.target
        u.stages.update(atk=-1, spe=2)
        v.stages.update(spa=3, acc=-1)
        u.give('锁弱化', 1)
        self.assertFalse(extra.hit(b, c, 2470, ()))
        self.assertEqual(v.stages['spa'], 3)
        b.purge(u)
        self.assertTrue(extra.hit(b, c, 2470, ()))
        self.assertEqual((u.down, u.up, v.up), (0, 1, 1))
        self.assertTrue(extra.hit(b, c, 2470, ()))
        self.assertEqual((v.down, v.up), (1, 0))
        self.assertFalse(extra.hit(b, c, 2470, ()))

    def test_2471_immunity_purges_then_applies_rage_even_without_a_removable_effect(self):
        for immune, removable in ((False, True), (True, False), (True, True)):
            b, c = fixture()
            u, v = c.user, c.target
            if removable:
                v.give('先制', 3)
            if immune:
                v.give('免异常', 2, removable=False)
            v.acted = True
            self.assertTrue(extra.hit(b, c, 2471, (100, 31, 14)))
            self.assertEqual(v.status.get('臣服'), None if immune else v.turn+2)
            self.assertEqual('狂暴' in u.status, immune)
            self.assertEqual(bool(v.value('先制')), not immune)
            self.assertEqual(bool(v.value('免异常')), immune)

    def test_2472_scales_after_whole_team_and_persists_until_capped(self):
        b, c = fixture(sid=38384, enemies=(2724, 4422, 4354))
        u, v = c.user, c.target
        _, bench, other = b.teams[1]
        v.cover = 4
        bench.give('免固定', 1)
        self.assertTrue(extra.hit(b, c, 2472, ()))
        self.assertEqual((v.hp, bench.hp, other.hp), (1500, 1500, 1496))
        u.reset_field()
        bench.effects.clear()
        self.assertTrue(extra.hit(b, c, 2472, ()))
        self.assertEqual((v.hp, bench.hp, other.hp), (1436, 1436, 1432))
        other.hp = 0
        v.cover = bench.cover = 64
        self.assertTrue(extra.hit(b, c, 2472, ()))
        self.assertTrue(extra.hit(b, c, 2472, ()))
        self.assertEqual((v.hp, bench.hp, other.hp), (436, 436, 0))

    def test_2472_protected_bench_counts_but_fallen_slots_do_not(self):
        b, c = fixture(sid=38384, enemies=(2724, 4500, 4422))
        v, protected, fallen = b.teams[1]
        fallen.hp = 0
        for _ in range(2):
            self.assertTrue(extra.hit(b, c, 2472, ()))
        self.assertEqual((v.hp, protected.hp, fallen.hp), (1480, 1500, 0))

    def test_2485_requires_both_layers_and_attempts_both_statuses_in_order(self):
        for shield, cover in ((0, 0), (1, 0), (0, 1), (1, 1)):
            b, c = fixture(3407, 38408)
            u, v = c.user, c.target
            v.shield, v.cover = shield, cover
            v.charges['免异常'] = 1
            result = extra.hit(b, c, 2485, (0, 22))
            if shield and cover:
                self.assertTrue(result)
                self.assertEqual((v.shield, v.cover), (0, 0))
                self.assertEqual(u.attempts, [('麻痹', 1), ('焚烬', 1)])
                self.assertEqual(set(v.status), {'焚烬'})
            else:
                self.assertFalse(result)
                self.assertEqual((v.shield, v.cover, u.attempts), (shield, cover, []))

    def test_explicit_cover_clear_reaches_engine_before_the_two_attempts(self):
        b, c = fixture(3407, 38408)
        u, v = c.user, c.target
        v.shield, v.cover = 11, 23

        def clear(unit):
            self.assertIs(unit, v)
            self.assertEqual((unit.shield, unit.cover, u.attempts), (0, 23, []))
            unit.cover = 0
            return 23

        with patch.object(b, 'clear_cover', create=True, side_effect=clear) as called:
            self.assertTrue(extra.hit(b, c, 2485, (0, 22)))
            called.assert_called_once_with(v)
        self.assertEqual((v.shield, v.cover), (0, 0))
