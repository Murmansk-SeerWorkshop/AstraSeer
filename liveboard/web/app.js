(() => {
"use strict";
const $=id=>document.getElementById(id);
const B=window.Battle, R=window.ScreenRegions;
const demo=window.SCREEN_EXAMPLE||null;
const icons={
  help:'<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 3.9 2c-1 .6-1.4 1-1.4 2m0 3.2v.15"/>',
  reset:'<path d="M3 4v6h6M3.5 10a8.5 8.5 0 1 1 1.4 7"/>',
  float:'<rect x="2.5" y="4" width="19" height="16" rx="2"/><rect x="11" y="11" width="8" height="6" rx="1"/><path d="m6 7 3 3"/>',
  import:'<path d="M3 13v5a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-5M12 3v12M7 8l5-5 5 5"/>',
  share:'<rect x="2" y="3" width="20" height="14" rx="2.5"/><path d="M8 21h8m-4-4v4m0-8V7m-3 3 3-3 3 3"/>',
  scan:'<path d="M9 3H5a2 2 0 0 0-2 2v4m0 6v4a2 2 0 0 0 2 2h4m6 0h4a2 2 0 0 0 2-2v-4m0-6V5a2 2 0 0 0-2-2h-4M3 12h18M8 8h8m-8 8h8"/>',
  play:'<path d="M6 4v16l13-8Z"/>',
  pause:'<path d="M8 5v14m8-14v14" stroke-width="3"/>',
  stop:'<rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor"/>',
  crop:'<path d="M6 2v14q0 2 2 2h14M2 6h14q2 0 2 2v14"/>',
  pulse:'<path d="M2 13h5l3-9 4 16 3-10 2 3h3"/>',
  layers:'<path d="m2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5"/>',
  edit:'<path d="M14 5 18 9M4 20l1-5L17 3a2 2 0 0 1 3 3L8 19ZM12 20h8"/>',
  list:'<path d="M9 5h12M9 12h12M9 19h12M3 5h1M3 12h1M3 19h1"/>',
  download:'<path d="M12 3v11m-4-4 4 4 4-4M4 15v4q0 1 1 1h14q1 0 1-1v-4"/>',
  shield:'<path d="M12 2 3.5 5v6Q4 18 12 22q8-4 8.5-11V5ZM8.5 12l2.5 2.5 5-5"/>',
  arrow:'<path d="m10 6 6 6-6 6"/>',
  close:'<path d="m6 6 12 12M18 6 6 18"/>',
  bolt:'<path d="M14 2 4 14h7l-1 8L20 9h-7Z"/>',
  tools:'<path d="M3 6h18M3 12h18M3 18h18"/><path d="M8 4v4m8 2v4M7 16v4" stroke-width="3"/>',
  eye:'<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>'
};
function icon(id){return `<svg class="ico" aria-hidden="true" viewBox="0 0 24 24">${icons[id]||""}</svg>`;}
document.querySelectorAll("[data-icon]").forEach(n=>n.outerHTML=icon(n.dataset.icon));
const esc=s=>String(s??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const pct=(n,d=1)=>B.valid(n)?n.toFixed(d)+"%":"—";
const number=(n)=>B.valid(n)?String(n):"—";
const span=(min,max)=>min===max?min:min+"–"+max;
const modes={idle:"等待接入",image:"截图识别",video:"本地录屏",live:"实时读屏",demo:"截图示例",stopped:"已停止"};
const states={unknown:"状态待核",normal:"未受控",controlled:"受控",immune:"免控"};
const journal=new B.Journal(), stable=new B.Stable();
const frame=$("frame"), video=$("video"), dialog=$("popup");
const mainScreen=R.canvas(1680,945);
const templates=[];
function statusLabel(s) {
  if(s.status==="unknown"&&s.status_hint)return "疑似"+states[s.status_hint];
  return states[s.status]||states.unknown;
}
let info={engine:"",key:"",roster:[]},mode="idle",source=null,stream=null,rect=R.full(),cropMode="自动定位";
let frozen=false,latest=null,activeURL=null,session=0,busy=false,loopTimer=null,paintToken=0,toastTimer=0;
let floatWindow=null,manualAction=null,noticeText="",waiting=false,floatCache="";
let waitingForRead=false,seekTurn=null;
const odds=new B.OddsSync(sendOdds,drawOdds);
const isMoving=()=>mode==="live"||mode==="video";
const isSampling=()=>mode==="live"||(mode==="video"&&!video.paused);
function toast(message) {
  $("toast").textContent=message;$("toast").hidden=false;clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$("toast").hidden=true,4200);
}
function status(text,tone="",detail=""){
  noticeText=text;
  $("led").className=tone;
  $("readState").textContent=text;$("timing").textContent=detail;
  const h=$("sidebar").querySelector(".float-header span");
  if(h)h.textContent=text;
  syncFloat();
}
// Only display candidate counts. The browser's picker remains the sole way to share.
function watchGameWindow(initial){
  if(!initial||initial.state==="unsupported")return;
  function show({state,count,minimized}){
    let title,hint;
    if(state==="launcher"){
      title="已检测到赛尔号登录器";
      hint="请启动游戏，进入游戏后看板会自动检测";
    }else if(state!=="ok"){
      title="暂时无法检测游戏窗口";
      hint="看板会自动重试，也可以手动选择窗口";
    }else if(!count){
      title="暂未检测到赛尔号窗口";
      hint="打开游戏后会自动检测，也可以手动选择窗口";
    }else if(minimized===count){
      title=count===1?"赛尔号窗口已最小化":count+" 个赛尔号窗口均已最小化";
      hint="请先还原游戏窗口，再选择窗口共享";
    }else if(count>1){
      title="检测到 "+count+" 个赛尔号窗口";
      hint=(minimized?minimized+" 个已最小化，":"")+"请选择正在对战的窗口";
    }else{
      title="已检测到赛尔号窗口";
      hint="选择游戏窗口并确认共享后，才会读取画面";
    }
    $("welcome").classList.toggle("found",state==="ok"&&count>minimized);
    if($("windowTitle").textContent!==title)$("windowTitle").textContent=title;
    if($("windowHint").textContent!==hint)$("windowHint").textContent=hint;
  }
  let pending=false;
  async function refresh(){
    if(pending||mode!=="idle"||document.hidden||dialog.open)return;
    pending=true;
    const abort=new AbortController(),limit=setTimeout(()=>abort.abort(),5000);
    try{
      const res=await fetch("/api/window",{signal:abort.signal});
      if(!res.ok)throw Error();
      show(await res.json());
    }catch(_){show({state:"error"});}
    finally{clearTimeout(limit);pending=false;}
  }
  show(initial);
  setInterval(refresh,3000);
  document.addEventListener("visibilitychange",refresh);
}
function buttons(){
  $("mode").className="mode "+(isMoving()&&!frozen?"live":mode==="idle"?"":"still");
  $("mode").querySelector("span").textContent=frozen&&isMoving()?"已暂停":modes[mode];
  $("welcome").hidden=Boolean(source)||mode==="stopped"||Boolean(demo);
  $("pause").hidden=!isMoving();
  $("pause").innerHTML=icon(frozen?"play":"pause")+(frozen?"继续识别":"暂停识别");
  $("crop").disabled=!source||!!demo;
  $("read").disabled=!source||busy||!info.engine||isSampling()&&!frozen;
  $("read").hidden=isSampling()&&!frozen;
  $("stop").hidden=!isMoving();
  $("mediaTools").hidden=mode!=="video";
  $("export").disabled=!journal.last;
  $("inspect").disabled=!journal.last&&!latest;
  $("file").disabled=!!demo;
  $("mediaTools").classList.toggle("stopped",video.paused);
  document.querySelectorAll(".nav-reset").forEach(b=>b.disabled=!journal.last&&!latest&&!isMoving());
  syncFloat();
}
function enemyResult(row){
  const e=row?.enemy;
  return e?.name?B.estimate(journal.constraints.get(e.name),e):null;
}
function renderUnit(side,s){
  const ours=side==="me", pet=s[side], value=pet.pct;
  const team=journal.roster(side),title=ours?"我方":"对方", result=enemyResult(s);
  const name=esc(pet.name||"未识别");

  const pending=pet.source==="unverified";
  const trigger=pending?`<button data-do="correct" class="quiet inline" title="校对名称后加入阵容">名称待核${icon("edit")}</button>`:
    ours?`<button data-do="correct" class="quiet inline ${s.status!=="unknown"?"marked":""}" title="手动核对本回合状态" ${!s.turn?"disabled":""}>${statusLabel(s)}${icon("edit")}</button>`:
     `<button data-do="estimate" class="quiet inline" ${!pet.name?"disabled":""} title="输入实际净扣血与前后百分比">推算体力${icon("arrow")}</button>`;
  let hp,notes;
  if(ours){
    hp=`<b>${number(pet.hp)}</b><small>/ ${number(pet.max)}</small>`;
    notes=pet.element?esc(pet.element)+"系":"";
  }else if(result){
    hp=`<b>${span(result.lo,result.hi)}</b><small>/ ${span(result.min,result.max)}</small>`;
    notes="估算 · "+pct(pet.pct,pet.digits??1);
  }else {
    hp=`<b>${pct(value,pet.digits??1)}</b>`;
    notes=pending?"待核对精灵名":journal.constraints.has(pet.name)?"样本与读数冲突":pet.name?"体力上限未知":"";
  }
  let cells="";
  const active=team.findIndex(x=>B.samePet(x.pet,pet));
  team.forEach((unit,i)=>{
    const p=unit.pet,photo=journal.picture(side,p);
    const current=i===active;
    cells+=`<button class="portrait ${current?"active":""} ${p.pct===0?"dead":""}" data-do="pet" data-side="${side}" data-name="${esc(p.name)}" title="${esc(p.name)} · 回合 ${unit.turn} · ${pct(p.pct)}" aria-label="查看${esc(p.name)}的记录">${photo?`<img src="${photo}" alt="">`:esc(p.name.slice(-1))}</button>`;
  });
  if(active<0)cells+='<span class="mobile-placeholder">—</span>';
  for(let i=team.length;i<6;i++)cells+='<div class="slot" title="未观察到" aria-hidden="true"></div>';
  return `<div class="player"><h3><i class="tag">${title}</i><span title="${name}">${name}</span></h3>${trigger}</div>
    <div class="health">${hp}<em>${notes}</em></div>
    <div class="meter"><i style="width:${value??0}%"></i></div>
    <div class="mini-roster">${cells}<div class="unit-note">已见<b>${team.length} / 6</b></div></div>`;
}
function renderGraph() {
  const rows=journal.rounds.slice(-16), n=rows.length;
  const w=330,h=96, y=p=>7+(100-p)*.64;
  const last=rows[n-1]?.turn||0,first=rows[0]?.turn||0;
  const x=t=>n>1?30+(t-first)/(last-first)*(w-50):w-24;
  let svg=`<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img" aria-label="双方当前出战精灵体力，最近 ${n} 个有读数的回合">`;
  for(let p of [100,50,0]){
    svg+=`<path d="M26 ${y(p)}H323" stroke="#343741" stroke-dasharray="3 4" /><text x="0" y="${y(p)+4}">${p}</text>`;
  }
  if(n)svg+=`<path d="M${x(last)} 7V72" stroke="#575966" stroke-width="1" stroke-dasharray="2 3"/>`;
  for(const k of ["me","enemy"]){
    const color=k==="me"?"#ffcb43":"#ff5774";
    rows.forEach((r,i)=>{
      const p=r[k].pct,prev=rows[i-1];if(!B.valid(p))return;
      const xx=x(r.turn),yy=y(p);
      if(prev&&r.turn===prev.turn+1&&B.valid(prev[k].pct)&&B.samePet(prev[k],r[k]))
        svg+=`<path d="M${x(prev.turn)} ${y(prev[k].pct)}L${xx} ${yy}" fill="none" stroke="${color}" stroke-width="2.3" stroke-linejoin="round"/>`;
      const overlap=k==="me"&&r.me.pct===r.enemy.pct;
      svg+=`<circle cx="${xx}" cy="${yy}" r="${(i===n-1?4.7:2.7)+(overlap?2.3:0)}" fill="${color}" stroke="#121419" stroke-width="1.5"><title>第 ${r.turn} 回合 · ${esc(r[k].name)} ${pct(p)}</title></circle>`;
    });
  }
  let prevLabel=-60;
  rows.forEach((r,i)=>{
    const px=x(r.turn);
    if(i===n-1||(px-prevLabel>=52 && x(last)-px>=45)){
      svg+=`<text x="${px}" y="91" text-anchor="middle">${r.turn}</text>`;prevLabel=px;
    }
  });
  return svg+"</svg>"+(n<2?`<span class="center-note">${n?"已记录 1 个回合":"等待首个回合"}</span>`:"");
}
async function sendOdds(payload,signal){
  const abort=new AbortController(),limit=setTimeout(()=>abort.abort(),15000);
  const cancel=()=>abort.abort();
  signal?.addEventListener("abort",cancel,{once:true});
  try{
    const res=await fetch("/api/odds",{method:"POST",signal:abort.signal,
      headers:{"X-Hud-Key":info.key,"Content-Type":"application/json"},body:JSON.stringify(payload)});
    if(!res.ok)throw Error();
    return await res.json();
  }finally{
    clearTimeout(limit);signal?.removeEventListener("abort",cancel);
  }
}
const outcomes=[["win","胜"],["draw","平"],["loss","负"]];
function score(p,k){return pct(p[k]*100);}
function oddsGraph(points,turn){
  const first=Math.max(points[0]?.turn??turn,turn-15);
  const recent=points.filter(p=>p.turn>=first&&B.valid(p.win));
  if(!recent.length||first===turn)return "";
  const step=260/(turn-first),x=p=>20+(p.turn-first)*step;
  let lines='<svg viewBox="0 0 300 40" preserveAspectRatio="none" aria-hidden="true"><path style="--tone:#32353f" stroke-dasharray="3 4" d="M0 20H300"/>';
  for(const [k] of outcomes){
    const y=p=>4+32*(1-p[k]);
    // Keep isolated points visible. Never bridge a missing or rejected turn.
    const path=recent.map((p,i)=>(recent[i-1]?.turn===p.turn-1?"L":"M")+x(p)+" "+y(p)).join("");
    lines+=`<g class="${k}"><path d="${path}"/>${recent.map(p=>
      `<circle cx="${x(p)}" cy="${y(p)}" r="${p.turn===turn?3:2}"/>`).join("")}</g>`;
  }
  for(const p of recent){
    const label=outcomes.map(([k,n])=>n+" "+score(p,k)).join(" · ");
    lines+=`<rect x="${x(p)-step/2}" width="${step}" height="40"><title>第 ${p.turn} 回合 · ${label}</title></rect>`;
  }
  return lines+`</svg><div class="row"><span>第 ${first} 回合</span><span>第 ${turn} 回合</span></div>`;
}
function drawOdds(){
  const panel=$("odds"),note=$("oddsNote"),values=$("oddsValues"),chart=$("oddsChart");
  panel.hidden=!!demo;
  if(demo)return;
  const turn=journal.last?.turn, point=odds.points.at(-1);
  values.replaceChildren();chart.replaceChildren();
  panel.title=info.odds?.message||"需要支持胜平负估计的本机服务";
  if(!info.odds?.ready)note.textContent=info.odds?.message||"等待本机估计服务";
  else if(waitingForRead)note.textContent="当前画面待确认";
  else if(!turn)note.textContent="等待读取选招前画面";
  else if(turn>50)note.textContent="仅估计前 50 回合";
  else {
    const opening=journal.readings.find(r=>r.turn===turn);
    chart.innerHTML=oddsGraph(odds.points,turn);
    if(odds.pending)note.textContent="正在更新选招前估计…";
    else if(odds.error)note.innerHTML=esc(odds.error)+' <button class="small quiet" data-do="retryOdds">重试</button>';
    else if(point?.turn!==turn||!B.valid(point.win)){
      note.textContent=odds.rows.at(-1)?.me&&point?.message?point.message:
        opening?.choiceConflict?"早期画面不一致 · 暂停估计":"选招前读数待确认 · 可校对首条";
    }else{
      const timing=opening?.choiceConfirmed?"已核选招前":"推定选招前";
      note.textContent=`${timing} · ${point.source==="baseline"?"模拟基线":"模型估计"} · ${point.calibrated?"仅离线校准":"未校准"}`;
      panel.title=point.message||panel.title;
      values.innerHTML=outcomes.map(([k,n])=>`<span class="${k}">${n}<b>${score(point,k)}</b></span>`).join("");
    }
  }
  syncFloat();
}
function updateOdds(retry=false){
  if(!demo&&info.odds?.ready&&info.key)odds.sync(B.oddsRows(journal.readings),retry);
  drawOdds();
}
function skillItem(sk){
  const known=B.valid(sk.pp)&&B.valid(sk.max_pp), n=known?Math.min(20,sk.max_pp):5;
  const title=[sk.raw_name&&"原文 "+sk.raw_name,sk.kind, B.valid(sk.power)&&"图鉴威力 "+sk.power,
    B.valid(sk.priority)&&"先制 "+sk.priority].filter(Boolean).join(" · ");
  let cells="";
  for(let i=0;i<n;i++)cells+=`<i class="${known&&i<Math.round(sk.pp*n/sk.max_pp)?"on":"spent"}"></i>`;
  const badge=sk.source==="candidate"||sk.source==="unverified"?'<em class="ambiguity">待核</em>':
    sk.source==="matched"?'<i class="marker" title="经图鉴匹配"></i>':"";
  return `<div class="skill ${sk.pp===0?"zero":""}" title="${esc(title)}">
    <span class="order ${sk.slot===5?"fifth":""}">${sk.slot===5?"Ⅴ":"0"+sk.slot}</span>
    <div class="sname"><span>${esc(sk.name||"未读取")}</span>${badge}</div>
    <div class="blocks ${n>10?"many":""}">${cells}</div>
    <span class="pp"><strong>${number(sk.pp)}</strong> / ${number(sk.max_pp)}</span>
    </div>`;
}
function render() {
  const last=journal.last||B.blank();
  $("turn").textContent=number(last.turn);
  $("home").innerHTML=renderUnit("me",last);
  $("away").innerHTML=renderUnit("enemy",last);
  $("values").innerHTML=["me","enemy"].map(k=>{
    const own=k==="me";
    const pet=last[k];
    return `<div class="${own?"mine":"theirs"}"><div class="stat-label"><i class="dot"></i><span>${own?"我方":"对方"}${pet.name?" · "+esc(pet.name.split("·").pop()):""}</span></div>
      <b>${B.valid(pet.pct)?pet.pct.toFixed(own?1:pet.digits??1)+'<small>%</small>':"—"}</b></div>`;
  }).join("");
  $("chart").innerHTML=renderGraph();
  $("skills").innerHTML=last.skills.map(skillItem).join("");
  const fast=last.skills.filter(s=>s.name&&s.pp>0&&s.priority>0&&!["candidate","unverified"].includes(s.source)).sort((a,b)=>b.priority-a.priority)[0];
  const zero=last.skills.filter(x=>x.pp===0);
  $("insight").innerHTML=last.status==="controlled"?'<span class="hot">受控 · 人工标记</span><span>核对可用动作</span>':
    zero.length?`<span class="hot">PP 已耗尽</span><b>${esc(zero.map(s=>s.name||"槽位 "+s.slot).join("、"))}</b>`:
    fast?`<span class="hot">${icon("bolt")}先制 +${fast.priority}</span><b>${esc(fast.name)}</b><span class="weak">图鉴值</span>`:
    `<span class="weak">${last.turn?"未发现有余量的已知先制技能":"等待读取技能栏"}</span>`;
  const est=enemyResult(last);
  $("compact-status").innerHTML=`<span>我方 ${number(last.me.hp)} / ${number(last.me.max)} · ${statusLabel(last)}</span><span>${est?"对方约 "+span(est.lo,est.hi):"对方上限未知"}</span>`;
  $("sidebar").querySelector(".float-header").innerHTML=`<h2>${icon("pulse")}巅峰看板</h2><span>${esc(noticeText)}</span>`;
  // Keep the opener editable even if many later frames arrived in this game.
  const recent=journal.readings.map((r,index)=>({r,index,first:journal.readings[index-1]?.turn!==r.turn}))
    .filter(({r,index,first})=>index>=journal.readings.length-100||first&&r.turn<=50&&info.odds?.ready).reverse();
  $("records").innerHTML=recent.length?recent.map(({r,index,first})=>{
    const mark=first&&r.turn<=50&&info.odds?.ready?(B.choiceRow(r)?r.choiceConfirmed?"已核":"推定":"首条"):"";
    const label=`校对第 ${r.turn} 回合${first?"首条":""}读数`;
    let events=r.events;
    if(events.length===1&&events[0].side==="neutral"){
      events=[{side:"me",text:r.me.name||"我方",value:number(r.me.hp)+" / "+number(r.me.max)},
        {side:"enemy",text:r.enemy.name||"对方",value:pct(r.enemy.pct,r.enemy.digits??1)}];
    }
    return `<div class="record"><span class="list-no">${r.turn}<small>${mark}</small></span><div class="record-main">${events.map(e=>`<div class="event ${e.side==="me"?"mine":e.side==="enemy"?"theirs":""}"><span>${esc(e.text)}</span><b>${esc(e.value)}</b></div>`).join("")}</div>
      <button class="quiet small" data-do="correct" data-index="${index}" title="${label}" aria-label="${label}">${icon("edit")}</button></div>`;
  }).join(""):'<p class="missing">识别到回合后，这里会显示体力、PP 和场上精灵的变化。</p>';
  updateOdds();buttons();
}
function syncFloat(){
  if(!floatWindow||floatWindow.closed)return;
  const dst=floatWindow.document.getElementById("mirror");
  if(dst){
    const pos=dst.querySelector("#records")?.scrollTop||0;
    const sourceSide=$("sidebar");
    const changes=sourceSide.innerHTML;
    if(floatCache!==changes){
      dst.innerHTML=changes;
      floatCache=changes;
      dst.querySelector("#records").scrollTop=pos;
    }
  }
}
async function showFloat(){
  if(floatWindow&&!floatWindow.closed){floatWindow.focus();return;}
  try{
    if(window.documentPictureInPicture?.requestWindow)
      floatWindow=await window.documentPictureInPicture.requestWindow({width:365,height:755});
    else floatWindow=window.open("","_blank","popup,width=370,height=765");
    if(!floatWindow)throw Error();
    const d=floatWindow.document;
    d.documentElement.lang="zh-CN";d.title="巅峰看板 · 侧栏";
    // The picture-in-picture document has a different base URL and may not
    // resolve relative links. Reuse the already loaded local stylesheet.
    const style=d.createElement("style");
    style.textContent=Array.from(document.styleSheets).flatMap(sheet=>{
      try {return Array.from(sheet.cssRules||[],rule=>rule.cssText);}
      catch(_){return [];}
    }).join("\n");
    d.head.appendChild(style);
    floatCache="";
    d.body.className="float-mode";
    d.body.innerHTML='<aside class="side panel" id="mirror"></aside>';
    d.body.addEventListener("click",e=>{
      const btn=e.target.closest("[data-do]");
      if(!btn)return;
      if(btn.dataset.do==="correct"){
        floatWindow.close();window.focus();correct(btn);
      } else if(btn.dataset.do==="export")exportFile();
      else if(btn.dataset.do==="retryOdds")updateOdds(true);
    });
    floatWindow.addEventListener("pagehide",()=>{floatWindow=null;},{once:true});
    syncFloat();
    if(!window.documentPictureInPicture)toast("已打开独立窗口。此浏览器不支持自动置顶。");
  }catch(_){toast("浏览器未能打开浮窗，请允许弹窗或尝试桌面版 Chrome。");}
}

function frameInfo(obj) {
  return obj.observed===obj.total?"已读取 "+obj.observed+" 项":"读到 "+obj.observed+" / "+obj.total+" 项";
}
function commit(s,pics,replace=false) {
  const wasStable=journal.last?.choiceStable;
  const result=journal.store(s,pics,replace);
  if(result==="restart") {
    waitingForRead=true;drawOdds();
    frozen=isMoving();buttons();
    status("回合倒退，请核对读数或点「新一局」","warn");return false;
  }
  if(result==="invalid"){status("缺少有效回合","warn");return false;}
  const held=waitingForRead;
  waitingForRead=false;
  if(result==="added"||result==="same"&&wasStable!==journal.last?.choiceStable)render();
  else if(held)drawOdds();
  return true;
}
function paint(){
  cancelAnimationFrame(paintToken);
  if(!source||frozen||dialog.open||document.hidden)return;
  if(source===video&&video.readyState<2)return;
  R.drawFrame(source,rect,frame);
  if(isSampling())paintToken=requestAnimationFrame(paint);
}
function nextScan(delay=360) {
  clearTimeout(loopTimer);
  if(!isSampling()||frozen||!source||!info.engine||dialog.open)return;
  loopTimer=setTimeout(()=>scan(false),delay);
}
function invalidate(){
  session++;stable.reset();clearTimeout(loopTimer);cancelAnimationFrame(paintToken);
}
async function scan(single=true) {
  if(!source||demo||dialog.open||(!single&&frozen))return;
  if(!info.engine){status(info.error||"未连接本机 OCR，请手动校对","warn");return;}
  if(busy){if(single)waiting=true;return;}
  if(source===video&&(source.readyState<2||source.seeking)) {nextScan();return;}
  const token=session,started=performance.now();
  const slow=setTimeout(()=>{if(session===token)status("本机 OCR 正在启动，请稍候","busy");},3200);
  const moving=!single&&isSampling();
  busy=true;buttons();
  if(!journal.last||single)status("正在识别画面","busy",cropMode);
  try{
    if(single&&frozen)mainScreen.getContext("2d").drawImage(frame,0,0);
    else R.drawFrame(source,rect,mainScreen);
    if(!moving)frame.getContext("2d").drawImage(mainScreen,0,0);
    const captureAt=new Date().toISOString(),mediaAt=video.currentTime;
    const tile=R.pack(mainScreen);
    const blob=await new Promise(done=>tile.toBlob(done,"image/png"));
    if(!blob||token!==session)return;
    const abort=new AbortController();
    const limit=setTimeout(()=>abort.abort(),67000);
    let res;
    try {
      res=await fetch("/api/read",{method:"POST",headers:{"X-Hud-Key":info.key,"Content-Type":"image/png"},body:blob,
        signal:abort.signal});
    }finally{clearTimeout(limit);}
    const state=await res.json();
    if(token!==session||dialog.open)return;
    if(!res.ok){
      if(res.status===429){status("识别器繁忙，稍后重试","warn");return;}
      throw Error(state.error||"识别失败");
    }
    state.source=mode;state.at=captureAt;
    if(templates.length) state.status_hint=R.matchStatus(R.statusStrip(mainScreen),templates);
    if(mode==="video")state.media_time=Math.round(mediaAt*1000)/1000;
    // The first turn after scrubbing may already be resolving a move.
    if(mode==="video"&&seekTurn!==null&&state.turn){
      if(!seekTurn)seekTurn=state.turn;
      if(seekTurn===state.turn)state.choiceConfirmed=false;
      else seekTurn=null;
    }
    if((!state.usable||state.turn!==journal.last?.turn)&&!waitingForRead){
      waitingForRead=true;drawOdds();
    }
    stable.observe(state);
    latest=state;
    if(!state.usable) {
      stable.reset();
      if(moving&&cropMode!=="手动框选"){
        const found=R.guess(source);
        if(found)rect=found;
      }
      status(journal.last?"当前画面未读全，保留上次记录":"未读到完整回合，请校准区域或手动校对","warn");
      return;
    }
    if(moving&&!stable.accept(state)){
      status("正在核对连续画面","busy","上一读数保持不变");return;
    }
    state.choiceStable=moving;
    if(!commit(state,R.portraits(mainScreen)))return;
    if(journal.last?.locked)status("本回合已手动校对","ok","下回合自动更新");
    else status(frameInfo(state),"ok",cropMode+" · "+state.ms+" ms");
  }catch(err){
    if(token!==session)return;
    if(isMoving())frozen=true;
    waitingForRead=true;drawOdds();
    status(["TimeoutError","AbortError"].includes(err.name)?"本机 OCR 超时，请重试":err instanceof TypeError?"连接已中断，请重新启动本机看板":err.message,"warn");
  }finally{
    clearTimeout(slow);busy=false;buttons();
    if(waiting) { waiting=false;scan(!isSampling()||frozen); }
    else nextScan(Math.max(180,850-(performance.now()-started)));
  }
}
function release(){
  invalidate();waiting=false;
  if(stream){for(const track of stream.getTracks())track.stop();stream=null;}
  video.pause();video.srcObject=null;
  if(activeURL){URL.revokeObjectURL(activeURL);activeURL=null;}
  video.removeAttribute("src");video.load();
  source=null;frozen=false;
}
function stop(){
  if(!isMoving())return;
  mode="stopped";release();buttons();
  status("已停止，保留最后一次记录","","可导出本局");
}
function clearGame(){
  waitingForRead=false;seekTurn=null;
  journal.clear();latest=null;stable.clear();odds.clear();
}
function setSource(obj,type,append=false){
  if(!append)clearGame();
  else waitingForRead=true;
  latest=null;source=obj;mode=type;frozen=false;
  const auto=R.guess(obj);
  rect=auto||R.full();cropMode=auto?"自动定位":"整张画面";
  render();paint();
  if(isSampling())nextScan(20);else scan(true);
}
function changeSource(next,canAppend=false){
  openBox("切换画面",`<p>切换后将重新记录阵容、体力和胜平负走势。需要保留当前记录时，请先导出。</p>
    ${canAppend?'<p>若截图来自同一局，选择「加入本局」即可继续记录。</p>':""}
    <div class="dialog-actions"><button class="quiet left" data-do="export">先导出</button>
    <button data-do="close">取消</button><button id="replaceSource" class="${canAppend?"":"gold"}">切换并清局</button>
    ${canAppend?'<button class="gold" id="appendSource">加入本局</button>':""}</div>`);
  $("replaceSource").onclick=()=>{dialog.close();next(false);};
  if(canAppend)$("appendSource").onclick=()=>{dialog.close();next(true);};
}
async function share(confirmed=false) {
  if(!navigator.mediaDevices?.getDisplayMedia) {
    showHelp("当前浏览器不支持窗口共享。请用桌面浏览器打开本机地址，或导入截图。");return;
  }
  if(journal.last&&!confirmed)return changeSource(()=>share(true));
  let captured;
  try {
    captured=await navigator.mediaDevices.getDisplayMedia({video:{frameRate:{ideal:20,max:30}},audio:false,selfBrowserSurface:"exclude"});
    if(!captured.getVideoTracks().length)throw Error("no-video");
    release();stream=captured;mode="live";
    captured.getVideoTracks()[0].addEventListener("ended",()=>{if(stream===captured)stop();},{once:true});
    video.srcObject=stream;
    await video.play();
    if(stream!==captured)return;
    setSource(video,"live");
  }catch(err) {
    if(captured){
      captured.getTracks().forEach(t=>t.stop());
      if(stream===captured)stop();
    }
    if(err.name==="NotAllowedError"||err.name==="AbortError")toast("未开始共享。可再次选择游戏窗口，或检查浏览器的屏幕录制权限。");
    else toast("无法接入这个窗口，请换一个窗口或导入截图。");
  }
}
async function openFile(file,append) {
  if(!file||demo)return;
  const pic=file.type.startsWith("image/"),movie=file.type.startsWith("video/");
  if((!pic&&!movie)||/svg/i.test(file.type)){toast("请导入 PNG、JPG、WebP 截图或可播放的本地录屏。");return;}
  if(journal.last&&append===undefined)return changeSource(same=>openFile(file,same),pic&&mode==="image");
  const url=URL.createObjectURL(file);
  try {
    if(pic){
      const local=session;
      const image=new Image();image.src=url;await image.decode();
      if(session!==local){URL.revokeObjectURL(url);return;}
      if(image.naturalWidth<300||image.naturalHeight<150)throw Error();
      release();activeURL=url;setSource(image,"image",append);
      return;
    }
    release();activeURL=url;mode="video";
    const local=session;
    await new Promise((ok,bad)=>{
      video.onloadeddata=ok;video.onerror=bad;
      video.preload="auto";video.src=url;
    });
    if(session!==local||activeURL!==url)return;
    video.onloadeddata=null;video.onerror=null;
    setSource(video,"video");updateTime();
  } catch(_) {
    if(activeURL===url){release();mode="idle";buttons();}
    else URL.revokeObjectURL(url);
    toast("无法读取，请换一张清晰截图或浏览器支持的本地视频。");
  }
}
function stamp(n){
  if(!Number.isFinite(n))return "--:--";
  return String(Math.floor(n/60)).padStart(2,"0")+":"+String(Math.floor(n%60)).padStart(2,"0");
}
function updateTime(){
  $("time").textContent=stamp(video.currentTime);$("duration").textContent=stamp(video.duration);
  $("position").max=Number.isFinite(video.duration)?video.duration:1;
  $("position").value=video.currentTime;
  $("mediaTools").classList.toggle("stopped",video.paused);
  $("mediaTools").querySelector("button").innerHTML=icon(video.paused?"play":"pause");
}
$("position").addEventListener("input",e=>{
  if(mode!=="video")return;
  seekTurn=0;waitingForRead=true;drawOdds();
  invalidate();frozen=false;video.currentTime=Number(e.target.value);updateTime();
});
video.addEventListener("timeupdate",()=>{if(mode==="video")updateTime();});
video.addEventListener("seeked",()=>{if(mode==="video"&&source){paint();scan(video.paused);}});
video.addEventListener("play",()=>{if(mode==="video"&&source){frozen=false;updateTime();paint();nextScan(60);buttons();}});
video.addEventListener("pause",()=>{if(mode==="video"&&source){invalidate();updateTime();paint();buttons();if(!frozen&&!dialog.open)scan(true);}});
video.addEventListener("resize",()=>{
  if(source!==video||!video.videoWidth||!video.videoHeight||frozen||dialog.open)return;
  if(cropMode!=="手动框选")rect=R.guess(video)||R.full();
  paint();
});
function pause(){
  if(!isMoving())return;
  invalidate();frozen=!frozen;buttons();
  if(frozen){
    if(mode==="video")video.pause();
    status(mode==="live"?"已暂停识别，窗口仍在共享":"已暂停识别","busy");
  }else{
    paint();status("继续识别","busy");if(isSampling())nextScan(10);else scan(true);
  }
}
function exportFile(){
  if(!journal.last)return;
  const u=URL.createObjectURL(new Blob([journal.exportLines()],{type:"application/x-ndjson;charset=utf-8"}));
  const a=document.createElement("a");a.href=u;a.download=`${demo?"示例":"读屏"}-${new Date().toISOString().replace(/[:.]/g,"-")}.jsonl`;a.click();
  setTimeout(()=>URL.revokeObjectURL(u),2000);
}
function openBox(title,body,wide=false){
  if(dialog.open)dialog.close();
  if(mode==="video"&&!video.paused)video.pause();
  invalidate();manualAction=null;
  dialog.className=wide?"wide":"";
  $("popupBody").innerHTML=`<div class="row dialog-head"><h2>${esc(title)}</h2><button data-do="close" aria-label="关闭" class="quiet icon-only">${icon("close")}</button></div>${body}<div id="formError" class="dialog-error" role="alert"></div>`;
  dialog.showModal();
}
dialog.addEventListener("close",()=>{
  if(dialog.open)return;
  paint();
  if(!frozen&&isSampling())nextScan(120);
  const f=manualAction;manualAction=null;if(f)f();
});
function showHelp(msg=""){
  const launch=demo?`<h3>在这台 Mac 上接入实战</h3><p>打开项目目录，双击「战局看板.command」，或在终端运行以下命令。</p>
    <pre><code>cd "$HOME/seer-pvp-ai"
python3 -B liveboard/server.py</code></pre>`:"";
  openBox(demo?"从截图预览切换到实时看板":"使用看板",`
    ${msg?`<p class="top-note">${esc(msg)}</p>`:""}
    ${demo?"<p>这是附件的单帧分析。可以校对、推算体力、导出或打开侧栏。读屏需要本机识别服务。</p>":""}
    ${launch}
    <ol>
      <li>点击「选择窗口」，只共享游戏。也可粘贴或导入截图、录屏。</li>
      <li>如果画面包含黑边或直播侧栏，点击「校准区域」，框住游戏本体，从上方名字到下方技能栏。</li>
      <li>对战时打开「悬浮窗」。浏览器支持画中画时会置顶，否则使用独立小窗口。</li>
      <li>「校对」可修正 OCR 和标注本回合状态。已确认受控或免控时，可点选对应图标供当前页面参考。「推算体力」需要实际净扣血及前后读数。</li>
      <li>胜平负只参考选招前的双方名称和血条。连续画面用本回合最早的稳定读数及可见技能栏判断时点，可能有误。截图需点回合记录旁的笔，核对首条并确认时点。请勿以结算画面补填。</li>
      <li>断线表示缺少有效读数。更正首条后从该回合重算。估计仅供模拟参考，离线校准不代表实战准确率。</li>
      <li>同一局连续导入截图时请选「加入本局」。换局点「新一局」。关闭页面后清空记录，可提前导出本地 JSONL。</li>
    </ol><p class="note">实时模式需要连续两次读取一致才更新。技能右侧小点表示经过图鉴匹配。体力走势只展示已观察到的场上精灵，换宠或跳过回合时断线。先制为图鉴基础值。</p>
    <div class="dialog-actions">${!demo&&journal.last?'<button class="left quiet" data-do="reset">新一局</button>':""}<button data-do="close" class="gold">知道了</button></div>`);
}
function showRaw(){
  const s=latest||journal.last;if(!s)return;
  const table=[["回合",s.raw.turn,s.turn],["我方",s.me.raw_name,s.me.name],["我方体力",s.raw.health,s.me.max?number(s.me.hp)+"/"+s.me.max:"—"],
    ["对方",s.enemy.raw_name,s.enemy.name],["对方体力",s.raw.percent,pct(s.enemy.pct,s.enemy.digits??1)],
    ...s.skills.map(a=>["技能 "+a.slot,[a.raw_name,a.raw_pp].filter(Boolean).join(" "),[a.name,a.max_pp?number(a.pp)+"/"+a.max_pp:null].filter(Boolean).join(" ")])];
  openBox("最近一次识别",`<p class="note">第二列来自游戏画面。第三列经过名称匹配和数值校验，未包含你的手动修改。</p>
    <table><thead><tr><th>位置</th><th>OCR 原文</th><th>解析结果</th></tr></thead><tbody>${table.map(a=>"<tr>"+a.map(x=>"<td>"+esc(x||"—")+"</td>").join("")+"</tr>").join("")}</tbody></table>
    <div class="dialog-actions"><button data-do="close">关闭</button><button class="gold" data-do="correct">校对读数</button></div>`);
}
function petInfo(btn){
  const {side,name}=btn.dataset;
  const pet=journal.roster(side).find(x=>x.pet.name===name)?.pet;
  const rows=journal.rounds.filter(r=>B.samePet(r[side],pet)).reverse();
  const records=rows.map(r=>`<tr><td>${r.turn}</td><td>${pct(r[side].pct,r[side].digits??1)}</td><td>${side==="me"?number(r.me.hp)+" / "+number(r.me.max):enemyResult(r)?span(enemyResult(r).lo,enemyResult(r).hi)+"（估）":"—"}</td></tr>`).join("");
  openBox(name,`<p class="note">只列出每回合最后一个已记录画面。</p><table><thead><tr><th>回合</th><th>体力占比</th><th>体力</th></tr></thead><tbody>${records}</tbody></table><div class="dialog-actions"><button data-do="close">返回</button></div>`);
}

const field=(id,label,value,extra="")=>`<label>${label}<input id="${id}" value="${esc(value??'')}" ${extra} autocomplete="off"></label>`;
const digits=v=>(v.split(".")[1]||"").length;
function numField(id,max,allowEmpty=true,decimals=false){
  const v=$(id).value.trim();
  if(!v&&allowEmpty)return null;
  if(!v||!(decimals?/^\d{1,3}(?:\.\d{1,2})?$/:/^\d{1,5}$/).test(v)||Number(v)>max){
    $(id).focus();
    throw Error(decimals?"百分比范围为 0 到 100，最多两位小数。":"请检查数字范围，最多为 "+max+"。");
  }
  return Number(v);
}
function correct(btn){
  const current=journal.last;
  const index=Number(btn?.dataset?.index),historical=Number.isInteger(index);
  // During the two-frame check, a correction for the new turn must not
  // overwrite the last accepted observation of the preceding one.
  const useNew=!historical&&latest&&(!current||waitingForRead&&latest.turn>current.turn);
  const original=historical?journal.readings[index]:useNew?latest:current||B.blank();
  if(!original)return;
  const s=B.copy(original),rowIndex=historical?index:journal.readings.length-Number(!!current&&!useNew);
  const first=journal.readings[rowIndex-1]?.turn!==s.turn;
  const num='inputmode="numeric" maxlength="5" placeholder="—"';
  const names='list="species" maxlength="30" placeholder="名称"';
  const opts=Object.entries(states).map(([key,label])=>`<option value="${key}" ${s.status===key?"selected":""}>${label}</option>`).join("");
  openBox(historical?`校对第 ${s.turn} 回合${first?"首条":""}读数`:"校对本回合",`<form id="correctForm">
    <div class="fieldrow">${field("turnEdit","回合",s.turn,num)}<label>我方状态 · 手动标注<select id="control">${opts}</select></label></div>
    <div class="status-icons" ${historical?"hidden":""}>
      <canvas id="statusCrop" width="328" height="60" title="点击确认过的状态图标中心" aria-label="我方状态图标"></canvas>
      <span id="badgeInfo">${statusLabel(s)}</span>
    </div>
    <div class="learn-area" id="badgeArea" hidden>
      <label class="check"><input type="checkbox" id="learnIcon">记住选中的图标，后续仅提示相似状态</label>
      <p class="note">请点击上方对应的图标中心。只在当前页面内保留。</p>
    </div>
    <button class="quiet small" id="clearBadges" type="button" ${!historical&&templates.length?"":"hidden"}>清空图标模板（${templates.length}）</button>
    <div class="fieldrow">${field("myName","我方精灵",s.me.name,names)}${field("theirName","对方精灵",s.enemy.name,names)}</div>
    ${["me","enemy"].filter(side=>s[side].name&&!["ocr","manual"].includes(s[side].source)).map(side=>
      `<label class="check"><input type="checkbox" id="confirm-${side}">已核对${side==="me"?"我方":"对方"}名称「${esc(s[side].name)}」</label>`).join("")}
    <div class="fieldrow trio">${field("hpNow","剩余体力",s.me.hp,num)}${field("hpMax","体力上限",s.me.max,num)}${field("pctEdit","对方体力 %",B.valid(s.enemy.pct)?s.enemy.pct.toFixed(s.enemy.digits??1):"",'inputmode="decimal" maxlength="6" placeholder="—"')}</div>
    ${!demo&&info.odds?.ready?(first&&!s.choiceConflict?
      `<label class="check"><input type="checkbox" id="choiceConfirmed" ${B.choiceRow(s)?"checked":""}>确认此条为选招前的读数，用于胜平负估计</label>
      <p class="note">双方名称和血条须完整。已出招、结算或时点不明时请取消勾选。</p>`:
      `<p class="note">${first?"同回合早期画面不一致，暂停估计。":"胜平负仅使用本回合首条读数。此条仅校对记录。"}</p>`):""}
    <h3>技能栏</h3>
    <div class="skill-inputs note"><span></span><span>技能名称</span><span>剩余 PP</span><span>上限</span></div>
    ${s.skills.map((v,i)=>`<div class="skill-inputs"><span class="order ${v.slot===5?"fifth":""}">${v.slot===5?"Ⅴ":"0"+v.slot}</span>
      <input id="move${i}" maxlength="22" aria-label="技能${v.slot}名称" value="${esc(v.name)}" placeholder="未读取">
      <input id="pp${i}" aria-label="技能${v.slot}剩余 PP" value="${esc(v.pp)}" ${num}>
      <input id="cap${i}" aria-label="技能${v.slot}上限" value="${esc(v.max_pp)}" ${num}></div>`).join("")}
    <label class="check" ${historical&&original!==current?"hidden":""}><input type="checkbox" id="lockTurn" checked>保留本次校对，下一回合再自动更新</label>
    <div class="dialog-actions"><button type="button" data-do="close">取消</button><button type="submit" class="gold">保存读数</button></div>
    </form>`);
  const crop=$("statusCrop"), sc=crop.getContext("2d"),strip=historical?null:R.statusStrip(frame);
  if($("choiceConfirmed"))$("turnEdit").oninput=()=>{$("choiceConfirmed").checked=false;};
  let centre=null;
  function highlight(){
    if(!strip)return;
    sc.putImageData(strip,0,0);
    const can=!!source&&["controlled","immune"].includes($("control").value);
    $("badgeArea").hidden=!can;
    crop.classList.toggle("teaching",can);
    $("badgeInfo").textContent=can?(centre?"已选择图标":"可点选图标"):(s.status_hint?"匹配提示 · "+statusLabel(s):"不确定时保留待核");
    if(can&&centre){
      sc.strokeStyle="#ffcb43";sc.lineWidth=2;
      sc.strokeRect(centre.x-15,centre.y-15,30,30);
    }else $("learnIcon").checked=false;
  }
  $("clearBadges").onclick=()=>{
    templates.length=0;centre=null;$("clearBadges").hidden=true;$("learnIcon").checked=false;
    delete s.status_hint;highlight();
  };
  $("control").onchange=()=>{centre=null;highlight();};
  crop.onclick=e=>{
    if($("badgeArea").hidden)return;
    const d=crop.getBoundingClientRect();
    centre={x:Math.round((e.clientX-d.x)*strip.width/d.width),y:R.clamp(Math.round((e.clientY-d.y)*strip.height/d.height),19,33)};
    $("learnIcon").checked=true;highlight();
  };
  highlight();
  $("correctForm").onsubmit=e=>{
    e.preventDefault();
    try{
      const data=B.copy(s);
      const n=numField("turnEdit",999,false);
      if(!n)throw Error("回合从 1 开始。");
      const name=$("myName").value.trim(),other=$("theirName").value.trim();
      if(!name||!other)throw Error("请核对双方精灵名称。");
      const hp=numField("hpNow",99999),max=numField("hpMax",99999);
      if((hp===null)!==(max===null)||hp>max||max===0)throw Error("请同时填好剩余体力和上限，或者将两项都留空。");
      const p=numField("pctEdit",100,true,true);
      if(name!==s.me.name||$("confirm-me")?.checked)data.me=B.confirmName(data.me,name);
      if(other!==s.enemy.name||$("confirm-enemy")?.checked)data.enemy=B.confirmName(data.enemy,other);
      Object.assign(data.me,{name,hp,max,pct:max?+(hp*100/max).toFixed(3):null});
      Object.assign(data.enemy,{name:other,pct:p,digits:p===null?null:digits($("pctEdit").value.trim())});
      data.skills=s.skills.map((a,i)=>{
        const title=$("move"+i).value.trim()||null;
        const pp=numField("pp"+i,99),limit=numField("cap"+i,99);
        if((pp===null)!==(limit===null)||pp>limit||limit===0)throw Error("请核对技能 "+a.slot+" 的 PP 与上限。");
        const base=(title===a.name&&name===s.me.name)?a:{slot:a.slot,source:"manual",raw_name:a.raw_name,raw_pp:a.raw_pp};
        return {...base,name:title,pp,max_pp:limit};
      });
      data.turn=n;data.at=new Date().toISOString();data.status=$("control").value;
      data.locked=historical&&original!==current?s.locked:$("lockTurn").checked;
      data.edited=true;data.source=data.source||"manual";
      data.choiceConfirmed=$("choiceConfirmed")?.checked===true;
      if(data.choiceConfirmed&&!B.choiceRow(data))throw Error("请先核对双方名称、非零体力和选招时点，或取消用于胜平负估计。");
      data.observed=[n,name,other,hp,p,...data.skills.flatMap(a=>[a.name,a.pp])].filter(x=>x!==null).length;
      const pending=templates.slice();
      if(!$("badgeArea").hidden&&$("learnIcon").checked) {
        if(!centre)throw Error("请点击上方的一个状态图标，或取消记住图标。");
        R.teach(pending,data.status,R.iconPatch(strip,centre.x,centre.y));
      }
      const result=historical?journal.correctAt(index,data):
        journal.store(data,source||mode==="stopped"?R.portraits(frame):[],!!current&&!useNew);
      if(result==="restart")throw Error("回合号须保持先后顺序。新对局请先清空。");
      if(result!=="added")throw Error("请核对需要更正的记录。");
      templates.splice(0,templates.length,...pending);
      if(!historical||original===current)waitingForRead=false;
      dialog.close();render();status("已手动校对","ok",data.locked&&(!historical||original===current)?"下回合自动更新":"");
    }catch(err){$("formError").textContent=err.message;}
  };
}
function estimation(){
  const row=journal.last,e=row?.enemy;
  if(!B.identified(e))return;
  const constraints=journal.constraints.get(e.name);
  let rows=B.copy(constraints?.rows||[]);
  const prev=journal.recentHigher();
  const asText=v=>B.valid(v?.pct)?v.pct.toFixed(v.digits??1):"";
  openBox("推算对方体力",`<p>${esc(e.name)} · 画面读数 ${pct(e.pct,e.digits??1)}</p>
    <div class="estimate" id="range"></div>
    <p class="note">只使用同一只精灵实际扣除的净体力。换宠、护盾、回血、额外扣血或过量伤害会影响推算。可添加多组独立读数取交集。</p>
    <form id="estimateForm">
      <div class="fieldrow trio">${field("before","伤前 %",asText(prev),'placeholder="80.0" inputmode="decimal" maxlength="6"')}
        ${field("after","伤后 %",asText(e),'placeholder="60.0" inputmode="decimal" maxlength="6"')}
        ${field("netLoss","实际净扣血",null,'placeholder="240" inputmode="numeric" maxlength="5"')}</div>
      <div class="row" style="margin-top:10px"><span class="note">请按画面保留小数位。</span><button type="button" id="addSample">加入样本</button></div>
      <div id="pairs"></div>
      <div class="fieldrow"><label>百分比显示方式<select id="rounding"><option value="round">四舍五入</option><option value="floor">向下截断</option></select></label>
      ${field("knownHP","已知体力上限（选填）",constraints?.known,'inputmode="numeric" maxlength="5" placeholder="手动确认值"')}</div>
      <p class="note" style="margin-top:9px">计算范围为 1 至 99,999 体力。范围内可能有不满足条件的整数。</p>
      <div class="dialog-actions"><button type="button" class="left quiet" id="clearSamples">清空样本</button><button type="button" data-do="close">取消</button><button type="submit" class="gold">应用</button></div>
    </form>`);
  $("rounding").value=constraints?.mode||"round";
  function calculate(){
    const mode=$("rounding").value,known=numField("knownHP",99999);
    const candidates=B.possible(rows,mode,known);
    const hint=B.estimate({candidates,mode},e);
    const text=candidates.length?`上限 <b>${span(candidates[0],candidates.at(-1))}</b> · 共 ${candidates.length} 个候选<br>${hint?"按当前读数，剩余约 <b>"+span(hint.lo,hint.hi)+"</b>":"当前读数与样本不兼容或缺失"}`:
        rows.length?"样本互相矛盾，请删除不可靠的记录。":"还没有净扣血样本，无法仅凭当前百分比推算上限。";
    $("range").innerHTML=text;
    return {mode,known,candidates,hint};
  }
  const guard=f=>{try{$("formError").textContent="";return f();}catch(ex){$("formError").textContent=ex.message;}};
  function table(){
    $("pairs").innerHTML=rows.length?`<table>${rows.map((r,i)=>`<tr><td>${r.before.toFixed(r.fromDigits)}% → ${r.after.toFixed(r.toDigits)}%</td><td>−${r.loss}</td><td><button type="button" class="small quiet" data-remove="${i}">移除</button></td></tr>`).join("")}</table>`:"";
    guard(calculate);
  }
  function add(){
    const sample={before:numField("before",100,false,true),after:numField("after",100,false,true),
      fromDigits:digits($("before").value.trim()),toDigits:digits($("after").value.trim()),loss:numField("netLoss",99999,false)};
    if(!B.possible([sample],$("rounding").value).length)throw Error("单组数据没有可行解，请核对净扣血。");
    if(!rows.some(x=>JSON.stringify(x)===JSON.stringify(sample)))rows.push(sample);
    $("netLoss").value="";$("before").value="";table();
  }
  $("addSample").onclick=()=>guard(add);
  $("pairs").onclick=evt=>{const b=evt.target.closest("[data-remove]");if(b){rows.splice(Number(b.dataset.remove),1);table();}};
  $("clearSamples").onclick=()=>{rows=[];$("knownHP").value="";$("netLoss").value="";table();};
  $("rounding").onchange=()=>guard(calculate);$("knownHP").oninput=()=>guard(calculate);
  $("estimateForm").onsubmit=evt=>{evt.preventDefault();guard(()=>{
    if($("netLoss").value.trim())add();
    const {mode,known,candidates,hint}=calculate();
    if(candidates.length&&!hint&&B.valid(e.pct))throw Error("当前百分比与推算上限不符，请核对小数位或取整方式。");
    journal.saveEstimate(e.name,rows,mode,known);
    dialog.close();render();
  });};
  table();
}
function calibrate(){
  if(!source||demo)return;
  const [w,h]=R.dimensions(source);
  const f=Math.min(1,2000/w,1400/h);
  const original=R.canvas(Math.round(w*f),Math.round(h*f));
  original.getContext("2d").drawImage(source,0,0,original.width,original.height);
  let selection={...rect},start=null;
  openBox("校准游戏区域",`<p>从左上角拖到右下角，框住整个游戏。去掉窗口标题、直播侧栏和黑边，保留双方名称及完整技能栏。</p>
    <div class="crop-box"><canvas class="crop-area" id="selector" aria-label="拖动选择游戏范围"></canvas></div>
    <div class="row"><div class="crop-buttons"><button id="guess">自动定位</button><button id="all">整张画面</button><button id="restore">还原</button></div><span class="note" id="area"></span></div>
    <div class="dialog-actions"><button data-do="close">取消</button><button class="gold" id="applyRect">应用并识别</button></div>`,true);
  const c=$("selector"),ctx=c.getContext("2d");
  c.width=original.width;c.height=original.height;
  function draw(){
    const a=selection.x*c.width,b=selection.y*c.height,ww=selection.w*c.width,hh=selection.h*c.height;
    ctx.drawImage(original,0,0);
    ctx.fillStyle="#000a";ctx.fillRect(0,0,c.width,c.height);
    if(ww>0&&hh>0)ctx.drawImage(original,a,b,ww,hh,a,b,ww,hh);
    ctx.lineWidth=Math.max(2,c.width/490);ctx.strokeStyle="#ffcc41";ctx.strokeRect(a,b,ww,hh);
    ctx.setLineDash([7,6]);ctx.lineWidth=Math.max(1,c.width/975);ctx.strokeStyle="#ffef9e";
    for(const [x,y,dx,dy] of [[.115,.002,.27,.07],[.60,.002,.30,.07],[.465,.081,.07,.045],[.02,.75,.78,.16]])
      ctx.strokeRect(a+x*ww,b+y*hh,dx*ww,dy*hh);
    ctx.setLineDash([]);
    $("area").textContent=Math.round(selection.w*w)+" × "+Math.round(selection.h*h);
    $("applyRect").disabled=selection.w*w<280||selection.h*h<150;
  }
  const point=e=>{const d=c.getBoundingClientRect();return [R.clamp((e.clientX-d.x)/d.width,0,1),R.clamp((e.clientY-d.y)/d.height,0,1)];};
  c.onpointerdown=e=>{c.setPointerCapture(e.pointerId);start=point(e);};
  c.onpointermove=e=>{
    if(!start)return;
    const [x,y]=point(e);
    selection={x:Math.min(x,start[0]),y:Math.min(y,start[1]),w:Math.abs(x-start[0]),h:Math.abs(y-start[1])};draw();
  };
  c.onpointerup=c.onpointercancel=()=>{start=null;};
  $("all").onclick=()=>{selection=R.full();draw();};
  $("restore").onclick=()=>{selection={...rect};draw();};
  $("guess").onclick=()=>{const guess=R.guess(original);if(guess){selection=guess;$("formError").textContent="";draw();}else $("formError").textContent="没有定位到两侧体力条，请手动框选。";};
  $("applyRect").onclick=()=>{
    rect=selection;cropMode="手动框选";latest=null;
    if(frozen)R.drawFrame(original,rect,frame);
    manualAction=()=>scan(!isSampling()||frozen);
    dialog.close();buttons();
  };
  draw();
}
function reset(){
  openBox("开始新一局",`<p>清空当前页面的对战记录、已见阵容和体力推算样本。导出的文件不受影响。</p>
    <div class="dialog-actions"><button class="left quiet" data-do="export" ${!journal.last?"disabled":""}>先导出</button>
    <button data-do="close">取消</button><button class="gold" id="confirmReset">开始新一局</button></div>`);
  $("confirmReset").onclick=()=>{
    invalidate();clearGame();frozen=false;
    if(!isMoving()){
      mode="idle";release();frame.getContext("2d").clearRect(0,0,frame.width,frame.height);
    }
    dialog.close();render();status(isMoving()?"已开始新一局":"等待接入");
    if(mode==="video"&&video.paused)manualAction=()=>scan(true);
  };
}
const actions={help:()=>showHelp(),file:()=>$("file").click(),share:()=>share(),stop,pause,reset,
  play:()=>video.paused?video.play():video.pause(),float:showFloat,
  correct,estimate:estimation,crop:calibrate,read:()=>scan(true),retryOdds:()=>updateOdds(true),
  close:()=>dialog.close(),export:exportFile,pet:petInfo,raw:showRaw};
document.addEventListener("click",e=>{
  const b=e.target.closest("button[data-do]");
  if(b&&!b.disabled)actions[b.dataset.do]?.(b);
});
$("file").addEventListener("change",e=>{const file=e.target.files[0];e.target.value="";openFile(file);});
document.addEventListener("paste",e=>{
  if(demo||dialog.open)return;
  const f=[...(e.clipboardData?.files||[])].find(f=>f.type.startsWith("image/"));
  if(f){e.preventDefault();openFile(f);}
});
document.addEventListener("dragover",e=>{e.preventDefault();if(!demo&&!dialog.open)$("drop").hidden=false;});
document.addEventListener("dragleave",e=>{if(!e.relatedTarget)$("drop").hidden=true;});
document.addEventListener("drop",e=>{e.preventDefault();$("drop").hidden=true;if(!demo&&!dialog.open)openFile(e.dataTransfer.files[0]);});
document.addEventListener("visibilitychange",()=>{if(!document.hidden)paint();});
window.addEventListener("pagehide",()=>{release();if(floatWindow&&!floatWindow.closed)floatWindow.close();});
async function init(){
  render();
  if(demo){
    document.body.classList.add("demo");
    const image=new Image();image.src=demo.frame;await image.decode();
    source=image;mode="demo";rect=R.full();paint();
    latest=B.copy(demo.data);latest.source="demo";
    commit(B.copy(latest),R.portraits(frame));render();
    status(frameInfo(latest),"ok","单帧 · 已排除直播侧栏");
    $("engine").textContent="Apple Vision · 附件预览";
    return;
  }
  try{
    const response=await fetch("/api/info");
    if(!response.ok)throw Error();
    info=await response.json();
    watchGameWindow(info.gameWindow);
    $("species").innerHTML=info.roster.map(n=>`<option value="${esc(n)}"></option>`).join("");
    $("engine").textContent=info.engine?info.engine+" · 本机处理":"手动模式";
    status(info.engine?"本机识别已就绪":info.error,info.engine?"ok":"warn");
    render();
  }catch(_){status("请通过本机看板服务打开页面","warn");}
}
init().catch(()=>status("页面载入失败，请重新打开","warn"));
})();
