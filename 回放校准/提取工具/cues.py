"""分离画面证据、未来可见信息与玩家实际意图。所有 cue 都不等于动作标签。"""
import numpy as np
from collections import Counter
if __package__:
    from . import records
else:
    import records

def evidence(games,turns,pairs,banners,sources,w,windows):
    index={(r['game'],r['turn']):r for r in turns}
    lookup={(s['bvid'],s['part']):p for p,s in sources.items()}
    scenes=[];menus=[];cards={};cues=[]
    def at(r):
        return lookup[r['bvid'],r['ref']['part']],r['ref']['frame']
    marked={(b['bvid'],b['part'],b['frame'],b['side']) for b in banners}
    for g,window in zip(games,windows.values()):
        for p,i in window:
            z=w[p]
            if z['code'][i] or not records.clear(p,i):continue
            for s,side in enumerate('LR'):
                value=z['strips'][i,s]
                if value<.46 or (g['bvid'],sources[p]['part'],i,side) in marked:continue
                scenes.append(dict(game=g['game'],bvid=g['bvid'],side=side,part=sources[p]['part'],frame=i,
                      second=int(z['seconds'][i]),turn_hint=int(z['turn'][i]),strip_score=round(float(value),4)))
    for r in turns:
        if not r['state']:continue
        p,i=at(r)
        here=dict(game=r['game'],turn=r['turn'],split=r['split'],bvid=r['bvid'],**r['ref'])
        if i in w[p]['roster']:
            fall,active,face=w[p]['roster'][i]
            cards[r['game'],r['turn']]=(active,face)
            to_slots=lambda m:[int(s+1) for s in np.flatnonzero(m)]
            menus.append(dict(**here,visible_bar_slots=to_slots(active),defeat_mark_slots=to_slots(fall)))
        for b in r['banners']:
            s=b['side']
            if b['part']!=r['ref']['part'] or not 0<b['second']-r['ref']['second']<=24:continue
            if b['actor_candidate']!=r['state'][s]['id_candidate']:continue
            cues.append(dict(**here,side=s,kind='skill_strip',actor_candidate=b['actor_candidate'],
                         skill_candidate=b['skill_candidate'],event_second=b['second'],event_frame=b['frame'],
                         paired=bool(r['transition']),action=None))
        if not r['transition']:continue
        later=index[r['game'],r['turn']+1]
        for side in 'LR':
            if r['transition'][side]['portrait']!='changed':continue
            old=r['state'][side];new=later['state'][side]
            first_return=None
            for k in range(r['turn']+2,51):
                item=index.get((r['game'],k))
                if not item:break
                if item['state'] and item['state'][side]['portrait']==old['portrait']:
                    first_return=k;break
            opened=(r['game'],r['turn']) in cards if side=='L' else None
            slot=None
            if opened:
                active,face=cards[r['game'],r['turn']]
                key,j=at(later)
                raw=face@w[key]['f'][j,0]
                prev=face@w[p]['f'][i,0]
                arg=int(raw.argmax())
                if (active[arg] and raw[arg]>=.72 and raw[arg]-np.sort(raw)[-2]>=.18 and
                    raw[arg]-prev[arg]>=.17):
                    slot=arg+1
            cues.append(dict(**here,side=side,kind='portrait_change',actor_candidate=old['id_candidate'],
                          next_candidate=new['id_candidate'],event_second=later['ref']['second'],event_frame=later['ref']['frame'],
                          roster_visible=opened,possible_slot=slot,former_seen_again_turn=first_return,action=None))
    records.lines('cues.jsonl',cues)
    records.lines('panels.jsonl',menus)
    records.lines('unverified_strips.jsonl',scenes)
    counts=dict(skill_strip=sum(c['kind']=='skill_strip' for c in cues),
                paired_skill_strip=sum(bool(c.get('paired')) for c in cues),panels=len(menus),unverified_strips=len(scenes),
                portrait_change=sum(c['kind']=='portrait_change' for c in cues),
                former_seen_again=sum(bool(c.get('former_seen_again_turn')) for c in cues),
                panel_match=sum(bool(c.get('possible_slot')) for c in cues),
                panel_match_and_return=sum(bool(c.get('possible_slot') and c.get('former_seen_again_turn')) for c in cues))
    print('核对线索',counts)
    return counts
