"""从 Vision 的逐帧 OCR 中找候选记录。所有识别结果都必须校对，不直接用于拟合。"""
import re
import unicodedata
from collections import Counter, defaultdict

def clean(s):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s))

def inside(t, box):
    if not box:
        return True
    x,y,w,h=box
    return x<=t['x']+t['w']/2<=x+w and y<=t['y']+t['h']/2<=y+h

def texts(frame, box=None):
    """合并同一行中紧邻的小文本块。左右两栏不能因高度相同而自动合并。"""
    lines=sorted([b for b in frame['lines'] if inside(b, box)],key=lambda b:b['x'])
    rows=[]
    for b in lines:
        mid=b['y']+b['h']/2
        for row in rows:
            last=row[-1]
            if abs(mid-last['y']-last['h']/2)<.52*max(last['h'],b['h']) and -.008<b['x']-last['x']-last['w']<.036:
                row.append(b)
                break
        else:
            rows.append([b])
    return [clean(''.join(b['text'] for b in r)) for r in sorted(rows,key=lambda r:r[0]['y'])]

TURN=re.compile(r'(?:第0*(\d{1,3})回合|(?:^|[【\[(])(?:当前)?回合(?:数)?[:：]?0*(\d{1,3})(?!\d)|^TURN[:#]?(\d{1,3})(?!\d))',re.I)
ACT=re.compile(r'(?P<switch>主动切换|切换精灵|切换|换上|换出|替换上场|换入|派出|切出)(?:了|为|成|至|到|上场)*[:：]?|(?P<skill>使用了?|施放了?|释放了?|使出了?|发动了?)(?:技能)?[:：]?')
FORCED=re.compile('阵亡|死亡|被击败|强制|强行|被迫|被换|自动切换|被动切换|补位|替补|无法行动|未能行动|无法出手|无法使用|没有使用|随机使用|额外使用|触发魂印|药剂|药水|道具|登场时|未能使用|被动触发|自动使用')
HP=re.compile(r'(?<!\d)(\d{1,6})/(\d{1,6})(?!\d)|(?<!\d)(\d{1,3})%')
def turn_in(text):
    m=TURN.search(text)
    if m:
        n=int(next(g for g in m.groups() if g))
        if 1<=n<=999:
            return n

def find_turn(frame,box):
    # 只有特地框选了回合区才允许把裸数字当作回合。
    numbers=set()
    for s in texts(frame,box):
        n=turn_in(s)
        if not n and box and re.fullmatch(r'\d{1,3}(?:/\d{1,3})?',s):
            n=int(s.split('/')[0])
        if n:
            numbers.add(n)
    return next(iter(numbers)) if len(numbers)==1 else None

def spans(frames,cfg):
    markers=[find_turn(f,cfg.get('turn')) for f in frames]
    runs=[]
    for i,n in enumerate(markers):
        if n is None:
            continue
        if runs and runs[-1][0]==n:
            runs[-1][2]+=1
        else:
            runs.append([n,i,1])
    # 两次以上命中更可靠。夹在相同回合中间的一帧异值当作识别噪声。
    marks=[]
    for j,(n,i,c) in enumerate(runs):
        if c==1 and j and j+1<len(runs) and runs[j-1][0]==runs[j+1][0]:
            continue
        if marks and marks[-1][0]==n:
            marks[-1][2]+=c
        else:
            marks.append([n,i,c])
    count=Counter(n for n,i,c in marks)
    seen=set()
    for j,(n,i,c) in enumerate(marks):
        if n in seen:
            continue
        seen.add(n)
        notes=[]
        if c<2: notes.append('回合号只读到一次')
        if count[n]>1: notes.append('出现重复回合号，请核查断点')
        if j and n!=marks[j-1][0]+1: notes.append('回合号不连续，请核对或补录')
        yield n,i,marks[j+1][1] if j+1<len(marks) else len(frames),notes

def sides(cfg,names=None):
    names=names or {}
    return {'me':list(filter(None,['我方','己方',names.get('me')]+cfg.get('me_aliases',[]))),
            'opp':list(filter(None,['敌方','对方',names.get('opp')]+cfg.get('opp_aliases',[])))}

def side(text,aliases):
    hits={k for k,v in aliases.items() if any(clean(a) and clean(a) in text for a in v)}
    if len(hits)==1:return next(iter(hits))

def hp_number(match):
    if match[3] is not None:
        return int(match[3]) if int(match[3])<=100 else None
    a,b=int(match[1]),int(match[2])
    if 0<=a<=b and b>0:
        return round(100*a/b)

def state(frame,cfg):
    result=dict(me='',opp='',myhp='',hp='')
    for k,h in [('me','myhp'),('opp','hp')]:
        if cfg.get(k):
            items=texts(frame,cfg[k])
            if len(items)==1:
                result[k]=items[0]
        if cfg.get(h):
            vals={hp_number(m) for s in texts(frame,cfg[h]) for m in HP.finditer(s)}
            if len(vals)==1:result[h]=vals.pop()
    for s in texts(frame):
        # 没有固定区域时，只接受明确标注阵营和体力的行，避免错读 PP 和回合数字。
        if ACT.search(s) or not re.search('体力|生命|HP|血量',s,re.I):continue
        k=side(s,sides(cfg))
        matches=list(HP.finditer(s))
        if not k or len(matches)!=1:continue
        h='myhp' if k=='me' else 'hp'
        if not cfg.get(h):result[h]=hp_number(matches[0])
        if not cfg.get(k):
            name=re.split('体力|生命|HP|血量',s,flags=re.I)[0]
            name=re.sub('我方|己方|对方|敌方|在场|精灵名[:：]', '',name).strip(':【】[]「」')
            if name and len(name)<21:result[k]=name
    return result

def parse_action(s,aliases):
    m=ACT.search(s)
    if not m:return None
    k=side(s[:m.start()],aliases)
    if not k:return None
    kind='switch' if m.group('switch') else 'skill'
    # 目标仅取明确的短名称。含追击、换出方向不明、药剂等提示的情况交回人工。
    if FORCED.search(s) or '换出' in s or '派出' in s or '发动' in s or ACT.search(s,m.end()):
        return k,'unknown',''
    part=s[m.end():].lstrip('「【『《“[:〈"')
    target=re.split(r'[】:」』》”\]〉",。!！、?？;；(（]|造成|并使|命中|对其',part)[0].strip()
    if not target or len(target)>22 or re.search('回合|受到|伤害|体力|魂印|效果|先制|触发|恢复|失效',target):
        return k,'unknown',''
    return k,kind,target

def candidates(frames,cfg):
    output=[]
    for n,start,end,notes in spans(frames,cfg):
        base=state(frames[start],cfg)
        aliases=sides(cfg,base)
        logs=cfg.get('log')
        prior=set(texts(frames[start-1],logs)) if start else set()
        hits=defaultdict(dict)
        fired=None
        for i in range(start,end):
            now=texts(frames[i],logs)
            for line in now:
                turn=turn_in(line)
                if turn and turn!=n: continue
                if line in prior and not turn:continue
                if not ACT.search(line) and not FORCED.search(line):continue
                if fired is None:fired=i
                if FORCED.search(line):
                    notes.append('发现可能的强制或非决策事件，核实后再标注')
                a=parse_action(line,aliases)
                if a:
                    k,kind,tgt=a
                    hits[k].setdefault((kind,tgt),i)
            prior.intersection_update(now)
        # 如动作与回合标志同时出现，无法确定行动前画面，留空。
        pre=start if fired!=start else None
        if pre is None:
            notes.append('首帧已含动作，需手动找决策前画面')
            base={k:None if k in ('myhp','hp') else '' for k in base}
        record=dict(turn=n,pre=pre,post=fired if fired is not None else end-1,**base)
        for k,prefix in [('me',''),('opp','foe_')]:
            choices=hits[k]
            action,target='unknown',''
            if len(choices)==1:
                (action,target),index=next(iter(choices.items()))
                if k=='me':record['post']=index
            elif len(choices)>1:notes.append(('我方' if k=='me' else '对方')+'出现多条动作，须区分实际选择与自动触发')
            if k=='me' and action=='unknown':notes.append('我方操作待确认')
            record[prefix+'action']=action
            record[prefix+'target']=target
        record['notes']='。'.join(dict.fromkeys(notes))
        output.append(record)
    return output
