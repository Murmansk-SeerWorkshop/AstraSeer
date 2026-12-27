"""离线检查首批图鉴事实、数值映射、模拟器分流和训练日志。"""
import json
from pathlib import Path
from collections import Counter
import unittest
from legacy.arena import Battle, Unit, RULES, MOVES, set_rules, damage
from data.roster.build_profiles import profiles,KEYS
from data.roster.wiki_data import parse
from legacy.learn import rank

sample=Path(__file__).resolve().parents[2]/'data/roster'/'sample10'
read=lambda name:json.loads((sample/name).read_text(encoding='utf8'))

class ProfileTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(set_rules,None)
        set_rules(sample/'profiles.json')
    def test_rows(self):
        records=read('facts.json')
        self.assertEqual(len(records),10)
        self.assertEqual(len({r['id'] for r in records}),10)
        self.assertEqual(sum(len(r['skills']) for r in records),207)
        self.assertEqual(len({m['id'] for r in records for m in r['skills']}),200)
        self.assertEqual(sum(len(r['souls']) for r in records),11)
        for r in records:
            self.assertEqual(sum(r['stats'].values())+sum(r['bonus'].values()),r['total'])
        extra=next(r for r in records if r['id']==4125)
        self.assertEqual(len(extra['souls']),2)
        self.assertEqual((sum(extra['stats'].values()),sum(extra['bonus'].values())),(745,45))
    def test_build(self):
        records=read('facts.json')
        expected,summary=profiles(records)
        self.assertEqual((expected,summary),(RULES,read('summary.json')))
        self.assertEqual(summary['excluded_zero'],[4661])
        actual=Counter(tuple(u[k] for k in KEYS.values()) for u in RULES['units'])
        vals=Counter(tuple(r['stats'][k] for k in KEYS) for r in records if r['total'])
        self.assertEqual(vals,actual)
        self.assertTrue({r['name'] for r in records}.isdisjoint(u['name'] for u in RULES['units']))
    def test_channels(self):
        u=Unit(dict(RULES['units'][0],atk=120,spa=80))
        v=Unit(dict(RULES['units'][1],spd=160,**{'def':60}))
        self.assertEqual(damage(u,v,dict(power=40,channel='special')),20)
        self.assertEqual(damage(u,v,dict(power=40,channel='physical')),80)
        v.enter()
        self.assertAlmostEqual(v.shield,.22)
    def test_battles(self):
        model=read('weights.json')
        used=set()
        for seed in range(40):
            b=Battle(seed+1720)
            while not b.done:
                actions=[rank(b,s,model)[0][0] for s in (0,1)]
                row=b.record(0,*actions)
                self.assertIn(row['action'],row['legal_actions'])
                self.assertEqual(row['profile'],'numeric-v1')
                used.add(row['action']['kind'])
                b.step(*actions)
                self.assertLessEqual(b.turn,40)
        self.assertEqual(used,{'skill','switch'})
    def test_reject_wrong_name(self):
        with self.assertRaisesRegex(ValueError,'编号或名称不符'):
            parse('<title>A_精灵图鉴-</title>"wgPageName":"精灵:1","wgRevisionId":10',[1,'B','', ''])

if __name__=='__main__':unittest.main()
