/* Pure battle state. Captured images stay in the browser and are not exported. */
(function(root) {
  "use strict";
  const slots=[5,1,2,3,4];
  function blank() {
    return {turn:null, me:{name:null,hp:null,max:null,pct:null},enemy:{name:null,pct:null,digits:null},
      status:"unknown",skills:slots.map(slot=>({slot,name:null,pp:null,max_pp:null})),raw:{},observed:0,total:15};
  }
  const valid=x=>x!==null&&x!==undefined&&Number.isFinite(x);
  const copy=x=>JSON.parse(JSON.stringify(x));
  const identified=p=>Boolean(p?.name&&p.source!=="unverified");
  const samePet=(a,b)=>identified(a)&&identified(b)&&(a.id&&b.id?a.id===b.id:a.name===b.name);
  function confirmName(pet,name) {
    if(name===pet.name)return {...pet,source:"manual"};
    const {id,element,...rest}=pet;
    return {...rest,name,source:"manual"};
  }
  const signed=n=>(n>0?"+":"")+String(n).replace("-","−");
  function signature(s) {
    return JSON.stringify([s.turn,s.me.name,s.me.id,identified(s.me),s.me.hp,s.me.max,
      s.enemy.name,s.enemy.id,identified(s.enemy),s.enemy.pct,s.enemy.digits,s.status,s.status_hint,
      s.skills.map(a=>[a.slot,a.name,a.pp,a.max_pp])]);
  }
  function changes(a,b) {
    const list=[];
    if(!a)return [{side:"neutral",text:"首次记录",value:""}];
    if(b.turn>a.turn+1) list.push({side:"neutral",text:"中间未读取",value:(b.turn-a.turn-1)+" 回合"});
    for(const side of ["me","enemy"]) {
      const prev=a[side],cur=b[side];
      if(!identified(prev)||!identified(cur)) continue;
      if(!samePet(prev,cur)) {
        list.push({side,text:(side==="me"?"我方":"对方")+"换上",value:cur.name}); continue;
      }
      if(side==="me"&&prev.max===cur.max&&valid(prev.hp)&&valid(cur.hp)&&prev.hp!==cur.hp) {
        list.push({side,text:"我方体力",value:signed(cur.hp-prev.hp)});
      }
      if(side==="enemy"&&valid(prev.pct)&&valid(cur.pct)&&prev.pct!==cur.pct)
        list.push({side,text:"对方体力",value:signed(+(cur.pct-prev.pct).toFixed(2))+" 百分点"});
    }
    if(samePet(a.me,b.me)) {
      b.skills.forEach((cur,i)=>{
        const prev=a.skills[i];
        if(cur.name&&prev.name===cur.name&&cur.max_pp===prev.max_pp&&valid(cur.pp)&&valid(prev.pp)&&prev.pp!==cur.pp)
          list.push({side:"me",text:cur.name,value:"PP "+signed(cur.pp-prev.pp)});
      });
    }
    if(!list.length)list.push({side:"neutral",text:"已记录",value:""});
    return list;
  }
  // Candidate maximum HP values must admit integer HP at both endpoints.
  // Round to nearest by default. "floor" handles a game that truncates its display.
  function bounds(value,digits,mode="round") {
    if(!valid(value)||value<0||value>100||![0,1,2].includes(digits)) throw Error("百分比应在 0 至 100 之间，最多两位小数。");
    const factor=10**digits;
    const k=Math.round(value*factor);
    return [2*k-(mode==="floor"?0:1),2*k+(mode==="floor"?2:1),200*factor];
  }
  function interval([lo,hi,den],m) {
    return [Math.max(0,Math.ceil(lo*m/den)), Math.min(m,Math.ceil(hi*m/den)-1)];
  }
  function possible(sampleList,mode="round",known=null) {
    if(!sampleList.length&&known===null) return [];
    if(known!==null&&(!Number.isInteger(known)||known<1||known>99999))throw Error("体力上限需为 1 至 99999 的整数。");
    let start=known||1,stop=known||99999;
    const work=sampleList.map(s=>{
      if(!Number.isInteger(s.loss)||s.loss<=0||s.loss>99999||s.before<=s.after)
        throw Error("请填写下降前后的百分比和正整数净扣血。");
      const a=bounds(s.before,s.fromDigits,mode),b=bounds(s.after,s.toDigits,mode);
      start=Math.max(start,s.loss);
      const gap=a[0]/a[2]-b[1]/b[2];
      if(gap>0)stop=Math.min(stop,Math.ceil(s.loss/gap)+1);
      return {a,b,loss:s.loss};
    });
    const result=[];
    for(let m=start;m<=stop;m++){
      let feasible=true;
      for(const s of work){
        const a=interval(s.a,m),b=interval(s.b,m);
        if(Math.max(a[0]-s.loss,b[0])>Math.min(a[1]-s.loss,b[1])) {feasible=false;break;}
      }
      if(feasible)result.push(m);
    }
    return result;
  }
  function estimate(entry,enemy) {
    if(!entry||!enemy||enemy.source==="unverified"||!valid(enemy.pct))return null;
    const span=bounds(enemy.pct,enemy.digits??1,entry.mode);
    let lo=Infinity,hi=-Infinity,min=Infinity,max=-Infinity,count=0;
    for(const n of entry.candidates) {
      const [l,h]=interval(span,n);
      if(l>h)continue;
      count++;lo=Math.min(l,lo);hi=Math.max(h,hi);min=Math.min(min,n);max=Math.max(max,n);
    }
    return count?{lo,hi,min,max,count}:null;
  }
  // A live read needs agreement on the round and identities before we replace
  // an earlier reading. Blank frames and unrecognized fields never become zero.
  class Stable {
    constructor() { this.reset(); }
    reset() {this.last=null;}
    accept(s) {
      if(!s||!s.usable){this.reset();return false;}
      const fingerprint=signature(s);
      const confirmed=this.last===fingerprint;
      this.last=fingerprint;
      return confirmed;
    }
  }
  class Journal {
    constructor(){this.clear();}
    clear(){
      this.readings=[];this.pictures=new Map();this.known=new Map();
      this.statusByTurn=new Map();this.constraints=new Map();
    }
    get last(){return this.readings[this.readings.length-1]||null;}
    get rounds(){
      const m=new Map();
      this.readings.forEach(s=>m.set(s.turn,s));
      return [...m.values()];
    }
    key(side,pet){
      for(const [key,entry] of this.known)
        if(entry.side===side&&samePet(pet,entry.pet))return key;
      return side+"|"+(pet.id?"id:"+pet.id:"name:"+pet.name);
    }
    store(s,portraits=[],replace=false) {
      if(!Number.isInteger(s.turn)||s.turn<1||s.turn>999)return "invalid";
      const before=this.last;
      if(!replace&&before&&s.turn<before.turn)return "restart";
      if(replace&&before&&this.readings.length>1&&s.turn<this.readings[this.readings.length-2].turn)return "restart";
      if(!replace&&before&&s.turn===before.turn&&before.locked)return "locked";
      if(!replace&&identified(s.me)&&s.status==="unknown"&&this.statusByTurn.has(s.turn+"|"+s.me.name))
        s.status=this.statusByTurn.get(s.turn+"|"+s.me.name);
      if(!replace&&before&&signature(before)===signature(s))return "same";
      if(replace&&before)this.readings.pop();
      if(replace) {
        this.known.clear();
        for(const row of this.readings)this.remember(row);
      }
      if(identified(s.me)&&s.status!=="unknown")this.statusByTurn.set(s.turn+"|"+s.me.name,s.status);
      else if(replace)this.statusByTurn.delete(s.turn+"|"+s.me.name);
      s.at=s.at||new Date().toISOString();
      s.events=changes(this.last,s);
      this.readings.push(s);
      this.remember(s,portraits);
      if(replace)for(const id of this.pictures.keys())if(!this.known.has(id))this.pictures.delete(id);
      return "added";
    }
    remember(s,pics=[]) {
      ["me","enemy"].forEach((side,i)=>{
        const pet=s[side];
        if(!identified(pet))return;
        const id=this.key(side,pet);
        if(!this.known.has(id)&&this.roster(side).length>=6)return;
        if(pics[i])this.pictures.set(id,pics[i]);
        this.known.set(id,{pet,side,turn:s.turn});
      });
    }
    roster(side) {return [...this.known.values()].filter(x=>x.side===side);}
    picture(side,pet){return identified(pet)?this.pictures.get(this.key(side,pet)):null;}
    recentHigher() {
      if(!identified(this.last?.enemy)||!valid(this.last.enemy.pct))return null;
      for(let i=this.readings.length-2;i>=0;i--){
        const unit=this.readings[i].enemy;
        if(!samePet(unit,this.last.enemy))break;
        if(valid(unit.pct)&&unit.pct>this.last.enemy.pct)return unit;
      }
      return null;
    }
    saveEstimate(name,rows,mode,known) {
      if(!name||this.last?.enemy.source==="unverified")throw Error("请先核对对方精灵名。");
      if(!rows.length&&known===null){this.constraints.delete(name);return;}
      const candidates=possible(rows,mode,known);
      if(!candidates.length)throw Error("这些数据没有共同解，请核对净扣血、精灵和显示精度。");
      this.constraints.set(name,{rows,mode,known,candidates});
    }
    exportLines(){
      return this.readings.map(row=>{
        const inference=identified(row.enemy)&&this.constraints.get(row.enemy.name);
        const data={schema:"battle-screen-v1",...copy(row)};
        if(inference) {
          const {rows,mode,known}=inference;
          data.manual_enemy_evidence={rows,mode,known};
          data.enemy_hp_estimate=estimate(inference,row.enemy);
        }
        return JSON.stringify(data);
      }).join("\n")+"\n";
    }
  }
  const api={blank,slots,copy,valid,identified,samePet,confirmName,signature,changes,possible,estimate,Stable,Journal};
  if(typeof module!=="undefined")module.exports=api;
  else root.Battle=api;
})(globalThis);
