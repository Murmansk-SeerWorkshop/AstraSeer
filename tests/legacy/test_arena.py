"""命令行运行 python3 -m unittest -v test_arena。所有预期只针对随附的原创配置。"""
import json
import random
import unittest
from io import StringIO
from pathlib import Path

from legacy.arena import Battle, Unit, RULES, MOVES, factor
from legacy import learn


def arranged(left=0, right=1):
    b=Battle(1234)
    for s,i in enumerate([left,right]):
        ids=[i]+[j for j in range(6) if j!=i][:2]
        b.teams[s]=[Unit(RULES['units'][j]) for j in ids]
        b.front(s).enter()
    return b


class Mechanics(unittest.TestCase):
    def test_priority_beats_speed(self):
        b=arranged(1,0)
        b.front(1).hp=1
        b.step('skill:急流','skill:日弧')
        self.assertEqual(b.front(0).hp,133)
        self.assertEqual(b.teams[1][0].pp['日弧'],MOVES['日弧']['pp'])
        self.assertEqual(b.index[1],1)  # 阵亡补位不占下一次决策。

    def test_speed_breaks_priority_tie(self):
        b=arranged(1,0)
        b.front(0).hp=b.front(1).hp=1
        b.step('skill:悬瀑','skill:日弧')
        self.assertEqual(b.teams[0][0].hp,0)
        self.assertEqual(b.index[1],0)

    def test_switch_first(self):
        b=arranged(1,2)
        old=b.front(0)
        old.boost=2
        b.step('switch:1','skill:叠叶')
        self.assertEqual((old.hp,old.boost),(133,0))
        self.assertEqual(b.front(0).name,'灯翼蛾')
        self.assertEqual(b.front(0).hp,106-round(38*0.7*104/90))

    def test_control_and_immunity(self):
        b=arranged(2,3)
        b.rng=random.Random(5)
        # 固定测试命中，避免把未命中误判为免控。
        b.rng.random=lambda:0.2
        b.step('skill:藤结','skill:日弧')
        self.assertEqual(b.front(0).hp,119)
        self.assertEqual(b.front(1).pp['日弧'],7)
        b.front(1).immune=1
        b.step('skill:藤结','skill:日弧')
        self.assertLess(b.front(0).hp,119)
        self.assertEqual(b.front(1).immune,0)

    def test_pp_and_invalid(self):
        b=arranged()
        b.front(0).pp={k:0 for k in b.front(0).pp}
        self.assertEqual(b.actions(0)[0],'skill:空手')
        with self.assertRaises(ValueError):b.step('skill:飞芒','skill:悬瀑')
        self.assertEqual(b.turn,1)

    def test_passives_and_purge(self):
        b=arranged(0,1)
        b.front(1).hp=100
        b.step('skill:积光','skill:归潮')
        self.assertEqual((b.front(0).boost,b.front(0).immune),(0,1))
        self.assertEqual(b.front(1).hp,105)

    def test_legal_and_no_read_ahead(self):
        b=arranged()
        state=b.rng.getstate()
        a=b.actions(0)[0]
        before=b.record(0,a,b.actions(1)[0])
        after=b.record(0,a,b.actions(1)[-1])
        self.assertEqual(before['state'],after['state'])
        self.assertIn(before['action'],before['legal_actions'])
        self.assertNotIn('opp_action',before['state'])
        self.assertEqual(b.features(0,a),b.features(0,a))
        self.assertEqual(b.rng.getstate(),state)
        b.step(a,b.actions(1)[0])
        self.assertEqual(before['state']['my_team'][0]['pp']['日弧'],7)

    def test_selfplay(self):
        stream=StringIO()
        params,n=learn.train(20,123,stream)
        self.assertEqual((params,n),learn.train(20,123))
        self.assertEqual(len(stream.getvalue().splitlines()),n)
        for line in stream.getvalue().splitlines():
            row=json.loads(line)
            self.assertIn(row['action'],row['legal_actions'])
            self.assertIn('reward',row)
            self.assertNotIn('reward',row['state'])

    def test_episodes(self):
        weights=json.loads((Path(__file__).resolve().parents[2]/'legacy/weights.json').read_text(encoding='utf8'))
        choices=set()
        for seed in range(50):
            b=Battle(seed)
            while not b.done:
                moves=[learn.rank(b,i,weights)[0][0] for i in (0,1)]
                choices.update(a.split(':')[0] for a in moves)
                b.step(*moves)
                self.assertLessEqual(b.turn,RULES['turn_limit'])
                for team in b.teams:
                    for x in team:
                        self.assertTrue(0<=x.hp<=x.maxhp)
                        self.assertTrue(all(p>=0 for p in x.pp.values()))
            self.assertEqual(b.actions(0),[])
        self.assertEqual(choices,{'skill','switch'})

if __name__=='__main__':unittest.main()
