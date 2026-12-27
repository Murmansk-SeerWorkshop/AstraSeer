// Offline tests. Run with node --test liveboard/test_model.cjs
const test=require("node:test"),assert=require("node:assert/strict");
const B=require("./web/model.js"),R=require("./web/vision.js");

test("odds preserves the unchanged prefix and discards late replies after edits and reset",async()=>{
  const calls=[];
  const client=new B.OddsSync((body,signal)=>new Promise(done=>{
    calls.push({body,signal,reply:win=>done({ready:true,points:body.rows.map(r=>({
      turn:r.turn,win,draw:0,loss:1-win,source:"baseline"}))})});
  }),()=>{});
  const start={turn:1,me:{hp:800}},second={turn:2,me:{hp:650}};
  const first=client.sync([start,second]);
  calls[0].reply(.4);await first;
  await client.sync(B.copy([start,second]));
  assert.equal(calls.length,1);
  const early=client.sync([start,{turn:2,me:{hp:470}}]);
  assert.deepEqual(client.points.map(x=>x.turn),[1]);
  const latest=client.sync([{turn:1,me:{hp:700}},second]);
  assert.equal(client.points.length,0);
  assert.ok(calls[1].signal.aborted);
  calls[2].reply(.3);await latest;
  calls[1].reply(.6);await early;
  assert.deepEqual(client.points.map(x=>x.win),[.3,.3]);
  const stale=client.sync([start]);
  client.clear();
  assert.deepEqual(calls[4].body,{game:calls[0].body.game,rows:[]});
  calls[4].reply(.5);
  const next=client.sync([start]);
  assert.match(calls[5].body.game,/^[0-9a-f]{32}$/);
  assert.notEqual(calls[5].body.game,calls[0].body.game);
  calls[5].reply(.8);await next;
  calls[3].reply(.1);await stale;
  assert.equal(client.points[0].win,.8);
});
test("odds refuses malformed replies and predictions for unconfirmed turns, then retries",async()=>{
  const rows=[{turn:1}],point={turn:1,win:.5,draw:.1,loss:.4,source:"model"};
  let result={ready:true,points:[point]};
  const client=new B.OddsSync(async()=>result,()=>{});
  await client.sync(rows);
  assert.ok(client.error);assert.deepEqual(client.points,[]);
  const next=[{turn:1,me:{hp:333}}];
  for(const bad of [{turn:2},{win:-.1},{win:.6},{draw:null},{source:"unknown"}]){
    result={ready:true,points:[{...point,...bad}]};
    await client.sync(next,true);
    assert.ok(client.error);assert.deepEqual(client.points,[]);
  }
  result={ready:true,points:[point]};
  await client.sync(next,true);
  assert.equal(client.error,"");assert.deepEqual(client.points,[point]);
});

function snapshot(turn=1,hp=800,pct=100,pp=5,enemy="乙"){
  const s=B.blank();
  Object.assign(s,{turn,usable:true,source:"test"});
  Object.assign(s.me,{name:"甲",hp,max:1000,pct:hp/10});
  Object.assign(s.enemy,{name:enemy,pct,digits:1});
  Object.assign(s.skills[1],{name:"测试技能",pp,max_pp:5});
  return s;
}
test("two agreeing live reads required; blank screen invalidates confirmation",()=>{
  const gate=new B.Stable();
  assert.equal(gate.accept(snapshot()),false);
  assert.equal(gate.accept(B.blank()),false);
  assert.equal(gate.accept(snapshot()),false);
  assert.equal(gate.accept(snapshot()),true);
  assert.equal(gate.accept(snapshot(2)),false);
  assert.equal(gate.accept(snapshot(2,123)),false);
  assert.equal(gate.accept(snapshot(2,123)),true);
});
test("deduplication, zero counts and actual changes",()=>{
  const book=new B.Journal();
  assert.equal(book.store(snapshot()),"added");
  assert.equal(book.store(snapshot()),"same");
  book.store(snapshot(2,720,75,4));
  assert.deepEqual(book.last.events.map(e=>e.value),["−80","−25 百分点","PP −1"]);
  assert.equal(book.recentHigher().pct,100);
  book.store(snapshot(2,720,75,0));
  assert.equal(book.last.skills[1].pp,0);
  assert.equal(book.rounds.length,2);
  assert.equal(book.readings.length,3);
  assert.equal(book.store(snapshot(1)),"restart");
});
test("a switch is not damage or healing",()=>{
  const book=new B.Journal();
  book.store(snapshot(),["private-avatar","private-avatar"]);
  book.store(snapshot(2,800,8,5,"丙"));
  assert.equal(book.last.events[0].text,"对方换上");
  assert.equal(book.last.events.length,1);
  assert.equal(book.roster("enemy").length,2);
  assert.equal(book.recentHigher(),null);
  assert(!book.exportLines().includes("private-avatar"));
  book.clear();assert.equal(book.last,null);assert.equal(book.pictures.size,0);
});
test("partial OCR names never consume slots on either side or announce a switch",()=>{
  const book=new B.Journal();
  const original=snapshot();
  for(const side of ["me","enemy"])Object.assign(original[side],{name:"无极圣武",id:4800,source:"ocr"});
  book.store(original,["ours","theirs"]);
  for(const [i,raw] of ["L100无圣武","fr无圣武","羌圣武","无"].entries()){
    const row=snapshot(2+i,500,60,1);
    for(const side of ["me","enemy"])Object.assign(row[side],{name:raw,raw_name:raw,source:"unverified"});
    book.store(row,["bad","bad"]);
    assert.equal(book.last.me.raw_name,raw);
    assert(!book.last.events.some(e=>e.side!=="neutral"));
  }
  const back=B.copy(original);back.turn=6;
  back.me.name="无极·圣武";back.me.hp=650;
  book.store(back,["again"]);
  for(const side of ["me","enemy"])assert.equal(book.roster(side).length,1);
  assert.equal(book.roster("me")[0].pet.hp,650);
  assert.equal(book.picture("me",original.me),"again");
  assert.equal(book.picture("enemy",original.enemy),"theirs");
  assert(!book.last.events.some(e=>e.side!=="neutral"));
  assert(book.exportLines().includes("L100无圣武"));
});
test("a manual check of the unchanged name admits that side only",()=>{
  const book=new B.Journal(),s=snapshot();
  for(const side of ["me","enemy"])Object.assign(s[side],{name:"迹",raw_name:"Lv100迹",source:"unverified"});
  book.store(s);
  const edit=B.copy(s);
  edit.enemy=B.confirmName(edit.enemy,"迹");
  book.store(edit,[],true);
  assert.equal(book.roster("me").length,0);
  assert.equal(book.roster("enemy").length,1);
  assert.equal(book.last.enemy.source,"manual");
  assert.equal(book.last.enemy.raw_name,"Lv100迹");
  const changed=B.confirmName({name:"艾夏拉",id:3788,source:"ocr"},"迹");
  assert.equal(changed.id,undefined);
});
test("identity uncertainty breaks the HP evidence chain even when text is identical",()=>{
  const j=new B.Journal(),gap=snapshot(2,800,80);
  j.store(snapshot());j.saveEstimate("乙",[],"round",1200);
  gap.enemy.source="unverified";
  j.store(gap);
  assert.equal(j.recentHigher(),null);
  assert.equal(B.estimate(j.constraints.get("乙"),gap.enemy),null);
  assert.throws(()=>j.saveEstimate("乙",[],"round",999));
  const after=snapshot(2,800,80);
  assert.equal(j.store(after),"added");
  assert.equal(j.recentHigher(),null);
  const rows=j.exportLines().trim().split("\n").map(JSON.parse);
  assert.equal(rows[1].enemy_hp_estimate,undefined);
  assert.equal(rows[1].manual_enemy_evidence,undefined);
  assert.equal(rows[2].enemy_hp_estimate.max,1200);
});
test("six slots per side retain their first positions and allow reentry",()=>{
  const book=new B.Journal();
  for(let i=0;i<7;i++){
    const row=snapshot(1+i);row.me.name="我"+i;row.enemy.name="敌"+i;
    book.store(row,["m"+i,"e"+i]);
  }
  assert.equal(book.roster("me").length,6);
  assert.equal(book.roster("enemy").length,6);
  assert.equal(book.pictures.size,12);
  const row=snapshot(8,333);row.me.name="我0";row.enemy.name="敌0";
  book.store(row);
  assert.equal(book.roster("me")[0].pet.hp,333);
});
test("corrections apply to this turn only",()=>{
  const book=new B.Journal();
  book.store(snapshot());
  let edited=snapshot(1,877);
  edited.locked=true;edited.status="controlled";
  book.store(edited,[],true);
  assert.equal(book.store(snapshot()),"locked");
  assert.equal(book.last.me.hp,877);
  book.store(snapshot(2));
  assert.equal(book.last.status,"unknown");
  assert.equal(book.readings.length,2);
});
function choice(turn=1) {
  const s=snapshot(turn);
  Object.assign(s,{source:"live",choiceStable:true});
  Object.assign(s.me,{name:"帝皇之戎",id:4950,source:"ocr"});
  Object.assign(s.enemy,{name:"天奔流·东辉",id:4422,source:"ocr"});
  Object.assign(s.skills[0],{pp:0,max_pp:5});
  return s;
}
test("a decision exposes only visible names and bars, even after export",()=>{
  const book=new B.Journal(),s=choice();
  s.raw={private:"原文"};s.enemy.hp=1100;s.status_hint="controlled";
  book.store(s,["portrait","portrait"]);
  book.saveEstimate(s.enemy.name,[],"round",1200);
  const rows=book.exportLines().trim().split("\n").map(JSON.parse),before=B.copy(rows);
  const expect=[{turn:1,me:{name:"帝皇之戎",id:4950,source:"ocr",hp:800,max:1000},
    enemy:{name:"天奔流·东辉",id:4422,source:"ocr",pct:100}}];
  assert.deepEqual(B.oddsRows(rows),expect);
  assert.deepEqual(B.oddsRows(book.readings),expect);
  assert.deepEqual(rows,before);
  const output=B.oddsRows(rows);output[0].me.name="别名";
  assert.deepEqual(rows,before);
});
test("live and playing video need stable observations and two different visible PP counters",()=>{
  for(const source of ["live","video"]){
    const s=choice();s.source=source;
    assert.equal(B.oddsRows([s])[0].me.hp,800);
    for(const patch of [{choiceStable:false},{choiceStable:1},{usable:false},{edited:true},
                        {choiceConfirmed:false},{choiceConfirmed:"yes"},{skills:[]}]){
      assert.deepEqual(B.oddsRows([{...s,...patch}]),[{turn:1}]);
    }
    for(const patch of [{slot:1},{slot:"5"},{slot:6},{pp:null},{pp:1.2},{pp:-1},{pp:6},
                        {max_pp:null},{max_pp:0},{max_pp:100},{max_pp:"5"}]){
      const row=B.copy(s);Object.assign(row.skills[0],patch);
      assert.deepEqual(B.oddsRows([row]),[{turn:1}]);
    }
  }
});
test("export blocks desktop HUD replay from using a later or unconfirmed frame",()=>{
  const journal=new B.Journal();
  journal.store({...choice(),choiceStable:false});
  const after=choice();after.me.hp=150;journal.store(after);
  journal.store(choice(2));
  const rows=journal.exportLines().trim().split("\n").map(JSON.parse);
  assert.deepEqual(rows.map(row=>row.phase),["unknown","unknown",undefined]);
  assert.deepEqual(B.oddsRows(rows),B.oddsRows(journal.readings));
  assert.equal(journal.readings[0].phase,undefined);
});
test("unstable same-turn evidence survives temporary pauses but clears for a new game",()=>{
  for(const change of [
    s=>s.me.hp--,s=>s.enemy.pct--,s=>s.me.source="matched",s=>s.enemy.name="艾夏拉",
    s=>s.skills[1].pp--,s=>s.skills[1].name="另一招",s=>s.damage_events=[{}],s=>s.usable=false
  ]){
    const stable=new B.Stable(),early=choice();change(early);
    stable.observe(early);
    stable.reset();
    const next=choice();
    assert.equal(stable.accept(choice()),false);
    assert.equal(stable.accept(next),true);
    assert.equal(next.choiceConflict,true);
    assert.deepEqual(B.oddsRows([next]),[{turn:1}]);
    const fresh=choice(2);stable.observe(fresh);
    assert(B.choiceRow(fresh));
    stable.clear();
    const restart=choice();stable.observe(restart);
    assert(B.choiceRow(restart));
  }
  const gate=new B.Stable();
  assert.equal(gate.accept(choice()),false);
  const near=choice();near.enemy.source="matched";
  assert.equal(gate.accept(near),false);
});
test("an unchanged paused video frame can become stable but never overwrite a correction",()=>{
  for(const change of [null,s=>s.edited=true,s=>s.choiceConfirmed=false,s=>s.source="image",
                       s=>s.enemy.source="matched",s=>s.damage_events=[{}]]){
    const j=new B.Journal(),paused=choice(),moving=choice();
    paused.source=moving.source="video";paused.choiceStable=false;paused.media_time=1;moving.media_time=2;
    if(change)change(paused);
    j.store(paused);
    assert.deepEqual(B.oddsRows(j.readings),[{turn:1}]);
    assert.equal(j.store(moving),"same");
    assert.equal(j.readings.length,1);
    assert.equal(j.last.media_time,1);
    assert.equal(Boolean(B.oddsRows(j.readings)[0].me),!change);
  }
  const j=new B.Journal(),paused=choice(),moving=choice();
  paused.source=moving.source="video";paused.choiceStable=false;moving.me.hp--;
  j.store(paused);j.store(moving);
  assert.deepEqual(B.oddsRows(j.readings),[{turn:1}]);
});
test("single images and independent manual entries require explicit confirmation",()=>{
  for(const source of ["image","manual"]){
    const s=choice();s.source=source;s.edited=true;
    for(const flag of [undefined,false,1,"true"]){
      s.choiceConfirmed=flag;
      assert.deepEqual(B.oddsRows([s]),[{turn:1}]);
    }
    s.choiceConfirmed=true;s.skills=[];s.usable=false;
    for(const side of ["me","enemy"])s[side]=B.confirmName(s[side],s[side].name);
    delete s.me.id;
    const row=B.oddsRows([s])[0];
    assert.deepEqual(row.me,{name:"帝皇之戎",hp:800,max:1000,source:"manual"});
    assert.equal(row.enemy.source,"manual");
  }
  assert.deepEqual(B.oddsRows([{...choice(),source:"image"}]),[{turn:1}]);
});
test("the original unreadable frame itself can be repaired, but not replaced by a later frame",()=>{
  const gate=new B.Stable(),j=new B.Journal(),first=choice();
  first.usable=false;first.me.hp=null;
  gate.observe(first);
  j.store(first);
  const newer=choice();gate.observe(newer);
  assert(!B.choiceRow(newer));
  const correction=B.copy(first);correction.me.hp=700;correction.choiceConfirmed=true;
  assert.equal(j.correctAt(0,correction),"added");
  assert.equal(B.oddsRows(j.readings)[0].me.hp,700);
});
test("incomplete, ambiguous, impossible or already settled inputs remain breaks",()=>{
  for(const change of [
    {phase:"行动结束"},{phase:"补位"},{phase:"settlement"},{source:"demo"},{experimental:true},
    {source:"demo",choiceConfirmed:true},{trial:true},{me:{trial_only:true}},{enemy:{experimental:true}},
    {events:[{kind:"damage"}]},{events:"出手"},
    {confidence:"candidate"},{schema:"other"},{settled:true},{wait:true},{replacement:true},
    {skill_events:[{}]},{damage_events:[{amount:0}]},{heal_events:[{}]},{switch_events:[{}]},
    {item_events:[{}]},{events:[{side:"me",text:"测试技能",value:"PP −1"}]},
    {me:{source:"matched"}},{me:{confidence:"candidate"}},{enemy:{source:"unverified"}},
    {enemy:{percent_conflict:true}},{enemy:{slot_pending:true}},{enemy:{name:"未知"}},
    {me:{name:null}},{me:{id:0}},{me:{id:"4950"}},{me:{hp:0}},{me:{hp:1001}},
    {me:{hp:"800"}},{me:{max:100000}},{enemy:{pct:null}},{enemy:{pct:0}},
    {enemy:{pct:100.01}},{enemy:{pct:NaN}},{enemy:{pct:Infinity}}
  ]){
    const s=choice();s.edited=true;s.choiceConfirmed=true;
    if(change.me||change.enemy)Object.assign(change.me?s.me:s.enemy,change.me||change.enemy);
    else Object.assign(s,change);
    assert.deepEqual(B.oddsRows([s]),[{turn:1}],JSON.stringify(change));
  }
});
test("later readings cannot backfill a choice after an uncertain opening or settlement",()=>{
  for(const mutate of [
    s=>s.me.hp=null,s=>s.enemy.source="matched",s=>s.skills=[],s=>s.damage_events=[{}],
    s=>s.skill_events=[{}],s=>s.phase="结算",s=>s.choiceStable=false
  ]){
    const s=choice();mutate(s);
    const later=choice();later.me.hp=550;later.skills[1].pp=4;
    later.enemy=B.confirmName(later.enemy,"艾夏拉");later.choiceConfirmed=true;
    assert.deepEqual(B.oddsRows([s,later,choice()]),[{turn:1}]);
  }
});
test("journal deltas and a later correction cannot erase a typed settlement event",()=>{
  const j=new B.Journal();
  j.store({...choice(),events:[{kind:"damage",side:"me",amount:25}]});
  assert.deepEqual(B.oddsRows(j.readings),[{turn:1}]);
  assert.equal(j.correctAt(0,{...choice(),choiceConfirmed:true}),"added");
  assert.deepEqual(B.oddsRows(j.readings),[{turn:1}]);
});
test("one immutable decision per turn, including missing turns, cross-turn changes and the cap",()=>{
  const j=new B.Journal(),later=choice();later.me.hp=375;later.skills[1].pp=3;
  j.store(choice());j.store(later);
  const next=choice(2);next.me.hp=320;next.skills[1].pp=2;
  j.store(next);j.store({...choice(4),choiceStable:false});j.store(choice(50));j.store(choice(51));
  const out=B.oddsRows(j.readings);
  assert.deepEqual(out.map(r=>[r.turn,r.me?.hp]),[[1,800],[2,320],[4,undefined],[50,800]]);
  assert.deepEqual(B.oddsRows([null,{},choice("2"),choice(0),choice(1.5),choice(51)]),[]);
});
test("historical correction retains the suffix, snapshot time, evidence and surviving portraits",()=>{
  const j=new B.Journal(),first=choice(),second=choice(2),last=choice(3);
  first.me.source="matched";first.at="2026-01-01T01:00:00Z";
  second.me.hp=750;last.me.hp=700;
  j.store(first,["old","enemy"]);j.store(second,["new"]);j.store(last);
  j.saveEstimate(last.enemy.name,[],"round",1200);
  assert.deepEqual(B.oddsRows(j.readings)[0],{turn:1});
  const edit=B.copy(first);
  edit.me=B.confirmName(edit.me,first.me.name);edit.me.hp=900;
  edit.at="2027-01-01T01:00:00Z";edit.choiceConfirmed=true;
  assert.equal(j.correctAt(0,edit),"added");
  assert.deepEqual(B.oddsRows(j.readings).map(r=>r.me.hp),[900,750,700]);
  assert.equal(j.readings[0].at,first.at);
  assert.equal(j.readings[1].events[0].value,"−150");
  assert.equal(j.last.events[0].value,"−50");
  assert.equal(j.picture("me",last.me),"new");
  assert.equal(j.picture("enemy",last.enemy),"enemy");
  const exported=j.exportLines().trim().split("\n").map(JSON.parse);
  assert.deepEqual(exported.map(r=>r.enemy_hp_estimate.max),[1200,1200,1200]);
  assert.equal(exported[0].edited,true);
  assert.equal(exported[0].schema,"battle-screen-v1");
  assert(!j.exportLines().includes("portrait"));
});
test("correction rebuilds side identities and inherited status, without deduplication or bypass",()=>{
  const j=new B.Journal(),first=choice(),next=choice();
  first.status="controlled";first.enemy=B.confirmName(first.enemy,"艾夏拉");
  first.skill_events=[{side:"me",name:"已出招"}];
  next.me.hp=600;
  j.store(first,["ours","obsolete"]);j.store(next,["ours","rival"]);
  assert.equal(j.last.status,"controlled");
  const edit=B.copy(next);edit.status="immune";edit.choiceConfirmed=true;edit.locked=true;
  assert.equal(j.correctAt(0,edit),"added");
  assert.equal(j.readings.length,2);
  assert.equal(j.last.status,"immune");
  assert.equal(j.statusByTurn.get("1|帝皇之戎"),"immune");
  assert.equal(j.roster("enemy").length,1);
  assert.equal(j.pictures.size,2);
  assert.equal(j.picture("enemy",first.enemy),undefined);
  assert.equal(j.last.events[0].text,"已记录");
  assert.deepEqual(B.oddsRows(j.readings),[{turn:1}]);
});
test("invalid historical edits are atomic; a same-turn correction keeps later observations",()=>{
  const j=new B.Journal();
  for(const turn of [1,2,3])j.store(choice(turn));
  const original=j.exportLines();
  for(const index of [-1,0.5,"1",3])assert.equal(j.correctAt(index,choice()),"invalid");
  for(const row of [null,{},choice(0),choice(1000)])assert.equal(j.correctAt(1,row),"invalid");
  assert.equal(j.correctAt(0,choice(3)),"restart");
  assert.equal(j.correctAt(2,choice(1)),"restart");
  assert.equal(j.exportLines(),original);
  assert.equal(j.correctAt(1,choice(1)),"added");
  assert.deepEqual(j.readings.map(r=>r.turn),[1,1,3]);
  assert.equal(j.last.events[0].text,"中间未读取");
});
test("retiming a reading never promotes a former mid-turn row to an opening",()=>{
  const j=new B.Journal(),later=choice(2);later.me.hp=400;
  j.store(choice(2));j.store(later);j.store(choice(4));
  assert.equal(j.correctAt(0,{...choice(1),choiceConfirmed:true}),"added");
  assert.deepEqual(B.oddsRows(j.readings).map(r=>r.me?.hp),[800,undefined,800]);
  assert.equal(j.correctAt(1,{...later,turn:3,choiceConfirmed:true}),"added");
  assert.deepEqual(B.oddsRows(j.readings).map(r=>r.me?.hp),[800,undefined,800]);
});
test("an explicit unknown status also clears inherited annotations on the suffix",()=>{
  const j=new B.Journal(),s=choice();s.status="controlled";
  j.store(s);
  for(const hp of [700,600]){
    const next=choice();next.me.hp=hp;j.store(next);
  }
  assert.equal(j.last.status,"controlled");
  assert.equal(j.correctAt(1,{...B.copy(j.readings[1]),status:"unknown"}),"added");
  assert.equal(j.last.status,"unknown");
  assert(!j.statusByTurn.has("1|帝皇之戎"));
});
test("100% without measurements cannot determine maximum HP",()=>{
  const e=snapshot().enemy;
  assert.deepEqual(B.possible([]),[]);
  assert.equal(B.estimate(null,e),null);
  const q=B.estimate({candidates:B.possible([],"round",1080),mode:"round"},e);
  assert.deepEqual([q.lo,q.hi],[1080,1080]);
  assert.throws(()=>B.possible([{before:0,after:100,loss:30}]));
});
test("integer HP and multiple independent observations",()=>{
  const s={before:80,after:60,loss:240,fromDigits:1,toDigits:1};
  const t={before:100,after:75,loss:300,fromDigits:1,toDigits:1};
  const a=B.possible([s]),c=B.possible([s,t]);
  assert(a.length>1&&a.includes(1200));
  assert(c.length<a.length&&c.includes(1200));
  const q=B.estimate({mode:"round",candidates:a},{pct:60,digits:1});
  assert(q.lo<=720&&q.hi>=720);
  assert.equal(B.possible([s,{...s,loss:600}]).length,0);
  assert.deepEqual(B.possible([s],"round",1200),[1200]);
  assert.deepEqual(B.possible([s],"round",900),[]);
});
test("bounds do not discard genuine HP under either display convention",()=>{
  for(const mode of ["round","floor"])for(const digits of [0,1,2]){
    const m=1237,p=10**digits,show=x=>Math[mode](x*100*p/m)/p;
    for(let hp=220;hp<=m;hp+=47){
      const row={before:show(hp),after:show(hp-173),fromDigits:digits,toDigits:digits,loss:173};
      assert.deepEqual(B.possible([row],mode,m),[m]);
      const now=B.estimate({mode,candidates:[m]},{pct:show(hp-173),digits});
      assert(now.lo<=hp-173&&now.hi>=hp-173);
    }
  }
});
test("external HP evidence stays scoped to the opponent",()=>{
  const j=new B.Journal();
  j.store(snapshot());
  j.saveEstimate("乙",[],"round",1200);
  j.store(snapshot(2,540,90,3,"丙"));
  const [a,b]=j.exportLines().trim().split("\n").map(JSON.parse);
  assert.equal(a.enemy_hp_estimate.max,1200);
  assert.equal(b.enemy_hp_estimate,undefined);
});
function syntheticImage(w,h){
  const frame={data:new Uint8ClampedArray(w*h*4),width:w,height:h};
  frame.fill=(x,y,a,b,r,g,blue)=>{
    for(let j=y;j<y+b;j++)for(let i=x;i<x+a;i++) frame.data.set([r,g,blue,255],(w*j+i)*4);
  };
  return frame;
}
test("name contrast keeps strokes above dark, pale and gold HUD rows",()=>{
  const name=syntheticImage(100,20);
  name.fill(0,0,100,20,25,53,96);
  name.fill(0,6,100,6,184,162,192);
  name.fill(0,12,100,3,255,232,154);
  name.fill(45,2,10,16,244,241,250);
  // A saturated highlight with a weak blue channel must not become text.
  name.fill(10,2,5,16,255,233,68);
  assert.equal(R.nameContrast(name),true);
  const pixel=(x,y)=>Array.from(name.data.subarray(4*(100*y+x),4*(100*y+x+1)));
  for(const y of [3,8,13]){
    assert.deepEqual(pixel(2,y),[33,33,33,255]);
    assert.deepEqual(pixel(10,y),[33,33,33,255]);
    assert(pixel(46,y)[0]>235);
  }
});
test("a dark overlay can dim the name below the usual white threshold",()=>{
  const plate=syntheticImage(400,32);
  plate.fill(0,0,400,32,16,20,30);
  plate.fill(210,8,26,17,96,98,102);
  assert.equal(R.nameContrast(plate),true);
  assert(plate.data[(10*400+220)*4]>220);
  assert(plate.data[(10*400+60)*4]<50);
});
test("a blank nameplate with horizontal decorations remains blank",()=>{
  const plate=syntheticImage(404,36);
  plate.fill(0,0,404,36,184,183,166);
  plate.fill(0,20,404,5,255,230,182);
  R.nameContrast(plate);
  assert(plate.data.every((v,i)=>v===(i%4===3?255:33)));
});
test("dark nameplates keep their color until a row reaches the desktop threshold",()=>{
  const plate=syntheticImage(100,20);
  plate.fill(0,0,100,20,26,57,111);
  plate.fill(5,4,22,12,240,236,228);
  plate.fill(0,12,60,1,250,222,210);
  const raw=plate.data.slice();
  assert.equal(R.nameContrast(plate),false);
  assert.deepEqual(plate.data,raw);
  // For width 100, index 30 of the sorted row is 80, just above 35% of 228.
  plate.fill(0,12,70,1,150,111,80);
  assert.equal(R.nameContrast(plate),true);
});
test("one OCR montage processes only the two name crops before scaling",()=>{
  const reads=[],draws=[],old=globalThis.document;
  let dark=false;
  const frame={getContext:()=>({getImageData(x,y,w,h){
    reads.push([x,y,w,h]);
    const crop=syntheticImage(w,h);
    if(dark)crop.fill(0,0,w,h,21,50,114);
    else crop.fill(0,0,w,h,193,182,144);
    return crop;
  }})};
  globalThis.document={createElement:()=>({getContext(){return {
    fillRect(){},putImageData:crop=>{this.crop=crop;},drawImage:(...args)=>draws.push(args)
  };}})};
  try {
    const montage=R.pack(frame);
    assert.deepEqual([montage.width,montage.height],[1120,760]);
    assert.deepEqual(reads,[[197,0,417,36],[1100,0,404,36]]);
    const names=draws.filter(([src])=>src!==frame);
    assert.deepEqual(names.map(args=>args.slice(-4)),[[10,10,615,53],[10,100,615,54]]);
    for(const [src] of names)assert.equal(src.crop.data[0],33);
    assert.equal(draws.filter(([src])=>src===frame).length,13);
    dark=true;draws.length=0;
    R.pack(frame);
    assert.equal(draws.length,15);
    assert(draws.every(([src])=>src===frame));
  } finally {
    if(old===undefined)delete globalThis.document;else globalThis.document=old;
  }
});
test("outer endpoints of opposing bars identify the game amid padding",()=>{
  const f=syntheticImage(1200,780);
  assert.equal(R.findBars(f),null);
  f.fill(146,123,220,12,239,118,62);f.fill(716,123,240,12,239,118,62);
  const rect=R.findBars(f);
  assert(rect);
  assert(Math.abs(rect.x*f.width-50)<3);
  assert(Math.abs(rect.y*f.height-100)<3);
  assert(Math.abs(rect.w*f.width-1000)<3);
  assert(Math.abs(rect.h*f.height-562.5)<3);
});
test("untrained, blank or contradictory status icons are not labeled",()=>{
  const icons=syntheticImage(328,60),cache=[];
  const mark=(x,col)=>{icons.fill(x,13,26,25,235,225,225);icons.fill(x+5,18,16,14,...col);};
  assert.equal(R.matchStatus(icons,cache),null);
  assert.throws(()=>R.teach(cache,"immune",R.iconPatch(icons,28,25)));
  mark(15,[0,20,100]);
  R.teach(cache,"controlled",R.iconPatch(icons,28,25));
  assert.equal(R.matchStatus(icons,cache),"controlled");
  assert.throws(()=>R.teach(cache,"immune",R.iconPatch(icons,28,25)));
  icons.data.fill(0);assert.equal(R.matchStatus(icons,cache),null);
  mark(53,[0,20,100]);assert.equal(R.matchStatus(icons,cache),"controlled");
  mark(91,[175,40,25]);R.teach(cache,"immune",R.iconPatch(icons,104,25));
  assert.equal(R.matchStatus(icons,cache),null);
});

