"""Validate replay timestamps, captured readings and offline viewer assets."""
from pathlib import Path
from collections import Counter
import json, unittest
from replays import make_view

BASE=Path(__file__).resolve().parents[2]
DIR=BASE/'replays'
EXT=DIR/'holdout'
read=make_view.read
def lines(folder,name):
    return list(map(json.loads,(folder/(name+'.jsonl')).read_text(encoding='utf8').splitlines()))

class Observations(unittest.TestCase):
    def test_creator_and_split(self):
        self.assertEqual([len(read(folder/'sources.json')) for folder in (DIR,EXT)],[6,1])
        seen=set()
        for folder in (DIR,EXT):
            sources=read(folder/'sources.json')
            report=read(folder/'extract_log.json')
            self.assertEqual(sum(x['n_preview'] for x in sources),report['samples'])
            for x in sources:
                self.assertEqual((x['author'],x['author_uid']),('不要脸的狗子',287935100))
                self.assertIn('直播回放',x['title'])
                self.assertNotIn('官方',x['title'])
                self.assertNotIn((x['bvid'],x['part']),seen)
                seen.add((x['bvid'],x['part']))
            for g in read(folder/'games.json'):
                self.assertEqual(g['split'],'external' if folder==EXT else 'holdout' if g['date']=='2026-10-18' else 'fit')
                self.assertIn((g['bvid'],g['draft']['part']),seen)
                self.assertLess(g['draft']['second'],g['start']['second'])
        self.assertEqual(len({x for x,j in seen}),5)
        self.assertEqual(read(EXT/'extract_log.json')['with_existing_marks'],[])

    def test_consistency(self):
        for folder,counts in [(DIR,(91,2840,1574,838,4786,2745)),(EXT,(19,679,405,243,1100,651))]:
            games=read(folder/'games.json')
            turns=lines(folder,'turns')
            pairs=lines(folder,'pairs')
            frames=lines(folder,'frames')
            self.assertEqual((len(games),len(turns),sum(bool(t['state']) for t in turns),len(pairs),len(frames),sum(t['n_clear']>0 for t in turns)),counts)
            timelines={(x['game'],x['turn']):x for x in turns}
            byframe={(x['game'],x['part'],x['frame']):x for x in frames}
            self.assertEqual(len(byframe),len(frames))
            self.assertEqual(len(timelines),len(turns))
            self.assertEqual(sum(bool(x['transition']) for x in turns),len(pairs))
            self.assertEqual(len({(x['game'],x['turn']) for x in pairs}),len(pairs))
            for g in games:
                items=[timelines[g['game'],t] for t in range(1,g['timeline_max']+1)]
                self.assertEqual(sum(bool(t['state']) for t in items),g['snapshots'])
                self.assertEqual(sum(bool(t['transition']) for t in items),g['pairs'])
                self.assertEqual(sum(len(t['banners']) for t in items),g['banners'])
            for t in turns:
                self.assertIsNone(t['player_action']);self.assertIsNone(t['opponent_action'])
                self.assertEqual(t['code']=='gap',t['ref'] is None)
                self.assertEqual(t['code'] in ('timer','waiting'),bool(t['state']))
                if t['state']:
                    for s in 'LR':self.assertTrue(1<=t['state'][s]['hp_pct']<=100)
            for row in pairs:
                k=row['game']
                a,b=timelines[k,row['turn']],timelines[k,row['turn']+1]
                self.assertEqual((a['ref']['part'],b['ref']['part']),(row['part'],row['part']))
                self.assertEqual((a['ref']['second'],b['ref']['second']),(row['start_s'],row['next_s']))
                self.assertTrue(4<=row['next_s']-row['start_s']<=26)
                for t in (a,b):
                    f=byframe[k,t['ref']['part'],t['ref']['frame']]
                    self.assertTrue(f['legible'] and f['eligible'])
                    self.assertEqual(f['local'],t['turn'])
                    self.assertEqual(t['split'],row['split'])
                for s in 'LR':
                    self.assertEqual(row[s],a['state'][s]['hp_pct'])
                    self.assertEqual(row[s+'_next'],b['state'][s]['hp_pct'])
                    tr=a['transition'][s]
                    self.assertEqual(row[s+'_change'],tr['portrait']=='changed')
                    self.assertEqual(tr['delta_pp'],None if row[s+'_change'] else row[s+'_next']-row[s])

    def test_evidence_and_missing(self):
        book={r['id']:{s['id'] for s in r['skills']} for r in read(BASE/'data/roster/ranked120/facts.json')}
        for folder in (DIR,EXT):
            turns={(r['game'],r['turn']):r for r in lines(folder,'turns')}
            cues=lines(folder,'cues')
            menu={(m['game'],m['turn']):m for m in lines(folder,'panels')}
            for r in cues:
                self.assertIsNone(r['action'])
                t=turns[r['game'],r['turn']]
                if r['kind']=='skill_strip':
                    self.assertIn(r['skill_candidate'],book[r['actor_candidate']])
                    self.assertEqual(t['state'][r['side']]['id_candidate'],r['actor_candidate'])
                    self.assertGreater(r['event_second'],r['second'])
                    self.assertTrue(any(b['skill_candidate']==r['skill_candidate'] for b in t['banners']))
                else:
                    self.assertEqual(t['transition'][r['side']]['portrait'],'changed')
                    if r['possible_slot']:
                        self.assertEqual(r['side'],'L')
                        self.assertIn(r['possible_slot'],menu[r['game'],r['turn']]['visible_bar_slots'])
                    if r['former_seen_again_turn']:
                        self.assertGreater(r['former_seen_again_turn'],r['turn']+1)
                        self.assertEqual(turns[r['game'],r['former_seen_again_turn']]['state'][r['side']]['portrait'],t['state'][r['side']]['portrait'])
            for b in lines(folder,'banners')+lines(folder,'auto_strips'):
                self.assertIn(b['skill_candidate'],book[b['actor_candidate']])
        self.assertEqual(sum(1 for d in (DIR,EXT) for r in lines(d,'cues') if r.get('possible_slot') and r['former_seen_again_turn']),50)
        self.assertEqual(sum(t['turn_hint'] is None for t in lines(DIR,'banners')),10)
        self.assertEqual(len(lines(DIR,'banners')),281)
        self.assertEqual(len(lines(EXT,'auto_strips')),20)
        self.assertEqual(sum(r['kind']=='skill_strip' for r in lines(DIR,'cues')),87)

    def test_blind_audit(self):
        obs=read(DIR/'review.json')
        self.assertEqual(len({r['game'] for r in obs}),48)
        self.assertEqual(sum(abs(a-b)<=5 for r in obs for a,b in zip(r['visual_pct'],r['estimated_pct'])),191)
        self.assertEqual(sum(r['visual_changed']==r['estimated_changed'] for r in obs),48)
        self.assertEqual(sum(not r['visual_turn_unsure'] for r in obs),42)
        self.assertEqual(sum(not r['visual_turn_unsure'] and r['turn']==r['visual_turn'] for r in obs),41)
        self.assertEqual(Counter(r['game'][:4]=='1018' for r in obs),{True:24,False:24})

    def test_dashboard_matches_rows(self):
        page=(DIR/'逐回合核对.html').read_text(encoding='utf8')
        self.assertEqual(make_view.render([DIR,EXT]),page)
        d=json.loads(page.split('id="payload">')[1].split('</script>')[0])
        self.assertEqual(len(d['timeline']),3519)
        self.assertEqual(len(d['games']),110)
        self.assertEqual(set(d), {'parts', 'games', 'timeline', 'units', 'skills', 'pool'})
        self.assertEqual(set(d['pool']), {'candidates'})
