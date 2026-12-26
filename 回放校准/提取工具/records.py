"""将稀疏观测整理为可审计的逐回合记录。每次使用独立进程运行一批。"""
import json
import numpy as np
from collections import defaultdict,Counter
from pathlib import Path

def run(folder,timelines,windows,metadata,labels):
    global q,seq,sources,out,banners,identity
    q,seq,sources,out=timelines,windows,metadata,folder
    identity=labels
    banners={(p,int(i)):v for p,z in labels.items() for i,v in z.get('banners',{}).items()}
    return parse()

def raw_role(p,i,s):
    return identity[p].get('ids',{}).get(str(i),[None,None])[s]

def write(path,body):
 (out/path).write_text(json.dumps(body,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf8')
def lines(path,body):
 (out/path).write_text(''.join(json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n' for x in body),encoding='utf8')
def red(p,i,s):
    w=q[p]
    edge,agree,lo,hi,top,bottom,_=w['hp'][i,s]
    if agree<.8 or hi-lo>6 or abs(top-bottom)>5:return None
    # 140px nominal extent with +/-2 pixels frame trim.
    return 100 if edge>=138 else int(round(edge*100/140))
def clear(p,i):
    w=q[p]
    return bool(w['score'][i]>=.68 and w['clar'][i]>=.62 and w['conf'][i]>=.80 and w['support'][i]>=-1.1)
def good(p,i):
    w=q[p]
    if not clear(p,i) or not w['code'][i] or min(w['q'][i])<=15:return False
    return bool(w['score'][i]>.77 and w['anch'][i]>=.68 and w['clock'][i,1]>=.84 and all(red(p,i,s) for s in range(2)))
def snapshot(p,i):
    return {'part':sources[p]['part'],'second':int(q[p]['seconds'][i]),'frame':i}
def face(p,i,h,j,s):
    same=q[p]['f'][i,s]@q[h]['f'][j,s]
    a=raw_role(p,i,s);b=raw_role(h,j,s)
    if same>=.9:
        return 'same' if not (a and b and a!=b) else 'ambiguous'
    if same<=.68:
        return 'changed' if not (a and b and a==b) else 'ambiguous'
    return 'ambiguous'
def conflict(candidates):
    if len(candidates)<2:return False
    p,i=candidates[0]
    for h,j in candidates[1:]:
        if any(face(p,i,h,j,s)!='same' or abs(red(p,i,s)-red(h,j,s))>3 for s in range(2)):return True
    return False
def get_obs_frames(game,picks):
    records=[]
    for p,i in picks:
        w=q[p];label=int(w['turn'][i])
        codes=int(w['code'][i])
        rawhp=[red(p,i,s) for s in range(2)]
        where='other'
        if codes:
            where='waiting' if codes==11 else 'timer'
            if not all(rawhp):where='empty_or_obscured'
        if banners.get((p,i)):where='banner'
        records.append(dict(game=game,**snapshot(p,i),turn_hint=label,local=int(w['one'][i]) if w['clar'][i]>.55 else None,
                sequence_score=round(float(w['conf'][i]),4),legible=clear(p,i),screen=where,clock_s=codes if 0<codes<11 else None,
                bar_pct=rawhp if where not in ('banner','other') and clear(p,i) else None,eligible=good(p,i)))
    return records
def parse():
    G=[];rows=[];frames=[];pairs=[];all_events=[]
    active=Counter();totalcounts=Counter()
    for key,picks in seq.items():
        p0,k0=picks[0]
        p1,k1=picks[-1]
        src=sources[p0];date=src['date']
        bucket=src['split']
        seg=defaultdict(list)
        for p,i in picks:seg[int(q[p]['turn'][i])].append((p,i))
        active[date]+=1
        gd=(date[5:] if len({s['date'][:4] for s in sources.values()})==1 else date).replace('-','')+'-'+str(active[date]).zfill(2)
        bpi=max(range(max(0,k0-15),k0),key=lambda u:float(q[p0]['bp'][u]))
        censor=bool(k1==len(q[p1]['turn'])-1)
        loc=dict(game=gd,date=date,bvid=src["bvid"],split=bucket)
        traces=get_obs_frames(gd,picks);frames.extend(traces)
        team=[[],[]];rounds=[];ptr={}
        before=len(pairs)
        for t in range(1,max(seg)+1):
            clips=seg.get(t,[])
            hits=[(p,i) for p,i in clips if clear(p,i)]
            ev=[]
            for p,i in clips:
                for event in banners.get((p,i),[]):
                    all_events.append(dict(game=gd,bvid=sources[p]['bvid'],turn_hint=t if clear(p,i) else None,**event))
                    if clear(p,i):ev.append(event)
            eligible=[(p,i) for p,i in clips if good(p,i)]
            risk=conflict(eligible)
            pending=sorted(eligible,key=lambda z:(q[z[0]]['code'][z[1]]==11, -float(q[z[0]]['clock'][z[1],1])))
            code='gap' if not clips else 'unclear_turn' if not hits else 'no_decision'
            if any(q[p]['code'][i] for p,i in hits) and not eligible: code='unclear_state'
            state=None
            reveal=pending[0] if pending else hits[0] if hits else clips[0] if clips else None
            if risk:code='state_conflict'
            elif pending:
                p,i=pending[0];w=q[p];code='waiting' if w['code'][i]==11 else 'timer'
                ptr[t]=(p,i)
                state={}
                for s,side in enumerate('LR'):
                    unit=raw_role(p,i,s)
                    match=None;v=w['f'][i,s]
                    for tkn,(a,b) in enumerate(team[s],1):
                        if face(p,i,a,b,s)=='same':
                            match=tkn;break
                    if match is None:
                        team[s].append((p,i));match=len(team[s])
                    state[side]=dict(portrait=side+str(match),id_candidate=unit,hp_pct=red(p,i,s))
            nxt=dict(**loc,turn=t,code=code,ref=snapshot(*reveal) if reveal else None,n_frames=len(clips),n_clear=len(hits),state=state,banners=ev,player_action=None,opponent_action=None,transition=None)
            rounds.append(nxt)
        for t,(p,i) in ptr.items():
            if t+1 not in ptr:continue
            h,j=ptr[t+1]
            # Require agreement with raw digit recognition at both endpoints (time smoothing alone never qualifies).
            if any(int(q[f]['one'][k])!=l or q[f]['conf'][k]<.88 or q[f]['runner'][k]<.24 for (f,k,l) in [(p,i,t),(h,j,t+1)]):continue
            if p!=h:continue
            if not 4<=int(q[h]['seconds'][j]-q[p]['seconds'][i])<=26:continue
            rel=[face(p,i,h,j,s) for s in range(2)]
            if 'ambiguous' in rel:continue
            tr={}
            for s,side in enumerate('LR'):
                a=red(p,i,s);b=red(h,j,s)
                tr[side]=dict(portrait=rel[s],delta_pp=b-a if rel[s]=='same' else None)
            rounds[t-1]['transition']=tr
            pairs.append(dict(**loc,turn=t,part=sources[p]['part'],start_s=int(q[p]['seconds'][i]),next_s=int(q[p]['seconds'][j]),phase=rounds[t-1]['code'],next_phase=rounds[t]['code'],L=red(p,i,0),R=red(p,i,1),L_next=red(h,j,0),R_next=red(h,j,1),L_change=tr['L']['portrait']=='changed',R_change=tr['R']['portrait']=='changed'))
        item=dict(**loc,draft=snapshot(p0,bpi),start=snapshot(p0,k0),end=snapshot(p1,k1),clipped_end=censor,observed_max=max((r['turn'] for r in rounds if r['n_clear']),default=0),timeline_max=max(seg),confirmed=sum(r['n_clear']>0 for r in rounds),snapshots=len(ptr),pairs=len(pairs)-before,banners=sum(len(r['banners']) for r in rounds))
        G.append(item)
        rows.extend(rounds)
        totalcounts.update(j['code'] for j in rounds)
    print('game',len(G),'turns',len(rows),'frames',len(frames),'pairs',len(pairs),'banners',len(all_events),sum(len(r['banners']) for r in rows))
    print(totalcounts)
    for date in active:
        grp=[r for r in G if r['date']==date]
        print(date,len(grp),{k:sum(r[k] for r in grp) for k in ['timeline_max','confirmed','snapshots','pairs','banners']})
    print('已有身份标记',sum(bool(x['state'][s]['id_candidate']) for x in rows if x['state'] for s in 'LR'),'/',sum(bool(x['state']) for x in rows)*2)
    write('sources.json',[{k:v for k,v in src.items() if k!='split'} for src in sources.values()])
    write('games.json',G)
    for f,v in [('turns',rows),('frames',frames),('pairs',pairs),('banners',all_events)]:lines(f+'.jsonl',v)
    return G,rows,pairs,all_events
