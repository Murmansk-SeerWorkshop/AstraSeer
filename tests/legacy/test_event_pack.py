"""事件实验的配置、样本分流、可复现性和实际触发检查。"""
import unittest
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from legacy.arena import set_rules, Battle, MOVES, RULES
from legacy.build_events import PACK, DATA, build, read, templates, save
from legacy.effects import LIMITS, TIMES
from legacy.learn import rank

DEFAULT=PACK/'default'
load=lambda path:json.loads(read(path))

class PackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=load(DATA/'facts.json')
        cls.catalog=templates(load(DEFAULT/'练习模板.json'))
        cls.weights=load(DEFAULT/'weights.json')

    def setUp(self):
        self.addCleanup(set_rules,None)
        set_rules(DEFAULT/'profiles.json')

    def test_rebuild(self):
        rules,audit=build(self.data,self.catalog,read(DEFAULT/'自定义规则.txt'))
        self.assertEqual(rules,RULES)
        self.assertEqual(audit,load(DEFAULT/'audit.json'))
        self.assertEqual(len(audit['entries']),119)
        self.assertEqual(audit['summary']['excluded'],[4661])
        self.assertEqual({t['op'] for x in [*rules['units'],*MOVES.values()] for t in x.get('effects',())},set(LIMITS))
        self.assertTrue(all(u['passive']=={} for u in RULES['units']))

    def test_versions_and_isolated_custom_changes(self):
        patched,view=build(self.data,self.catalog,'3432 版本 2\n4766 技能3 命中后，对敌造成6点固定伤害\n4766 技能3 命中后，清除敌方强化\n4766 被动 无')
        rows={r['sample']:r for r in view['entries']}
        self.assertEqual(rows[3432]['passive_ref'],2150)
        self.assertFalse(rows[4766]['passive']['lines'])
        item=next(x for x in patched['units'] if x['source_id']==4766)
        skill=item['moves'][2]
        self.assertEqual(len(patched['moves'][skill]['effects']),2)
        self.assertEqual(sum(skill in u['moves'] for u in patched['units']),1)
        self.assertNotIn(skill,MOVES)

    def test_unknown_text_is_atomic(self):
        with TemporaryDirectory() as root:
            path=Path(root)
            bad=path/'custom.txt'
            bad.write_text('4766 技能1 命中后，清除敌方强化\n4766 技能1 命中后，清除敌方强化再连击\n4661 版本 1',encoding='utf8')
            with self.assertRaisesRegex(ValueError,'第 2 行'):
                save(DATA/'facts.json',DEFAULT/'练习模板.json',bad,path/'new')
            self.assertFalse((path/'new').exists())
            config=load(DEFAULT/'profiles.json')
            config['units'][0]['effects'][0]['op']='???'
            (path/'bad.json').write_text(json.dumps(config))
            with self.assertRaises(ValueError):set_rules(path/'bad.json')
            self.assertEqual(RULES,load(DEFAULT/'profiles.json'))

    def test_start_resolved_once_before_decision(self):
        config,_=build(self.data,self.catalog,'4766 被动 回合开始时，自身获得8点护盾')
        with TemporaryDirectory() as d:
            p=Path(d)/'config.json'
            p.write_text(json.dumps(config))
            set_rules(p)
        b=Battle(13,[4766,4950,3788])
        self.assertEqual(b.front(0).barrier,8)
        initial=b.rng.getstate()
        for _ in range(3):rank(b,0,self.weights)
        self.assertEqual(b.rng.getstate(),initial)
        b.step('skill:'+b.front(0).spec['moves'][2],'switch:1')
        self.assertEqual(b.front(0).barrier,16)
        self.assertEqual([e['turn'] for e in b.last_events if e['event']=='start' and e['side']==0],[2])

    def test_every_sample_and_timing(self):
        ids=[u['source_id'] for u in RULES['units']]
        timings=Counter()
        for i,uid in enumerate(ids):
            b=Battle(i+9492,[uid,ids[(i+1)%119],ids[(i+2)%119]])
            timings.update(e['event'] for e in b.entry_events if e['status']=='生效')
            while not b.done:
                state=b.rng.getstate()
                a=[rank(b,n,self.weights)[0][0] for n in (0,1)]
                self.assertEqual(state,b.rng.getstate())
                row=b.record(0,*a)
                self.assertNotIn('resolution',row['state'])
                self.assertIn(row['action'],row['legal_actions'])
                b.step(*a)
                timings.update(e['event'] for e in b.last_events if e['status']=='生效')
                for team in b.teams:
                    for u in team:
                        self.assertTrue(0<=u.hp<=u.maxhp and 0<=u.barrier<=u.maxhp and min(u.pp.values())>=0)
        self.assertEqual(set(timings),set(TIMES))

if __name__=='__main__':unittest.main()
