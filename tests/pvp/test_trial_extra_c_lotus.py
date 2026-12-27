"""29268 reports the lotus already applied by the 2059 entry hook."""
import unittest
from unittest.mock import patch

from pvp import Battle, registry, soul_group_d_forms as forms, trial_effects
from pvp import trial_extra_c as clauses, trial_extra_c_lotus as lotus
from pvp.session import Match
from pvp.terms import references
from tests.pvp.test_trial_session import record


def actor(*lotuses):
    moves = [*lotuses, 20044, 20744, 10629, 10157][:4]
    return dict(uid=4872, soul=2059, moves=moves, panel={'hp': 1000})


def entries(trace):
    return [row for row in trace['rules'] if row.get('source_skill') == 29268]


class LotusBinding(unittest.TestCase):
    def test_exact_slot_requires_soul_support_and_rule_five(self):
        ready = callable(getattr(forms, '_lotuses', None))
        self.assertEqual(lotus.available(), ready)
        self.assertEqual(clauses.compile_clause(29268, 2416, ()), 'enter' if ready else None)
        self.assertIsNone(clauses.compile_clause(29267, 2416, ()))
        self.assertIsNone(clauses.compile_clause(29268, 2416, (0,)))
        for version in range(1, 6):
            self.assertEqual(trial_effects.covered(29268, rules_version=version), (ready and version == 5,))
        with patch.object(forms, '_lotuses', None, create=True):
            self.assertFalse(lotus.available())
            self.assertIsNone(clauses.compile_clause(29268, 2416, ()))

    def test_skill_reference_and_soul_parameters_are_both_required(self):
        for group, key, row in (('skills', '29268', [[2416, [1]]]), ('skills', '29268', [[2415, []]]),
                                ('skills', '29268', [[2416.0, []]]), ('skills', '29268', [[2416, []], [1, []]]),
                                ('souls', '2059', [2478, [0, 1]]), ('souls', '2059', [2478, [True, False]])):
            with patch.dict(references()[group], {key: row}):
                self.assertFalse(lotus.available())
                self.assertIsNone(clauses.compile_clause(29268, 2416, ()))


@unittest.skipUnless(callable(getattr(forms, '_lotuses', None)), '魂印 2059 尚未接入一莲托生')
class LotusEntry(unittest.TestCase):
    def test_requires_real_entry_and_complete_unpurgeable_intervals(self):
        b = Battle([actor(29268)], [2724], experimental=True, rules_version=4)
        u, v = b.front(0), b.front(1)

        def report():
            return clauses.enter(b, u, v, 29268, 2416, ())

        self.assertFalse(report())
        b.rules_version = 5
        self.assertFalse(report())
        b.trigger('enter', u)
        with patch.object(u, 'soul_eid', 2477):
            self.assertFalse(report())
        for key in ('免弱化', '弹控'):
            with patch.object(u.effects[key], 'removable', True):
                self.assertFalse(report())
            with patch.object(u.effects[key], 'stop', u.turn + 3):
                self.assertFalse(report())
        before = u.charges.copy(), u.temp.copy(), b.rng.getstate()
        self.assertTrue(report())
        self.assertFalse(report())
        self.assertEqual((u.charges, u.temp, b.rng.getstate()), before)

    def test_duration_and_exit_form_use_real_loss_and_both_equipment_orders(self):
        for slots, turns, loss, form in (
                ((), 3, 540, '拒赦怒威态'), ((29267,), 4, 0, '拒赦怒威态'),
                ((29268,), 4, 600, '怀生菩怜态'), ((29267, 29268), 5, 539, '怀生菩怜态'),
                ((29268, 29267), 5, 540, '拒赦怒威态')):
            with self.subTest(slots=slots):
                b = Battle([actor(*slots)], [2724], experimental=True, rules_version=5, audit=True)
                u, v = b.front(0), b.front(1)
                self.assertEqual(len(entries(b.ledger.report(b))), int(29268 in slots))
                b.damage(v, u, loss, '真实')
                for left in range(turns, 0, -1):
                    self.assertEqual(u.charges['百天浮世络'], left)
                    self.assertFalse(b.purge(u))
                    self.assertTrue(u.value('弹控') and b.immune(u, '弱化'))
                    self.assertFalse(u.charges['怀生菩怜态'] or u.charges['拒赦怒威态'])
                    b.finish_conditions(with_hooks=True)
                    b.turn += 1
                    b.start()
                self.assertEqual(u.charges[form], 1)
                self.assertFalse(u.value('弹控') or b.immune(u, '弱化'))
                decision, = [r for r in b.ledger.report(b)['rules'] if 'total_loss' in r]
                self.assertEqual(decision['total_loss'], loss)

    def test_once_after_soul_per_entry_and_never_on_cast_or_repeat_notification(self):
        m = Match([actor(29268), 2724], [2724], seed=1, experimental=True, rules_version=5)
        b = m.battle
        registry.trial_event(b, b.front(0), 'enter')
        self.assertEqual(len(entries(b.ledger.report(b))), 1)
        m.play(29268, 23977)
        m.play('switch:1', 23977)
        m.play('switch:0', 23977)
        for trace in (m.opening_trace, m.steps[2]['trace']):
            soul, = [r for r in trace['rules'] if r.get('soul') == 2059 and r.get('turns') == 4]
            row, = entries(trace)
            self.assertLess(trace['rules'].index(soul), trace['rules'].index(row))
            self.assertEqual(row['seerapi'], [dict(effect_id=2416, args=[])])
        self.assertFalse(any(entries(step['trace']) for step in m.steps[:2]))
        replay = Match.replay(record(m), experimental=True)
        self.assertEqual(replay.battle.snapshot(), b.snapshot())
