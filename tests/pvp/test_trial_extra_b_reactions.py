"""Rules-5 B reactions, including full turns with the opening passives enabled."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_extra_b as provider, trial_extra_b_reactions as reactions
from pvp.catalog import loadout
from pvp.state import CONTROL, WEAK, Cast
from pvp.terms import references, trigger_tag
from pvp.trial_effects import covered
from tests.pvp.clause_fixture import clause_battle


OWNERS = {22195: 3741, 23621: 4421, 27498: 4187, 24638: 2987, 35282: 4258,
          26390: 3724, 26429: 3741, 27499: 4187}


def battle(sid, *, real=False, slow=False, allies=(), bench=()):
    uid = OWNERS[sid]
    moves = [m.id for m in loadout(uid, experimental=True)]
    moves[3] = sid
    owner = dict(uid=uid, moves=moves, panel={'hp': 3000, 'spe': 50 if slow else 2000})
    enemy = dict(uid=2724, panel={'hp': 3000, 'spe': 300})
    build = Battle if real else clause_battle
    b = build([owner, *allies], [enemy, *bench], experimental=True, rules_version=5, seed=7, audit=True)
    return b, b.front(0), b.front(1)


def activate(b, u, v, sid, eid):
    c = Cast(u, v, u.skills[sid], not v.acted)
    return reactions.hit(b, c, eid, reactions.CLAUSES[eid][2][sid])


def respond(b, u, v, sid, eid, mid=12011, **flags):
    _, phases, sources = reactions.CLAUSES[eid]
    c = Cast(v, u, v.skills[mid], False, **flags)
    return getattr(reactions, phases[1])(b, u, v, sid, eid, sources[sid], c)


class Reactions(unittest.TestCase):
    def test_real_signatures_only_and_legacy_rules_unchanged(self):
        self.assertEqual(set(OWNERS), {s for _, _, rows in reactions.CLAUSES.values() for s in rows})
        for eid, (tag, phases, sources) in reactions.CLAUSES.items():
            self.assertEqual(tag, trigger_tag(eid))
            for sid, args in sources.items():
                with self.subTest(sid=sid):
                    slot = references()['skills'][str(sid)].index([eid, list(args)])
                    self.assertEqual(provider.compile_clause(sid, eid, args), phases)
                    self.assertIsNone(provider.compile_clause(sid, eid, args + (0,)))
                    self.assertIsNone(provider.compile_clause(12011, eid, args))
                    self.assertEqual([covered(sid, rules_version=i)[slot] for i in range(1, 6)],
                                     [False, False, False, False, True])

    def test_477_vectors_require_activation_and_a_landed_attack_even_at_zero_loss(self):
        for sid, expected in ((22195, {'atk': -1, 'spa': -1}), (23621, {'acc': -2})):
            b, u, v = battle(sid)
            self.assertFalse(respond(b, u, v, sid, 477))
            self.assertTrue(activate(b, u, v, sid, 477))
            for flag in ('missed', 'invalid', 'bonus'):
                self.assertFalse(respond(b, u, v, sid, 477, **{flag: True}))
            self.assertFalse(respond(b, u, v, sid, 477, 23977))
            self.assertTrue(respond(b, u, v, sid, 477, damage=0))
            self.assertEqual({k: n for k, n in v.stages.items() if n}, expected)
            v.give('免弱化', 1)
            self.assertFalse(respond(b, u, v, sid, 477))

    def test_477_late_use_and_expiration(self):
        b, u, v = battle(22195)
        v.acted = True
        activate(b, u, v, 22195, 477)
        for turn in range(1, 5):
            u.turn = turn
            self.assertEqual(respond(b, u, v, 22195, 477), turn in (2, 3))
        self.assertEqual(v.stages['atk'], -2)

    def test_580_uses_total_direct_loss_once_and_respects_percent_immunity(self):
        b, u, v = battle(27498)
        self.assertFalse(respond(b, u, v, 27498, 580, damage=200))
        activate(b, u, v, 27498, 580)
        v.resist['百分比'] = 20
        self.assertFalse(respond(b, u, v, 27498, 580, raw=700))
        self.assertTrue(respond(b, u, v, 27498, 580, hits=2, raw=700, damage=203))
        self.assertEqual((u.hp, v.hp), (3000, 2952))
        for protection in ('免百分比', '弹粉'):
            v.give(protection, 1)
            self.assertFalse(respond(b, u, v, 27498, 580, damage=203))
            self.assertEqual((u.hp, v.hp), (3000, 2952))
            b.purge(v)

    def test_1594_roll_failure_or_blocked_boost_gives_fallback(self):
        for roll, blocked in ((.49, False), (.50, False), (.49, True)):
            b, u, v = battle(27499)
            activate(b, u, v, 27499, 1594)
            if blocked:
                u.give('禁止强化', 1)
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertTrue(respond(b, u, v, 27499, 1594))
                draw.assert_called_once_with()
            raised = roll < .5 and not blocked
            self.assertEqual((u.up, v.down), (6, 0) if raised else (0, 6))
            self.assertEqual((u.stages['acc'], v.stages['acc']), (1, 0) if raised else (0, -1))

    def test_1394_draws_two_distinct_statuses_once_and_attempts_both(self):
        for sid in (26390, 26429):
            for protected in (0, 1, 2):
                b, u, v = battle(sid)
                self.assertFalse(respond(b, u, v, sid, 1394, 23977))
                activate(b, u, v, sid, 1394)
                self.assertFalse(respond(b, u, v, sid, 1394))
                self.assertFalse(respond(b, u, v, sid, 1394, 23977, bonus=True))
                v.charges['免异常'] = protected
                with patch.object(b.rng, 'sample', return_value=['疲惫', '中毒']) as sample:
                    self.assertEqual(respond(b, u, v, sid, 1394, 23977), protected < 2)
                    sample.assert_called_once_with((*CONTROL, *sorted(WEAK)), 2)
                self.assertEqual(u.attempts, [('疲惫', 1), ('中毒', 1)])
                self.assertEqual(v.status, ({'疲惫': 3, '中毒': 2}, {'中毒': 2}, {})[protected])

    def test_861_requires_a_real_attribute_use_and_is_purgeable(self):
        b, u, v = battle(24638)
        before = v.pp.copy()
        self.assertFalse(respond(b, u, v, 24638, 861, 23977))
        activate(b, u, v, 24638, 861)
        self.assertFalse(respond(b, u, v, 24638, 861))
        self.assertFalse(respond(b, u, v, 24638, 861, 23977, bonus=True))
        self.assertEqual(v.pp, before)
        self.assertTrue(respond(b, u, v, 24638, 861, 23977, missed=True))
        self.assertEqual(v.pp, {s: max(n - 2, 0) for s, n in before.items()})
        self.assertTrue(b.purge(u))
        self.assertFalse(respond(b, u, v, 24638, 861, 23977))

    def test_1126_history_is_not_an_activation_and_resets_on_turn_or_reentry(self):
        for reset in ('turn', 'switch', 'none'):
            b, u, v = battle(35282, allies=(4422,))
            before = v.pp.copy()
            self.assertFalse(respond(b, u, v, 35282, 1126))
            self.assertEqual(v.pp, before)
            if reset == 'turn':
                u.turn += 1
                u.reset_turn()
            elif reset == 'switch':
                b.switch(0, 1)
                b.switch(0, 0)
            self.assertTrue(activate(b, u, v, 35282, 1126))
            self.assertEqual(list(v.pp.values()).count(0), 2 if reset == 'none' else 1)


class FullCasts(unittest.TestCase):
    def test_1126_real_turn_uses_prior_landed_attacks_only(self):
        for case, slots in (('hit', 2), ('shield', 2), ('muted', 2), ('miss', 1),
                            ('invalid', 1), ('first', 1), ('self_muted', 0)):
            with self.subTest(case=case):
                b, u, v = battle(35282, real=True, slow=case != 'first')
                u.give('必中', 1)
                if case == 'shield':
                    u.shield = 3000
                elif case == 'miss':
                    u.temp['闪避'] = 1
                elif case == 'invalid':
                    u.give('免攻', 1)
                elif case in ('muted', 'self_muted'):
                    (v if case == 'muted' else u).charges['命中失效'] = 1
                b.step(35282, 12011)
                self.assertEqual(list(v.pp.values()).count(0), slots)
                report = b.ledger.report(b)
                if case in ('shield', 'miss', 'invalid'):
                    received, = (e for e in report['events'] if e['skill'] == 12011 and e['kind'] == '攻击')
                    self.assertEqual(received['loss'], 0)
                    self.assertEqual(received['shield'] > 0, case == 'shield')
                    self.assertEqual(received['reason'], {'miss': '未命中', 'invalid': '技能无效'}.get(case, ''))
                rules = [q['name'] for q in report['rules'] if any(
                    term['effect_id'] == 1126 for term in q.get('seerapi', ()))]
                self.assertEqual(rules, ['试验·命中'] if slots else [])
                self.assertFalse(any(n['residual'] for n in report['net']))

    def test_477_purge_in_the_attack_precedes_the_reaction(self):
        b, u, v = battle(22195, real=True)
        b.execute(u, 22195, True)
        v.give('必中', 1)
        self.assertGreater(b.execute(v, 17226, False).damage, 0)
        self.assertEqual((v.stages['atk'], v.stages['spa']), (0, 0))

    def test_580_after_soul_reduction_and_with_slot_two_pp_cost(self):
        b, u, v = battle(27498, real=True)
        v.give('必中', 1)
        before = v.pp[12011]
        b.step(27498, 12011)
        events = b.ledger.report(b)['events']
        attack, = (e for e in events if e['kind'] == '攻击')
        feedback, = (e for e in events if e['reason'] == '灵魂衰弱')
        self.assertGreater(attack['loss'], 0)
        self.assertEqual(feedback['raw'], attack['loss'] * 30 // 100)
        self.assertEqual(v.pp[12011], before - 3)

    def test_861_pp_spent_before_reaction_even_when_attribute_skill_is_invalid(self):
        for muted in (False, True):
            b, u, v = battle(24638, real=True)
            v.give('封属', 1)
            if muted:
                u.give('属性命中失效', 1)
            b.step(24638, 23977)
            pp = [(e['reason'], e['after']) for e in b.ledger.report(b)['pp'] if e['move'] == 23977]
            self.assertEqual(pp, [('出招', 4)] if muted else [('出招', 4), ('效果', 2)])
            self.assertEqual(v.up, 0)

    def test_1394_follows_new_opponent_but_expires_on_owner_departure(self):
        b, u, v = battle(26390, real=True, allies=(4187,), bench=(4422,))
        b.execute(u, 26390, True)
        b.switch(1, 1)
        w = b.front(1)
        w.give('封属', 1)
        self.assertTrue(b.execute(w, 28090, False).invalid)
        self.assertEqual(len(set(u.attempts)), 2)
        self.assertEqual(set(w.status), {s for s, _ in u.attempts})
        self.assertFalse(v.status)
        b.switch(0, 1)
        b.switch(0, 0)
        b.cleanse(w)
        attempts = u.attempts.copy()
        self.assertTrue(b.execute(w, 28090, False).invalid)
        self.assertEqual(u.attempts, attempts)
        self.assertFalse(w.status)


if __name__ == '__main__':
    unittest.main()
