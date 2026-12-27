"""Small fixed classifiers and a monotone decoder for the 480 × 270 stream layout.
The feature weights are numeric. Never persist the source frames.
"""
from pathlib import Path
import numpy as np
from PIL import Image
K=50
with np.load(Path(__file__).with_name("detector.npz"),allow_pickle=False) as models:
    MODEL={k:models[k] for k in models.files}

def norm(a):
    v=a.reshape(a.shape[0],-1)
    v=v-v.mean(axis=1,keepdims=True)
    return v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1e-6)
def ranges(indices,delta=3):
    idx=np.asarray(indices)
    return [(int(g[0]),int(g[-1])) for g in np.split(idx,np.where(np.diff(idx)>delta)[0]+1) if len(g)]
def gray(a):
    return a.astype('float32')@np.array([.299,.587,.114],dtype='float32')
def screen(top):
    icons=np.concatenate([top[:,20:35,203:220], top[:,20:35,262:277]],axis=2)
    return norm(gray(icons))

def bar_features(top,side):
   # HP bar, viewed from outside in; both sides share the same 140-pixel scale.
   v=top if side=='L' else top[:,:,::-1]
   rgb=v[:,11:17,45:185].astype('float32')
   signal=rgb[:,:,:,0]-.34*rgb[:,:,:,1]-.66*rgb[:,:,:,2]
   raw=signal.mean(axis=1)
   # Threshold in R - weighted GB. End numbers may desaturate lower red; use lower threshold at right of L bar.
   def one(prof,level):
       cutoff=np.full(140,level,dtype='float32')
       if side=='L':cutoff[100:]*=.68
       evidence=np.clip((prof-cutoff)/40.,-1,1)
       prefix=np.cumsum(np.pad(evidence,((0,0),(1,0))),axis=1)
       ind=np.argmax(prefix,axis=1)
       pred=np.arange(140)[None,:]<ind[:,None]
       agreement=np.where(pred,evidence,-evidence).mean(axis=1)
       return ind,agreement
   edge,q=one(raw,34)
   lo,_=one(raw,60);hi,_=one(raw,18)
   a,_=one(signal[:,0:3].mean(axis=1),34)
   b,_=one(signal[:,3:6].mean(axis=1),34)
   return np.stack((edge,q,lo,hi,a,b,raw.mean(axis=1)),axis=1)
def face_features(top,side):
   raw=(top if side=='L' else top[:,:,::-1])[:,10:37,9:40]
   vec=np.stack([np.array(Image.fromarray(f).resize((10,9),Image.Resampling.BILINEAR)) for f in raw]).astype('float32')
   G=norm(gray(vec))
   color=norm(vec)
   return np.concatenate((G*.68,color*.733212),axis=1),gray(vec).std(axis=(1,2))

def dot(d,c,l):
    S=d@c.T
    return np.stack([S[:,l==k].max(axis=1) if np.any(l==k) else np.zeros(len(d))-.3 for k in range(10)],axis=1)
def resp(d,c,l):
    prob=dot(d,c,l)
    return prob-prob.max(axis=1,keepdims=True)

def lse(x,ax):
    top=np.max(x,axis=ax,keepdims=True)
    return np.squeeze(top+np.log(np.sum(np.exp(x-top),axis=ax,keepdims=True)),axis=ax)

def analyze(gg,ss,bl):
    sl=norm(gg[:,3:12,7:14])
    sr=norm(gg[:,3:12,24:35])
    ag=((sl@MODEL['sl'].T)+(sr@MODEL['sr'].T))/2
    margin=np.clip(ag[:,:4].max(axis=1)-ag[:,4:].max(axis=1),-.32,.32)
    x=[norm(gg[:,3:12,start:start+5]) for start in (16,14,18)]
    def ds(blocks):
        return [resp(m,*w) for m,w in zip(x,blocks)]
    b0=ds(bl[0]);b1=ds(bl[1])
    sa,te,on=[a*.34+b*.66 for a,b in zip(b0,b1)]
    val=np.zeros((len(gg),K))
    for n in range(1,K+1):
        if n<10: val[:,n-1]=sa[:,n]*28+np.minimum(0,margin)*42
        else: val[:,n-1]=te[:,n//10]*28+on[:,n%10]*28-np.maximum(0,margin)*42
    # check potential 50 via non-1,2,3,4 tens and trailing zero, secondary template comes from isolated zero/5
    val[:,-1]=np.maximum(val[:,-1],val[:,39]-1.7)
    val-=val.max(axis=1,keepdims=True)
    clarity=np.clip((ag.max(axis=1)-.43)/.35,0,1)*np.clip((ss-.38)/.39,0,1)
    return np.maximum(-13,val)*clarity[:,None],clarity,ag.max(axis=1)

def alignment(S,clk,H,F,sec):
    size=S.shape[1];j=np.arange(size)
    T=np.full((size,size),-10000.)
    for off,cost in [(0,0),(1,0),(2,-3.8),(3,-8),(4,-12.)]:
        T[j[:size-off],j[off:]]=cost
    init=np.maximum(-1000,-j*6)
    delta=S[0]+init
    fwd=[delta];pred=[];steps=[]
    for t in range(1,len(S)):
        m=T.copy()
        a,b=clk[t-1:t+1]
        # If a fresh countdown appears after animation/waiting, or if a 6s clock cannot be the same.
        f=(F[t]*F[t-1]).sum(axis=1)
        dif=np.max(np.abs(H[t]-H[t-1]))
        both=(min(H[t-1])>1 and min(H[t])>1)
        lag=sec[t]-sec[t-1]
        if 1<=b<=10 and both:
            if a==11 or (1<=a<=10 and a-b<lag-2):
                m[j,j]-=4.1
            elif a==0 and b>=6:m[j,j]-=1.0
            elif 1<=a<=10 and abs((a-b)-lag)<2 and min(f)>.9 and dif<3:m[j,j]+=2.0
        if a>0 and b>0 and both and (min(f)<.74 or dif>8):m[j,j]-=2.4
        if lag<4:m[j,j]+=2.0
        if lag>9:m[j[:-2],j[2:]]+=2.0
        steps.append(m)
        v=delta[:,None]+m
        pred.append(np.argmax(v,axis=0));delta=S[t]+np.max(v,axis=0)
        fwd.append(S[t]+lse(fwd[-1][:,None]+m,0))
    back=[np.zeros(size)];p=[np.argmax(delta)]
    for t in range(len(S)-1,0,-1):
        p.append(pred[t-1][p[-1]])
        back.append(lse(steps[t-1]+(S[t]+back[-1])[None,:],1))
    r=np.array(fwd)+np.array(back[::-1])
    prob=np.exp(r-lse(r,1)[:,None])
    y=np.array(p[::-1])
    return y+1,prob[np.arange(len(p)),y],prob

def align_all(full,seq):
    for p in full:
        d=full[p];n=len(d['code'])
        for k in ['turn','conf','support','runner','one']:d[k]=np.zeros(n)
    for game,picks in seq.items():
        take=lambda key:np.array([full[p][key][i] for p,i in picks])
        sec=take('seconds')
        sec=sec+np.array([full[p]['offset'] for p,i in picks],dtype=int)
        S=take('S')
        y,cb,pr=alignment(S,take('code'),take('hp')[:,:,0],take('f'),sec)
        for t,(p,i) in enumerate(picks):
            m=full[p]
            m['turn'][i]=y[t];m['conf'][i]=cb[t]
            m['support'][i]=S[t,y[t]-1];m['one'][i]=S[t].argmax()+1
            m['runner'][i]=S[t,y[t]-1]-np.max(np.delete(S[t],y[t]-1))
    return full

def band_score(data):
    all=data.astype('float32')
    all[1::2]=all[1::2,:,::-1,:]
    line=all[:,:,26:95,:]
    r,g,b=np.moveaxis(line,-1,0)
    ch=(g-r)*.6+(b-r)*.4
    Y=g*.75+b*.25
    bar=np.clip((ch-34)/46,0,1)*np.clip((Y-113)/70,0,1)
    rise=(Y[:,17:20,:].mean(axis=1)-Y[:,25:30,:].mean(axis=1))
    rise2=(Y[:,17:20,:].mean(axis=1)-Y[:,7:11,:].mean(axis=1))
    active=bar[:,17:20,:].mean(axis=(1,2))
    change1=bar[:,17:20].mean(axis=(1,2))-bar[:,25:29].mean(axis=(1,2))
    change2=bar[:,17:20].mean(axis=(1,2))-bar[:,8:11].mean(axis=(1,2))
    evidence=active*.36+change1*.22+change2*.17+.17*np.clip(rise/75,0,1).mean(axis=1)+.08*np.clip(rise2/70,0,1).mean(axis=1)
    return evidence

def allscores(img):
 s=band_score(img)
 v=img.astype('float32')
 v[1::2]=v[1::2,:,::-1]
 r,g,b=np.moveaxis(v,-1,0)
 gray=r*.299+g*.587+b*.114
 # contrast in title, texture, cyan strip and edge
 text=gray[:,11:19,30:74]
 def col(y):
     return np.clip((g[:,y,40:93]-r[:,y,40:93]-26)/48,0,1)*np.clip((b[:,y,40:93]-105)/85,0,1)
 power=col(slice(18,22)).mean(axis=(1,2))
 stop=np.clip((gray[:,19:22,44:86].mean(axis=1)-gray[:,25:27,44:86].mean(axis=1))/65,0,1).mean(axis=1)
 white=np.sum(text.max(axis=1)>174,axis=1)
 variation=np.std(text,axis=1).mean(axis=1)
 mask=np.clip((variation-15)/24,0,1)
 peak=np.clip((white-3)/11,0,1)
 return .27*s+.23*power+.19*stop+.18*mask+.13*peak

def slot_features(z):
 rgb=np.stack([np.array(Image.fromarray(v).resize((10,9),Image.Resampling.BILINEAR)) for v in z]).astype('float32')
 return np.concatenate((norm(gray(rgb))*.68,norm(rgb)*.733212),axis=1)

def roster(a):
    # Only classify obvious open team panels. Slots refer to the displayed order in this frame.
    coords=[round(65.6*k) for k in range(6)]
    rgb=np.stack([a[:,:,x:x+63] for x in coords],axis=1)
    slots=gray(rgb)
    dark=slots[:,:,24:36,30:58].mean(axis=(2,3))
    fall=(slots[:,:,10:17,1:20].mean(axis=(2,3))>95)&(dark<45)
    bar=slots[:,:,37:40,29:60].max(axis=2)
    vivid=(rgb[:,:,37:40,29:60,1].astype('float32').max(axis=2)-rgb[:,:,35:37,29:60,1].astype('float32').mean(axis=2))
    active=(((bar>140)&(vivid>47)).sum(axis=2)>=3)&(dark>46)&(dark<100)
    idx=np.flatnonzero((fall|active).sum(axis=1)>=5)
    picked={}
    if len(idx):
        z=slot_features(rgb[idx,:,12:39,:27].reshape(-1,27,27,3)).reshape(len(idx),6,-1)
        picked={int(i):(fall[i],active[i],z[k]) for k,i in enumerate(idx)}
    return picked

def measure(images,seconds,offset):
    # Keep only features and in-memory crops. No video or audio tracks are requested.
    n=len(seconds)
    top=np.empty((n,46,480,3),dtype=np.uint8)
    clock=np.empty((n,60,120,3),dtype=np.uint8)
    thumb=np.empty((n,27,48,3),dtype=np.uint8)
    tray=np.empty((n,57,464,3),dtype=np.uint8)
    band=np.empty((n,2,36,138,3),dtype=np.uint8)
    count=0
    for i,im in enumerate(images):
        if im.size!=(480,270):raise ValueError('请使用 480×270 的原始公开预览。')
        top[i]=np.asarray(im.crop((0,0,480,46)))
        clock[i]=np.asarray(im.crop((180,54,300,114)))
        thumb[i]=np.asarray(im.resize((48,27)))
        tray[i]=np.asarray(im.crop((8,208,472,265)))
        band[i,0]=np.asarray(im.crop((0,72,138,108)))
        band[i,1]=np.asarray(im.crop((342,72,480,108)))
        count+=1
    if count!=n:raise ValueError('预览图和时间轴长度不同。')
    # Both the base and the robust, temporally refined digit models were frozen before calibration.
    blocks=[[(MODEL['d%d%d'%(i,j)],MODEL['l%d%d'%(i,j)]) for j in range(3)] for i in range(2)]
    scores=(screen(top)@MODEL['screen'].T).max(axis=1)
    crop=norm(np.concatenate([thumb[:,:7,9:39],thumb[:,7:14,9:39]],axis=2))
    bp=(crop@MODEL['draft'].T).max(axis=1)
    S,clar,anch=analyze(gray(top[:,20:35,219:261]),scores,blocks)
    labels=MODEL['codes']
    g=gray(clock[:,19:50,46:74])
    sim=norm(g)@MODEL['clock'].T
    sim[:,labels==11]=norm(gray(clock[:,24:50,26:95]))@MODEL['wait'].T
    clk=np.stack([labels[sim.argmax(axis=1)],sim.max(axis=1),g.max(axis=(1,2)),g.std(axis=(1,2))],axis=1)
    code=np.where((clk[:,1]>.82)&(clk[:,2]>157),clk[:,0],0)
    F,fl=face_features(top,'L')
    G,fr=face_features(top,'R')
    # Bound temporary float arrays during banner extraction.
    strips=np.concatenate([allscores(band[i:i+80].reshape(-1,36,138,3)) for i in range(0,n,80)]).reshape(n,2)
    hints={(int(i),int(s)):band[i,s].copy() for i,s in np.argwhere((strips>.39)&(code[:,None]==0))}
    return dict(offset=offset,hints=hints,seconds=np.asarray(seconds),score=scores,bp=bp,mask=scores>.52,clock=clk,
                hp=np.stack([bar_features(top,k) for k in 'LR'],axis=1),
                code=code.astype(int),f=np.stack((F,G),axis=1),q=np.stack([fl,fr],axis=1),
                S=S,clar=clar,anch=anch,roster=roster(tray),strips=strips)

def scenes(full,sources):
    packed={};skipped=[]
    for p,block in full.items():
        for x,y in ranges(np.flatnonzero(block['mask']),6):
            if x>0 and not np.any(block['bp'][max(0,x-15):x]>.55):
                skipped.append((p,x,y,'no_draft'))
                continue
            seq=[(p,t) for t in range(x,y+1)]
            if x==0:
                if packed:
                    prev=next(reversed(packed))
                    i,j=packed[prev][-1]
                    r=(block['f'][0]*full[i]['f'][j]).sum(axis=1)
                    if (sources[p]['bvid']==sources[i]['bvid'] and sources[p]['part']==sources[i]['part']+1
                            and j==len(full[i]['mask'])-1 and np.all(r>.75)):
                        packed[prev]+=seq
                        continue
                skipped.append((p,x,y,'unmatched_part_start'))
            else:packed[p+'-'+str(x)]=seq
    return packed,skipped
