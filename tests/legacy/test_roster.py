"""检查数据层、数值练习和引擎之间的对应。无需联网。"""
import json
import unittest
from copy import deepcopy
from pathlib import Path

from legacy.arena import Battle, RULES, MOVES, set_rules
from legacy.learn import rank
from data.roster.import_roster import validate, read, BUNDLE
from data.roster.roster_profiles import profiles, KEYS


class RosterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=read(BUNDLE/'facts.json')
        cls.ref={x['id']:x for x in cls.rows}
        cls.weights=read(BUNDLE/'weights.json')

    def setUp(self):
        self.addCleanup(set_rules,None)
        set_rules(BUNDLE/'profiles.json')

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

    def test_each_mapping(self):
        rules,summary=profiles(self.rows)
        self.assertEqual(rules,RULES)
        self.assertEqual(summary['excluded_zero'],[4661])
        self.assertEqual(len(RULES['units']),119)
        self.assertEqual(set(x['source_id'] for x in RULES['units']),set(self.ref)-{4661})
        for u in RULES['units']:
            r=self.ref[u['source_id']]
            for k,v in KEYS.items():self.assertEqual(r['stats'][k],u[v])
            self.assertEqual(len(set(u['moves'])),4)
            attacks={m['id']:m for m in r['skills']}
            for key in u['moves']:
                m=MOVES[key]
                if 'source_skill_id' not in m: continue
                base=attacks[m['source_skill_id']]
                self.assertEqual((m['pp'],m['priority']),(base['pp'],base['priority']))
                self.assertAlmostEqual(m['accuracy'],1 if base['sure'] else base['accuracy']/100)
                self.assertEqual(m['power'],max(1,round(base['power']*0.32)))
            self.assertTrue(set(u['trait_tags'])<={t for s in r['souls'] for t in s['tags']})

    def test_order(self):
        match=Battle(7,[4766,3311,13311])
        self.assertEqual([u.spec['source_id'] for u in match.teams[0]],[4766,3311,13311])
        for ids in ([4661,3311,13311],[4766,4766,3311],[4766,3311],[0,3311,13311]):
            with self.assertRaises(ValueError):Battle(7,ids)

    def test_play_every_unit(self):
        ids=[u['source_id'] for u in RULES['units']]
        turns=0
        for n,uid in enumerate(ids):
            b=Battle(8300+n,[uid,ids[(n+1)%len(ids)],ids[(n+2)%len(ids)]])
            self.assertEqual(b.front(0).info()['source_id'],uid)
            while not b.done:
                act=[rank(b,s,self.weights)[0][0] for s in (0,1)]
                line=b.record(0,*act)
                self.assertIn(line['action'],line['legal_actions'])
                self.assertEqual(line['profile'],'numeric-v2')
                self.assertLessEqual(b.turn,40)
                b.step(*act)
                turns+=1
        self.assertGreater(turns,len(ids))

if __name__=='__main__':unittest.main()
