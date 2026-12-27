// Offline tests. Run with node --test liveboard/test_model.cjs
const test=require("node:test"),assert=require("node:assert/strict");
const B=require("./web/model.js"),R=require("./web/vision.js");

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

