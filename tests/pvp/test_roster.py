"""检查双榜图鉴数据完整性。无需联网。"""
import json
import unittest
from copy import deepcopy
from data.roster.import_roster import validate, read, BUNDLE


class RosterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=read(BUNDLE/'facts.json')
        cls.ref={x['id']:x for x in cls.rows}

    def test_input(self):
        self.assertEqual(validate(self.rows),'2026-12-25')
        self.assertEqual(len(self.ref),120)
        self.assertEqual(sum(len(x['skills']) for x in self.rows),2369)
        self.assertEqual(len({m['id'] for x in self.rows for m in x['skills']}),1955)
        self.assertEqual(sum(len(x['souls']) for x in self.rows),155)
        self.assertEqual([s['id'] for s in self.ref[3432]['souls']],[748,2150])
        self.assertEqual(self.ref[5000]['stats']['体力'],180)
        self.assertEqual(self.ref[3311]['base_total'],726)
        self.assertEqual(self.ref[13311]['base_total'],800)
        self.assertEqual((self.ref[4125]['base_total'],self.ref[4125]['total']),(745,790))
        for r in self.rows:
            for m in r['skills']:
                self.assertIsInstance(m['sure'],bool)
                self.assertIsInstance(m['accuracy'],int)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):validate(self.rows[:-1]+[self.rows[0]])
        rows=deepcopy(self.rows)
        rows[0]['base_total']+=1
        with self.assertRaises(ValueError):validate(rows)
