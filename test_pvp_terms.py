"""Client-derived references are data, not an executable battle engine."""
import json
import unittest
from fractions import Fraction
from pvp.catalog import ADDITIONS, DEFAULT, data, skill


class TermIndex(unittest.TestCase):
    def test_disputed_id_keeps_both_sources_visible(self):
        from pvp.terms import explain
        text = explain('skill', 38236)
        for name in ('混色','太息','冲突','450','683','118'):
            self.assertIn(name, text)

    def test_all_default_skills_including_advances_have_effects_in_order(self):
        missing = [(uid, sid) for uid, mids in DEFAULT.items() for sid in mids
                   if not next(s for s in data()[uid]['skills'] if s['id'] == sid).get('effect_ids')]
        self.assertEqual(missing, [])
        self.assertEqual(next(s for s in data()[3311]['skills'] if s['id']==38633)['effect_ids'],
                         [1774, 1756, 868, 2611])

    def test_skill_soul_and_glossary_numbers_have_separate_namespaces(self):
        from pvp.terms import references, explain
        refs = references()
        self.assertEqual(refs['skills']['38567'][1], [2588, [200, 1, 25, 100]])
        self.assertEqual(refs['souls']['2149'], [2552, [1, 0]])
        self.assertEqual(refs['souls']['2098'][0], 2513)
        self.assertIn('skill_effect_type/2588', explain('skill', 38567))
        self.assertIn('钺·破夜黎明', explain('skill', 38567))
        self.assertIn('eid_effect/2552', explain('soul', 2149))
        self.assertIn('帝皇之戎', explain('eid', 2552))
        self.assertIn('glossary_entry/523', explain('glossary', 523))
        self.assertIn('38567', explain('effect', 2588))
        with self.assertRaises(ValueError):
            explain('skill', 9999999)

    def test_all_catalog_references_match_snapshot(self):
        # Read the BWIKI-derived rows before catalog.data overlays the
        # SeerAPI metadata, so this is an independent cross-check.
        from pvp.terms import ROOT, references
        refs = references()
        original = json.loads((ROOT/'facts.json').read_text(encoding='utf8'))
        moves = 0
        for row in original:
            if row['id'] not in DEFAULT:
                continue
            for move in row['skills']:
                moves += 1
                ids = [pair[0] for pair in refs['skills'][str(move['id'])]]
                self.assertEqual(ids, move.get('effect_ids') or [], move['id'])
                m = skill(row['id'], move['id'])
                self.assertEqual((m.name, m.power, m.pp, m.priority, m.accuracy, m.crit, m.sure),
                                 (move['name'], move['power'], move['pp'], move['priority'],
                                  move['accuracy']/100, float(Fraction(move['crit'] or '0')), move['sure']))
                self.assertEqual((m.attack, m.special), (move['kind'] != '属性攻击', move['kind'] == '特殊攻击'))
                if m.attack:
                    self.assertEqual(m.element, move['element'].removesuffix('系'))
            for soul in row['souls']:
                self.assertEqual(refs['souls'][str(soul['id'])][0], soul['effect_id'])
        self.assertEqual(moves, 477)

    def test_advance_moves_missing_from_original_catalog(self):
        from pvp.terms import references
        expected = {
            38633: [1774, 1756, 868, 2611], 29506: [191, 2616, 2615, 2613, 2617],
            29507: [2621, 1065, 681, 843, 2618], 38634: [2603, 2614, 2612, 417, 1307, 2620],
            38635: [2610, 2468, 43], 29465: [1001, 971, 871, 2578, 843],
            38551: [928, 426, 2579], 38552: [881, 2504, 2001, 1232, 2577],
            38553: [760, 1061, 2590, 1040],
        }
        self.assertEqual({sid for moves in ADDITIONS.values() for sid, *_ in moves}, set(expected))
        for sid, effects in expected.items():
            self.assertEqual([e for e, _ in references()['skills'][str(sid)]], effects)
