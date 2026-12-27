"""Prove the shared resolver consumes the supplied effect arguments."""
from unittest import TestCase
from unittest.mock import patch

from pvp import Battle, basic, skill_terms
from pvp.catalog import data
from pvp.primitives import run
from pvp.state import Cast
from pvp.terms import references


class SharedTerms(TestCase):
    def test_compiled_ids_are_present_and_ordered_in_both_sources(self):
        labels = {s['id']: tuple(s.get('effect_ids') or ())
                  for row in data().values() for s in row['skills']}
        for sid, effects in skill_terms.COVERAGE.items():
            with self.subTest(sid=sid):
                self.assertTrue(effects)
                self.assertEqual(tuple(e for e in labels[sid] if e in effects), effects)
                self.assertEqual(tuple(e for e, _ in references()['skills'][str(sid)] if e in effects), effects)
        self.assertIn(10713, skill_terms.COVERAGE)
        self.assertIn(15966, skill_terms.COVERAGE)
        self.assertIn(38075, skill_terms.COVERAGE)
        self.assertNotIn(38236, skill_terms.COVERAGE)

    def test_changed_numeric_arguments_reach_damage_and_ability_state(self):
        b = Battle([4766], [4422], audit=True)
        u, v = b.front(0), b.front(1)
        with patch.dict(references()['skills'], {
                '10716': [[29, [83]]],
                '20160': [[4, [1, 100, 3]], [4, [2, 100, 3]], [5, [4, 100, -2]]]}):
            effects = skill_terms.compile_hits()
        for sid in (10716, 20160):
            run(b, u, v, '命中', effects[sid])
        self.assertEqual(v.maxhp-v.hp, 83)
        self.assertEqual((u.stages['def'], u.stages['spa'], u.stages['atk'], v.stages['spe']),
                         (3, 3, 0, -2))
        self.assertEqual(len(effects[20160]), 2)
        self.assertNotEqual(effects[10716], basic.HITS[10716])
        rules = b.ledger.report(b)['rules']
        self.assertEqual(next(r['seerapi'] for r in rules if r['name'].startswith('命中·固定伤害')),
                         [{'effect_id': 29, 'args': [83]}])

    def test_ordered_hits_keep_multi_attribute_weakening_as_one_attempt(self):
        # The blue scale must intercept both defense reductions in one action.
        b = Battle([3432], [4500])
        u, v = b.front(0), b.front(1)
        run(b, u, v, '命中', basic.HITS[20644])
        self.assertEqual((v.stages['def'], v.stages['spd']), (0, 0))
        self.assertEqual(len(basic.HITS[20644]), 1)

    def test_duration_probability_and_recovery_are_not_fixed_in_code(self):
        with patch.dict(references()['skills'], {
                '22962': [[191, [2]], [43, [4]]], '10025': [[14, [0]]]}):
            effects = skill_terms.compile_hits()
        b = Battle([3788], [4422])
        u, v = b.front(0), b.front(1)
        u.hp = 1
        v.acted = True
        run(b, u, v, '命中', effects[22962])
        self.assertEqual(u.hp, 1+u.maxhp//4)
        self.assertEqual((u.effects['弹控'].start, u.effects['弹控'].stop), (2, 4))
        run(b, u, v, '命中', effects[10025])
        self.assertNotIn('冻伤', v.status)

    def test_multi_hit_range_is_sampled_once_before_the_first_hit(self):
        b = Battle([dict(uid=4766, moves=[10713, 29045, 29046, 37910])], [4422])
        u = b.front(0)
        c = Cast(u, b.front(1), u.skills[10713], True)
        with patch.dict(references()['skills'], {'10713': [[31, [4, 6]]]}):
            config = skill_terms.compile_preparation()
        with patch.object(basic, 'PREPARATION', config), patch.object(b.rng, 'randint', return_value=5) as draw:
            basic.prepare(b, c)
        draw.assert_called_once_with(4, 6)
        self.assertEqual(c.hits, 5)

    def test_priority_controls_hit_count_and_keeps_the_separate_native_effects(self):
        b = Battle([3524], [4422], audit=True)
        u = b.front(0)
        rows = references()['skills']['38075']
        modified = [[eid, [2, 3, 6] if eid == 1930 else args] for eid, args in rows]
        with patch.dict(references()['skills'], {'38075': modified}):
            config = skill_terms.compile_preparation()
        with patch.object(basic, 'PREPARATION', config):
            for priority, expected in ((-2, 1), (1, 1), (2, 4), (4, 6)):
                c = Cast(u, b.front(1), u.skills[38075], True)
                u.temp['本招先制'] = priority
                basic.prepare(b, c)
                self.assertEqual(c.hits, expected)
        rules = b.ledger.report(b)['rules']
        self.assertEqual(rules[-1]['seerapi'], [{'effect_id': 1930, 'args': [2, 3, 6]}])
        self.assertEqual(rules[-1]['hits'], 6)

    def test_damage_lifesteal_turns_use_param_18_display_index(self):
        self.assertEqual(basic.HITS[23462][-1].parameters()['turns'], 5)
        rows = references()['skills']['23462']
        with patch.dict(references()['skills'], {'23462': rows[:-1]+[[417, [1, 35]]]}):
            effect = skill_terms.compile_hits()[23462][-1]
        self.assertEqual((effect.parameters()['turns'], effect.parameters()['value']), (2, .35))
        with patch.dict(references()['skills'], {'23462': rows[:-1]+[[417, [6, 35]]]}):
            with self.assertRaisesRegex(ValueError, '23462'):
                skill_terms.compile_hits()

    def test_hp_cap_reduction_uses_the_snapshot_and_is_audited(self):
        b = Battle([dict(uid=4766, moves=[10718, 29045, 29046, 37910])], [4422], audit=True)
        u, v = b.front(0), b.front(1)
        cap = v.maxhp
        with patch.dict(references()['skills'], {'10718': [[38, [27]]]}):
            config = skill_terms.compile_post()
        with patch.object(basic, 'POST', config):
            basic.hit(b, Cast(u, v, u.skills[10718], True))
        self.assertEqual(v.maxhp, cap-27)
        self.assertEqual(b.ledger.report(b)['rules'][-1]['seerapi'],
                         [{'effect_id': 38, 'args': [27]}])

    def test_malformed_entries_never_fall_back_to_guesses(self):
        for sid, entries in ((10716, []), (10716, [[29, [False]]]), (10716, [[29, []]]),
                             (10716, [[29, [50]], [29, [50]]]), (10716, [[43, [50]]]),
                             (20644, [[5, [1, 100, -1]], [5, [1, 100, -1]]]),
                             (20521, [[4, [0, 100, 2]], [4, [6, 100, 2]]]),
                             (20521, [[4, [0, 100, 2]], [4, [1, 100, -2]]]),
                             (10025, [[14, [101]]]), (20309, [[43, [0]]]),
                             (22962, [[43, [3]], [191, [5]]])):
            with self.subTest(sid=sid, entries=entries), patch.dict(references()['skills'], {str(sid): entries}):
                with self.assertRaisesRegex(ValueError, str(sid)):
                    skill_terms.compile_hits()
        with patch.dict(references()['skills'], {'10713': [[31, [3, 2]]]}):
            with self.assertRaisesRegex(ValueError, '10713'):
                skill_terms.compile_preparation()

    def test_missing_conflicting_or_hidden_entries_require_review(self):
        refs = references()
        with patch.dict(refs['skills']):
            del refs['skills']['10716']
            with self.assertRaisesRegex(ValueError, '10716'):
                skill_terms.compile_hits()
        for field in ('conflicts', 'hidden'):
            with patch.dict(refs[field], {'10716': 1}), self.assertRaisesRegex(ValueError, '10716'):
                skill_terms.compile_hits()
