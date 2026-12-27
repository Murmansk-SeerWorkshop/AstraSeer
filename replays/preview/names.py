"""新回放的名称仅用于查找和复核，在生成连续状态之后附加。"""
from pathlib import Path
from functools import lru_cache
from glob import glob
import json
import numpy as np
from PIL import Image,ImageDraw,ImageFont
if __package__:
    from .vision import norm
    from . import records
else:
    from vision import norm
    import records

HERE=Path(__file__).resolve().parent
FACTS=HERE.parent.parent/'data/roster/ranked120/facts.json'

def identity(f,q):
    # Classifier logits in an 80-dimensional projection, with rejection for unknown appearances.
    with np.load(HERE/'identity.npz',allow_pickle=False) as model:
        labels=model['classes']
        centers=model['weight']
    rng=np.random.default_rng(482158)
    weight=rng.standard_normal((f.shape[-1],80)).astype('float32')
    v=f.reshape(-1,f.shape[-1])@weight
    v/=np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-5)
    logits=v@centers.T
    order=np.sort(logits,axis=1)
    valid=(order[:,-1]>.93)&(order[:,-1]-order[:,-2]>.065)&(q.reshape(-1)>15)
    return np.where(valid,labels[logits.argmax(axis=1)],0).reshape(len(f),2)

def fonts(extra=None):
    if extra:return [(str(extra),0)]
    import os
    if os.name=='nt':
        folder=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
        return [(str(folder/name),0) for name in ('msyh.ttc','simhei.ttf') if (folder/name).is_file()]
    f=[('/System/Library/Fonts/STHeiti Medium.ttc',1),('/System/Library/Fonts/Hiragino Sans GB.ttc',2)]
    f.extend((name,11) for name in sorted(glob('/System/Library/AssetsV2/com_apple_MobileAsset_Font8/*/AssetData/PingFang.ttc'))[:1])
    output=[]
    for path,index in f:
        try:ImageFont.truetype(path,64,index=index)
        except OSError:continue
        output.append((path,index))
    return output

def textimg(name,font,ww=56,dot=16):
    pos=0
    im=Image.new('L',(1600,100),0)
    ctx=ImageDraw.Draw(im)
    for char in name:
        step=dot if char=='·' else ww if ord(char)>255 else 32
        b=font.getbbox(char);m=font.getbbox('国')
        ctx.text((pos+step/2-(b[2]+b[0])/2,50-(m[1]+m[3])/2),char,font=font,fill=255)
        pos+=step
    return im.crop((0,0,pos,100))

def qshape(v):
    c=v.astype('float32')-v.mean(axis=1,keepdims=True)
    c=np.maximum(c,0)
    z=np.maximum(0,v-np.quantile(v,.35,axis=(1,2),keepdims=True))
    return np.concatenate((norm(c)*.48,norm(z)*.72,norm(z[:,:,1:]-z[:,:,:-1])*.5),axis=1)

def glyph_matcher(fontlist):
    book={d['id']:d['skills'][-12:] for d in json.loads(FACTS.read_text(encoding='utf8'))}
    @lru_cache(maxsize=6)
    def make_bank(uid,side):
        terms=book[uid]
        units=[]
        for fpath,num in fontlist:
            font=ImageFont.truetype(fpath,64,index=num)
            for wd in (64,68):
                for t in terms:
                    im=textimg(t['name'],font,ww=wd,dot=20)
                    for dx in (-2,2):
                        tile=Image.new('L',(8*59,8*11),0)
                        tile.paste(im,(tile.width-im.width-3+dx if side else 3+dx,-6))
                        units.append(np.asarray(tile.resize((59,11),Image.Resampling.LANCZOS)))
        return terms,qshape(np.stack(units)).T
    def score(src,uid,side):
        if len(book.get(uid,()))<2:return None
        terms,bank=make_bank(uid,side)
        src=src.astype('float32')
        r=src[:,:,0]*.63+src[:,:,1]*.30+src[:,:,2]*.07
        windows=[]
        for a in range(8,12):
            for offset in range(13,40):
                x=138-offset-59 if side else offset
                windows.append(r[a:a+11,x:x+59])
        z=(qshape(np.stack(windows))@bank).reshape(len(windows),-1,len(terms),2).max(axis=3).mean(axis=1)
        sim=z.max(axis=0)
        first,second=np.argsort(-sim)[:2]
        if sim[first]<.46 or sim[first]-sim[second]<.045:return None
        return dict(skill_candidate=terms[first]['id'],text_score=round(float(sim[first]),3),margin=round(float(sim[first]-sim[second]),3))
    return score

def annotate(content,sources,data,windows,marks,font=None,skip=False):
    roles={};batches=[]
    for p,z in data.items():
        if marks[p] or skip:continue
        roles[p]=identity(z['f'],z['q'])
    slots={(s['bvid'],s['part']):p for p,s in sources.items()}
    for row in content[1]:
        if not row['state']:continue
        src=slots[row['bvid'],row['ref']['part']]
        if src not in roles:continue
        for side,c in enumerate('LR'):
            ident=int(roles[src][row['ref']['frame'],side])
            if ident:
                row['state'][c]['id_candidate']=ident
                row['state'][c]['id_method']='projection'
    if roles:records.lines('turns.jsonl',content[1])
    fs=fonts(font) if roles else []
    if fs and FACTS.is_file():
        score=glyph_matcher(fs)
        for g,frames in zip(content[0],windows.values()):
            for p,i in frames:
                if p not in roles or not records.clear(p,i):continue
                for s in range(2):
                    uid=int(roles[p][i,s])
                    if not uid or (i,s) not in data[p]['hints']:continue
                    guess=score(data[p]['hints'][i,s],uid,s)
                    if guess:
                        batches.append(dict(game=g['game'],turn_hint=int(data[p]['turn'][i]),bvid=sources[p]['bvid'],
                                           **records.snapshot(p,i),side='LR'[s],actor_candidate=uid,**guess,checked=False,action=None))
    records.lines('auto_strips.jsonl',batches)
    if roles:print('自动补充候选身份',sum(int(side.get('id_method')=='projection') for row in content[1] if row['state'] for side in row['state'].values()),'自动技能提示',len(batches))
    return dict(font_count=len(fs),auto_strips=len(batches),projection_timelines=list(roles))
