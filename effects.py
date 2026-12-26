"""原创练习规则的事件结算。效果只使用已注册的操作，配置中没有可执行代码。"""

LIMITS={'heal_pct':100,'barrier':500,'fixed':500,'loss_pct':100,'purge':1,
        'drain_pct':100,'cleanse':1,'immunity':5,'stun':3,'pp':5,'boost':2}
SELF={'heal_pct','barrier','cleanse','immunity','boost','drain_pct'}
PASSIVE=SELF-{'drain_pct'}
LABELS={'heal_pct':'回复','barrier':'护盾','fixed':'固定伤害','loss_pct':'比例伤害','purge':'清强化',
        'drain_pct':'吸血','cleanse':'解控','immunity':'免控','stun':'控制','pp':'削减PP','boost':'强化'}
TIMES={'entry':'登场','start':'回合初','end':'回合末','hurt':'受击','hit':'命中'}

def validate_rule(rule, kind):
    if type(rule)!=dict or set(rule)!={'event','op','value','chance','condition','once'}:
        raise ValueError('规则字段不完整或包含未知项')
    event,op,value=rule['event'],rule['op'],rule['value']
    if not all(type(rule[k]) is str for k in ('event','op','condition')):
        raise ValueError('事件、操作和条件应为字符串')
    if op not in LIMITS or type(value) is not int or not 1<=value<=LIMITS[op]:
        raise ValueError('不支持的动作或数值越界')
    if type(rule['once']) is not bool or type(rule['chance']) is not int or not 1<=rule['chance']<=100:
        raise ValueError('触发概率或次数标记无效')
    if rule['condition'] not in ('always','low','first'):
        raise ValueError('未知触发条件')
    if kind=='passive':
        if event not in ('entry','start','end','hurt') or op not in PASSIVE or rule['condition']=='first':
            raise ValueError('被动的时点、条件或作用对象不符合约定')
    elif kind!='move' or event!='hit':raise ValueError('技能仅接受命中后规则')

def validate_config(config):
    for kind,items in [('move',config['moves'].values()),('passive',config['units'])]:
        for item in items:
            rules=item.get('effects',[])
            if type(rules) is not list or len(rules)>12:raise ValueError('每个对象最多支持 12 条规则')
            if rules and config.get('engine')!='events-v1':raise ValueError('效果需要启用事件引擎')
            for rule in rules:validate_rule(rule,kind)

def absorb(unit,points):
    """先扣独立的护盾点，返回实际扣血与护盾承受的点数。"""
    guard=min(points,unit.barrier)
    unit.barrier-=guard
    lost=min(unit.hp,points-guard)
    unit.hp-=lost
    return lost,guard

def enabled(u,r,key,first):
    if r['once'] and key in u.consumed:return '已用'
    if r['condition']=='low' and 2*u.hp>u.maxhp:return '未到半血'
    if r['condition']=='first' and not first:return '不满足先手'
    return None

def fire(b,side,event,log,move=None,direct=0,first=False):
    actor=b.front(side)
    if actor.hp<=0:return
    foe=b.front(1-side)
    origin=move if move is not None else '被动'
    rules=b.rules_for(move) if move is not None else actor.spec.get('effects',())
    for n,r in enumerate(rules):
        if event!=r['event']:continue
        key=('move:'+move if move is not None else 'passive')+'#'+str(n)
        op,val=r['op'],r['value']
        target=actor if op in SELF else foe
        e=dict(turn=b.turn,side=side,actor=actor.name,target=target.name,event=event,rule=key,
               op=op,value=val,chance=r['chance'],amount=0)
        b.last_events.append(e)
        reason=enabled(actor,r,key,first)
        if not target.hp:reason='目标已退场'
        if reason:
            e['status']=reason
            continue
        if r['chance']<100:
            e['roll']=int(b.rng.random()*100)+1
            if e['roll']>r['chance']:
                e['status']='概率未触发'
                continue
        amt=0
        if op in ('fixed','loss_pct'):
            raw=val if op=='fixed' else max(1,round(target.maxhp*val/100))
            amt,e['absorbed']=absorb(target,raw)
        elif op in ('heal_pct','drain_pct'):
            amt=actor.recover((direct if op=='drain_pct' else actor.maxhp)*val/100)
        elif op=='barrier':
            amt=min(val,actor.maxhp-actor.barrier)
            actor.barrier+=amt
        elif op=='purge':
            amt=foe.boost
            foe.boost=0
        elif op=='cleanse':
            amt=actor.control
            actor.control=0
        elif op=='immunity':
            amt=max(0,val-actor.immune)
            actor.immune+=amt
        elif op=='stun':
            if foe.immune:e['status']='免控'
            else:
                amt=max(0,val-foe.control)
                foe.control+=amt
        elif op=='pp':
            for name in foe.pp:
                cost=min(val,foe.pp[name])
                foe.pp[name]-=cost
                amt+=cost
        elif op=='boost':
            amt=min(val,2-actor.boost)
            actor.boost+=amt
        else:raise ValueError('未注册的效果 '+op)
        e['amount']=amt
        applied=bool(amt or e.get('absorbed'))
        e.setdefault('status','生效' if applied else '无变化')
        if applied and r['once']:actor.consumed.add(key)
        if applied or e['status']=='免控':
            msg=f"第{b.turn}回合 {actor.name}〔{TIMES[event]}·{origin}〕{target.name} {LABELS[op]} {amt}"
            if e.get('absorbed'):msg+=f"（护盾吸收 {e['absorbed']}）"
            if e['status']=='免控':msg+='（免控）'
            if op in ('fixed','loss_pct'):msg+=f'，余 {target.hp}'
            log.append(msg)

def forecasts(u,v,m,key,base):
    """行动前的近似期望。先手条件未知时只计成单独特征，不偷看对方选择。"""
    hit=m.get('accuracy',1) if not u.control else 0
    direct=min(v.hp,max(0,base-v.barrier))
    rest=max(0,v.barrier-base)
    bonus=healing=0.0
    extra={}
    for i,r in enumerate(m.get('effects',())):
        if enabled(u,r,'move:'+key+'#'+str(i),True):continue
        weight=r['chance']/100
        if r['condition']=='first':
            extra['conditional_first']=hit*weight
            continue
        val,op=r['value'],r['op']
        if op=='fixed':bonus+=weight*val
        elif op=='loss_pct':bonus+=weight*max(1,round(v.maxhp*val/100))
        elif op=='drain_pct':healing+=weight*val*direct/u.maxhp/100
        elif op=='heal_pct':healing+=weight*val/100
        elif op=='barrier':extra['barrier_gain']=hit*weight*min(val,u.maxhp-u.barrier)/u.maxhp
        elif op=='pp':extra['pp_loss']=hit*weight*sum(min(p,val) for p in v.pp.values())/max(1,sum(v.pp.values()))
        elif op=='stun':extra['can_stun']=hit*weight*float(not v.immune and not v.control)
        elif op=='boost':extra['can_boost']=hit*weight*float(u.boost<2)
        elif op=='purge':extra['can_clear']=hit*weight*v.boost/2
        elif op=='immunity':extra['can_resist']=hit*weight*float(not u.immune)
    extra['chip_barrier']=hit*min(v.barrier,base+bonus)/v.maxhp
    return min(v.hp,direct+max(0,bonus-rest)),direct,healing,extra
