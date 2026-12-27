"""岚屿演练场：双方同时选择。数值、角色、事件顺序均为本示例自定义。"""
import json
import random
from legacy.effects import validate_config, absorb, fire, forecasts
from legacy.rule_text import format_line
from pathlib import Path

RULES=json.loads(Path(__file__).with_name("rules.json").read_text(encoding="utf8"))
MOVES=RULES["moves"]

def set_rules(path):
    """仅在新对局或训练开始前调用；空路径恢复原始规则。"""
    source=Path(path) if path else Path(__file__).with_name('rules.json')
    value=json.loads(source.read_text(encoding='utf8'))
    validate_config(value)
    if len(value['units'])<value['team_size']:raise ValueError('角色数不足')
    for u in value['units']:
        if min(u[key] for key in ('hp','atk','def','speed'))<=0:raise ValueError('无效基础值')
        if value.get('stat_profile') and min(u['spa'],u['spd'])<=0:raise ValueError('无效特殊攻防')
        if not u['moves'] or any(value['moves'][m]['pp']<1 for m in u['moves']):raise ValueError('技能配置无效')
    MOVES.clear()
    MOVES.update(value['moves'])
    RULES.clear()
    RULES.update(value)
    RULES['moves']=MOVES

def apply_observation(params):
    """只用于预览观测校准模式。每个修正都来自同一个全局分布，和角色身份无关。"""
    if RULES.get('stat_profile') not in ('practice-v3','preview-v1'):
        raise ValueError('请先加载默认事件练习配置。')
    bounds={'blank':(0,1),'heavy':(0,1),'regular_scale':(0,2),'heavy_scale':(1,6),
            'recover_p':(0,1),'recover_frac':(0,1),'spread':(0,1)}
    if type(params)!=dict or set(params)!=set(bounds):
        raise ValueError('校准参数不完整或存在多余字段。')
    for k,(lo,hi) in bounds.items():
        if type(params[k]) not in (float,int) or not lo<=params[k]<=hi:
            raise ValueError('校准参数越界 '+k)
    if params['blank']+params['heavy']*(1+params['spread'])>1 or params['regular_scale']>params['heavy_scale']:
        raise ValueError('校准分布无效。')
    RULES.update(stat_profile='preview-v1',team_size=6,turn_limit=50,observation=dict(params))


def influence(cfg):
    """本轮直接伤害倍率各档，返回 (概率，倍率)。"""
    return ((cfg['blank'],0),(cfg['heavy'],cfg['heavy_scale']),
            (1-cfg['blank']-cfg['heavy'],cfg['regular_scale']))


def factor(element,target):
    beats=RULES["beats"]
    if beats.get(element)==target:return RULES["strong"]
    if element is not None and beats.get(target)==element:return RULES["weak"]
    return 1.0

def active_effects(u):
    flags=[]
    if u.barrier:flags.append(f"护盾{u.barrier}")
    if u.boost:flags.append(f"攻击+{u.boost}")
    if u.immune:flags.append(f"免控{u.immune}")
    if u.control:flags.append(f"受控{u.control}")
    if u.shield:flags.append(f"减伤{round(100*u.shield)}%")
    return " ".join(flags) or "无"

class Unit:
    def __init__(self,d):
        self.spec=d
        self.name=d['name']
        self.element=d['element']
        self.hp=self.maxhp=d['hp']
        self.pp={k:MOVES[k]['pp'] for k in d['moves']}
        self.consumed=set()
        self.reset()
    def reset(self):
        self.control=self.immune=self.boost=self.shield=self.barrier=0
    def enter(self):
        trait=self.spec['passive']
        self.shield=trait.get("entry_guard",0)
        self.immune=trait.get('enter_immune',0)
        self.recover(trait.get('enter_heal',0)*self.maxhp)
    def recover(self,value):
        added=min(self.maxhp-self.hp,round(value)) if self.hp>0 else 0
        self.hp+=added
        return added
    def ratio(self):return self.hp/self.maxhp
    def info(self):
        return dict(name=self.name,element=self.element,hp=self.hp,hp_max=self.maxhp,
                    **({'barrier':self.barrier,'consumed':sorted(self.consumed)} if RULES.get('engine')=='events-v1' else {}),
                    **({'source_id':self.spec['source_id']} if 'source_id' in self.spec else {}),
                    base={k:self.spec[k] for k in ('atk','def','spa','spd','speed') if k in self.spec},pp=dict(self.pp),boost=self.boost,control=self.control,immune=self.immune,shield=self.shield)

def damage(src,dst,m):
    if not m.get('power'):return 0
    multiplier=factor(m.get('element'),dst.element)
    ak,dk=('spa','spd') if m.get('channel')=='special' else ('atk','def')
    value=m['power']*multiplier*src.spec[ak]/dst.spec[dk]*(1+0.4*src.boost)
    return max(1, round(value*(1-dst.shield)))

class Battle:
    def __init__(self,seed=1,team=None):
        self.rng=random.Random(seed)
        self.seed=seed
        self.obs=RULES.get("observation")
        if self.obs:
            spread=random.Random(80800000+seed).uniform(-self.obs['spread'],self.obs['spread'])
            self.obs=dict(self.obs,heavy=self.obs['heavy']*(1+spread))
        self.distribution=influence(self.obs) if self.obs else None
        self.turn=1
        self.done=False
        self.winner=None
        # 两边各自随机抽取不重复成员。全队配置公开，双方本轮选择同时揭晓。
        def draw():
            if 'observed_counts' not in RULES:
                return self.rng.sample(RULES['units'],RULES['team_size'])
            pool=list(RULES['units'])
            picked=[]
            for _ in range(RULES['team_size']):
                weights=[RULES['observed_counts'][r['source_id']] for r in pool]
                k=self.rng.choices(range(len(pool)),weights=weights,k=1)[0]
                picked.append(pool.pop(k))
            return picked
        self.teams=[[Unit(x) for x in draw()] for _ in range(2)]
        if team is not None:
            by_id={u['source_id']:u for u in RULES['units'] if 'source_id' in u}
            if len(team)!=RULES['team_size'] or len(set(team))!=len(team):
                raise ValueError('需要三个不同的资料编号。' if RULES['team_size']==3 else f"需要 {RULES['team_size']} 个不同的资料编号。")
            missing=[str(uid) for uid in team if uid not in by_id]
            if missing:raise ValueError(('本次仅限直播中出现的候选编号，未收录 ' if 'observed_counts' in RULES else '以下样本不在可用训练池中（零基础值样本仅供查看） ')+', '.join(missing))
            self.teams[0]=[Unit(by_id[x]) for x in team]
        self.index=[0,0]
        self.events=RULES.get('engine')=='events-v1'
        self.last_events=[]
        self.opening=[]
        for side in (0,1):
            self.front(side).enter()
            if self.events:fire(self,side,'entry',self.opening)
        if self.events:
            for side in (0,1):fire(self,side,'start',self.opening)
        self.entry_events=self.last_events
    def rules_for(self,k):return MOVES[k].get('effects',())
    def front(self,s):return self.teams[s][self.index[s]]
    def score(self,s):
        return (sum(x.ratio() for x in self.teams[s])-sum(x.ratio() for x in self.teams[1-s]))/RULES['team_size']
    def actions(self,s):
        if self.done:return []
        u=self.front(s)
        base=['skill:'+k for k,p in u.pp.items() if p>0] or ['skill:空手']
        return base+['switch:'+str(i) for i,x in enumerate(self.teams[s]) if x.hp>0 and i!=self.index[s]]
    def action_dict(self,s,a):
        kind,key=a.split(':',1)
        row={'kind':kind,'target':key if kind=='skill' else self.teams[s][int(key)].name}
        if kind=='skill' and 'source_skill_id' in MOVES[key]:
            row['source_skill_id']=MOVES[key]['source_skill_id']
        if kind=='switch' and 'source_id' in self.teams[s][int(key)].spec:
            row['source_id']=self.teams[s][int(key)].spec['source_id']
        return row
    def record(self,s,a0,a1):
        u,v=self.front(s),self.front(1-s)
        actions=[a0,a1]
        return dict(game_id=RULES.get('stat_profile','sim')+'-'+str(self.seed),source='simulation',profile=RULES.get('stat_profile','original'),turn=self.turn,
                    **({'observation':dict(self.obs)} if self.obs else {}),
                    state=dict(me=u.name,opp=v.name,myhp=round(u.ratio()*100,2),hp=round(v.ratio()*100,2),
                               visible_effects=active_effects(u)+' / '+active_effects(v),
                               my_team=[x.info() for x in self.teams[s]],opp_team=[x.info() for x in self.teams[1-s]]),
                    legal_actions=[self.action_dict(s,a) for a in self.actions(s)],
                    action=self.action_dict(s,actions[s]),opp_action=self.action_dict(1-s,actions[1-s]))
    def summary(self,s):
        lines=[]
        for i in [self.index[s]]+[j for j in range(len(self.teams[s])) if j!=self.index[s]]:
            x=self.teams[s][i]
            row=f"{x.name}〔{x.element}〕 {x.hp}/{x.maxhp}"
            if i==self.index[s]:row+=f"  速度 {x.spec['speed']}  状态 {active_effects(x)}"
            if 'spa' in x.spec:
                row+=f"  物攻/防 {x.spec['atk']}/{x.spec['def']}  特攻/防 {x.spec['spa']}/{x.spec['spd']}  被动 {x.spec['trait']}"
            if self.events and i==self.index[s] and x.spec.get('effects'):
                row+='  '+' / '.join(format_line(r) for r in x.spec['effects'])
            lines.append(row)
        return '\n'.join(lines)
    def describe(self,s,a):
        kind,k=a.split(':',1)
        if kind=='switch':
            x=self.teams[s][int(k)]
            return f"换入 {x.name}〔{x.element}〕{x.hp}/{x.maxhp}  速度 {x.spec['speed']}"
        m=MOVES[k]
        bits=[f"{k}〔{m.get('element','通用')}〕",f"PP {self.front(s).pp.get(k,'∞')}"]
        if 'channel' in m:bits.append('特攻' if m['channel']=='special' else '物攻')
        for key,name in [('power','威力'),('priority','先制+'),('boost','攻击+'),('immune','免控'),('control','控制')]:
            if key in m:bits.append(name+str(m[key]))
        for key,name in [('heal','回复'),('shield','本轮减伤'),('drain','吸取'),('accuracy','命中')]:
            if key in m:bits.append(f"{name}{m[key]:.1%}")
        if m.get('purge'):bits.append('清强化')
        bits.extend(format_line(r) for r in self.rules_for(k))
        return ' '.join(bits)
    def features(self,s,a):
        """只使用决策时公开的信息，不接收对手的选择，也不推进随机数。"""
        u,v=self.front(s),self.front(1-s)
        kind,k=a.split(':',1)
        f={}
        if kind=='switch':
            x=self.teams[s][int(k)]
            f.update(switch=1, switch_health=x.ratio(), switch_low=1-u.ratio(),
                     switch_out_control=float(u.control>0),switch_cost=u.boost/2,
                     improve=(factor(x.element,v.element)-factor(u.element,v.element))/1.55,
                     resist=1-factor(v.element,x.element), switch_fast=float(x.spec['speed']>v.spec['speed']))
            if self.events:
                f['lose_barrier']=u.barrier/u.maxhp
                f['entry_barrier']=sum(r['value']*r['chance']/100 for i,r in enumerate(x.spec.get('effects',()))
                    if r['event']=='entry' and r['op']=='barrier' and ('passive#'+str(i)) not in x.consumed
                    and (r['condition']!='low' or x.ratio()<=.5))/x.maxhp
        else:
            m=MOVES[k]
            acc=m.get('accuracy',1)
            raw=damage(u,v,m)
            d=direct=min(v.hp,raw)
            recovery=0
            if self.events:
                d,direct,recovery,extra=forecasts(u,v,m,k,raw)
                f.update(extra)
            ko=float(d>=v.hp)
            if raw and self.obs:
                # 概率加权的期望扣血，先分别截断，不能看本轮抽样结果。
                d=direct=recovery=ko=0.
                f['chip_barrier']=0.
                for prob,mult in self.distribution:
                    x,y,z,fe=forecasts(u,v,m,k,round(raw*mult))
                    d+=prob*x
                    direct+=prob*y
                    recovery+=prob*z
                    ko+=prob*(x>=v.hp)
                    f['chip_barrier']+=prob*fe['chip_barrier']
            p=m.get('priority',0)/(3 if RULES.get('stat_profile') else 2)
            block=float(u.control>0)
            f.update(damage=d/v.maxhp*acc*(1-block),ko=ko*acc*(1-block),
                     priority=p,fast_ko=p*ko,hit_first=float(u.spec['speed']>v.spec['speed'])*ko,
                     heal=min(1-u.ratio(),m.get('heal',0)+m.get('drain',0)*direct/u.maxhp+recovery)*((1-block)*acc if self.events else 1),
                     boost=float(u.boost<2 and 'boost' in m)*u.ratio(), shield=m.get('shield',0),
                     purge=float(bool(m.get('purge')))*v.boost/2,stun=acc*float('control' in m and not v.immune and not v.control),
                     immunity=float('immune' in m and not u.immune),blocked=block)
        return f
    def _switch(self,s,i,log,forced=False):
        old=self.front(s)
        old.reset()
        self.index[s]=i
        new=self.front(s)
        new.enter()
        log.append(('我方','对方')[s]+('补位' if forced else '主动换入')+new.name+f'（体力 {new.hp}）')
        if self.events:fire(self,s,'entry',log)
    def _cast(self,s,k,log,first=False):
        u,v=self.front(s),self.front(1-s)
        who=('我方','对方')[s]+u.name
        if u.hp<=0 or v.hp<=0:return
        if u.control:
            u.control-=1
            log.append(who+' 受控，未行动')
            return
        if k in u.pp:
            if u.pp[k]==0:
                log.append(who+' 的 '+k+' PP 已耗尽，未行动')
                return
            u.pp[k]-=1
        m=MOVES[k]
        if self.rng.random()>=m.get('accuracy',1):
            log.append(f'{who} 使用 {k}，未命中')
            return
        parts=[who+' 使用 '+k]
        raw=damage(u,v,m)
        if self.obs and raw:
            roll=self.rng.random()
            m0=self.distribution
            mult=m0[0][1] if roll<m0[0][0] else m0[1][1] if roll<m0[0][0]+m0[1][0] else m0[2][1]
            fitted=round(raw*mult)
            self.last_events.append(dict(turn=self.turn,side=s,actor=u.name,target=v.name,rule='observation',
                op='scale_direct',event='direct',status='统计修正',amount=fitted,raw=raw,scale=mult))
            parts.append(f'统计修正·直接伤害 {raw}→{fitted}（结算护盾前）')
            raw=fitted
        d,guard=absorb(v,raw)
        if guard:parts.append(f'{v.name} 护盾吸收 {guard}')
        if d:
            parts.append(f'{v.name} −{d}，余 {v.hp}')
        if m.get('purge') and v.boost:
            v.boost=0
            parts.append('清除强化')
        if m.get('control') and v.hp:
            if v.immune:parts.append('目标免控')
            else:
                v.control=max(v.control,m['control'])
                parts.append('目标受控')
        u.boost=min(2,u.boost+m.get('boost',0))
        u.immune=max(u.immune,m.get('immune',0))
        u.shield=max(u.shield,m.get('shield',0))
        r=u.recover(m.get('heal',0)*u.maxhp+m.get('drain',0)*d)
        if r:parts.append(f'回复 {r}')
        log.append('，'.join(parts))
        if self.events:
            fire(self,s,'hit',log,move=k,direct=d,first=first)
            if d and v.hp:fire(self,1-s,'hurt',log)
        if not v.hp:log.append(v.name+' 退场')
    def step(self,a0,a1):
        if self.done:raise ValueError('对战已结束')
        choices=[a0,a1]
        if any(a not in self.actions(s) for s,a in enumerate(choices)):raise ValueError('不可用的动作')
        self.last_events=[]
        log=[]
        pending=[]
        for s,a in enumerate(choices):
            kind,k=a.split(':',1)
            if kind=='switch':self._switch(s,int(k),log)
            else:
                pending.append((MOVES[k].get('priority',0),self.front(s).spec['speed'],self.rng.random(),s,k))
        for i,(_,_,_,s,k) in enumerate(sorted(pending,reverse=True)):
            self._cast(s,k,log,first=i==0 and len(pending)==2)
        for s in (0,1):
            u=self.front(s)
            if u.hp:
                r=u.recover(u.maxhp*u.spec['passive'].get('end_heal',0))
                if r:log.append(('我方','对方')[s]+u.name+f' 被动回复 {r}')
                u.shield=0
                u.immune=max(0,u.immune-1)
                if self.events:fire(self,s,'end',log)
                if self.obs and 0<u.hp<u.maxhp and self.rng.random()<self.obs['recover_p']:
                    amt=u.recover(u.maxhp*self.obs['recover_frac'])
                    self.last_events.append(dict(turn=self.turn,side=s,actor=u.name,target=u.name,rule='observation',
                        op='background_heal',event='end',status='统计修正',amount=amt))
                    log.append(('我方','对方')[s]+u.name+f' 统计修正·回合末回复 {amt}')
            else:
                i=next((j for j,x in enumerate(self.teams[s]) if x.hp>0),None)
                if i is None:
                    self.done=True
                    self.winner=1-s
                else:self._switch(s,i,log,True)
        if not self.done and self.turn>=RULES['turn_limit']:
            t=self.score(0)
            self.done=True
            self.winner=None if abs(t)<1e-9 else int(t<0)
            log.append('到达回合上限，按剩余体力比例之和判定')
        if not self.done:
            self.turn+=1
            if self.events:
                for side in (0,1):fire(self,side,'start',log)
        return log
