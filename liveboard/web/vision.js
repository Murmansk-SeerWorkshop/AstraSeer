/* Fixed 16:9 battle layout. The OCR montage deliberately excludes the streamer's
   side panel, bottom roster, chat and the animated middle of the screen. */
(function (root) {
  "use strict";
  const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
  const full = () => ({x:0, y:0, w:1, h:1});
  function canvas(w,h) {
    const c=document.createElement("canvas"); c.width=w; c.height=h; return c;
  }
  function dimensions(source) {
    return [source.videoWidth||source.naturalWidth||source.width, source.videoHeight||source.naturalHeight||source.height];
  }
  function drawFrame(source, rect, dest) {
    const [w,h]=dimensions(source);
    const ctx=dest.getContext("2d",{willReadFrequently:true});
    ctx.drawImage(source,rect.x*w,rect.y*h,rect.w*w,rect.h*h,0,0,dest.width,dest.height);
    return dest;
  }
  function guess(source) {
    const [w,h]=dimensions(source);
    const scale = Math.min(1,1440/w,1150/h);
    const thumb=canvas(Math.round(w*scale),Math.round(h*scale));
    const ctx=thumb.getContext("2d",{willReadFrequently:true});
    ctx.drawImage(source,0,0,thumb.width,thumb.height);
    return findBars(ctx.getImageData(0,0,thumb.width,thumb.height));
  }
  function findBars({width:w,height:h,data:px}) {
    // Both health bars grow towards the centre. Match their fixed outer ends
    // on several scanlines, not the changing positions of the two health values.
    const stripes=[];
    const minRun=Math.max(8,Math.round(w*.012));
    for(let y=0; y<h*.74; y++) {
      const spans=[]; let st=-1;
      for(let x=0;x<=w;x++){
        const i=4*(y*w+x),r=px[i],g=px[i+1],b=px[i+2];
        const ok=x<w && r>157 && g>26 && g<184 && b<124 && r>g+47 && g>b+9;
        if(ok && st<0) st=x;
        if(!ok && st>=0) { if(x-st>=minRun) spans.push([st,x]); st=-1; }
      }
      if(spans.length>45) continue;
      for(let l=0;l<spans.length-1;l++) for(let r=l+1;r<spans.length;r++) {
        const left=spans[l][0], right=spans[r][1];
        const wide=(right-left)/.81, z=wide*9/16, a=left-wide*.0958;
        if(wide<Math.max(170,w*.27) || wide>w*1.018 || a<-.012*w || a+wide>w*1.012 ||
           y-wide*.029<-.022*h || y-wide*.029+z>h*1.025) continue;
        if(spans[l][1]>a+wide*.411 || spans[r][0]<a+wide*.589) continue;
        const available=spans.slice(l,r+1);
        let L=0,R=0,mid=0;
        for(const [x1,x2] of available) {
          if(x2<a+.413*wide)L+=x2-x1;
          else if(x1>a+.587*wide)R+=x2-x1;
          else mid+=x2-x1;
        }
        if(mid>.01*wide || Math.min(L,R)<wide*.017)continue;
        stripes.push({left,right,wide,y,score:(Math.sqrt(L*R) + (L+R)*.28)*(wide/w)});
      }
    }
    const best=stripes.sort((a,b)=>b.score-a.score)[0];
    if(!best) return null;
    const matches=stripes.filter(s=>Math.abs(s.left-best.left)<best.wide*.009 &&
                  Math.abs(s.right-best.right)<best.wide*.009 && Math.abs(s.y-best.y)<best.wide*.017);
    const ys=[...new Set(matches.map(s=>s.y))].sort((a,b)=>a-b);
    if(ys.length<Math.max(3,best.wide*.0032)) return null;
    const median=arr=>arr.sort((a,b)=>a-b)[Math.floor(arr.length/2)];
    const left=median(matches.map(s=>s.left)),right=median(matches.map(s=>s.right));
    const cw=(right-left)/.81, ch=cw*9/16;
    const cx=(left+right)/2, cy=(ys[0]+ys[ys.length-1]+1)/2;
    let bw=Math.min(w,cw),bh=Math.min(h,ch),bx=clamp(cx-bw/2,0,w-bw),by=clamp(cy-cw*.0291,0,h-bh);
    if(w-bw<.012*w){bx=0;bw=w;}
    if(h-bh<.012*h){by=0;bh=h;}
    if(bx<3)bx=0;
    if(by<3)by=0;
    return {x:bx/w,y:by/h,w:bw/w,h:bh/h};
  }

  function levelAt(counts,rank) {
    let total=0;
    for(let v=0;v<256;v++) {
      total+=counts[v];
      if(total>=rank)return v;
    }
  }

  function nameContrast({width:w,height:h,data}) {
    // The weakest channel suppresses saturated decorations. Estimate the
    // background per row so a horizontal highlight does not join the glyphs.
    const mono=new Uint8Array(w*h),counts=new Uint32Array(256),rows=new Float64Array(h);
    for(let i=0;i<mono.length;i++){
      const j=4*i;
      mono[i]=Math.min(data[j],data[j+1],data[j+2]);
      counts[mono[i]]++;
    }
    const white=Math.max(75,levelAt(counts,mono.length*.98));
    let bright=false;
    for(let y=0;y<h;y++){
      counts.fill(0);
      for(let i=y*w;i<(y+1)*w;i++)counts[mono[i]]++;
      rows[y]=levelAt(counts,Math.floor(w*.30)+1);
      if(rows[y]>=white*.35)bright=true;
    }
    const dim=white>75 && white<150;
    if(!bright && !dim)return false;
    for(let y=0;y<h;y++){
      const floor=Math.max(white*.45,rows[y]),gain=220/Math.max(white-floor,white*.33);
      for(let i=y*w;i<(y+1)*w;i++){
        const j=4*i;
        data[j]=data[j+1]=data[j+2]=Math.floor(clamp(33+(mono[i]-floor)*gain,33,255));
      }
    }
    return true;
  }

  function pack(frame) {
    const box=canvas(1120,760),p=box.getContext('2d');
    p.fillStyle='#14233b';p.fillRect(0,0,1120,760);
    function tile(x,y,w,h,X,Y,W,H) { p.drawImage(frame,x,y,w,h,X,Y,W,H); }
    function nameTile(x,y,w,h,X,Y,W,H) {
      const crop=frame.getContext("2d",{willReadFrequently:true}).getImageData(x,y,w,h);
      if(!nameContrast(crop))return tile(x,y,w,h,X,Y,W,H);
      const strip=canvas(w,h);
      strip.getContext("2d").putImageData(crop,0,0);
      p.drawImage(strip,X,Y,W,H);
    }
    // Pet names, my HP fraction, opposing %, central round counter.
    nameTile(197,0,417,36,10,10,615,53);
    tile(480,34,169,30,690,8,350,62);
    nameTile(1100,0,404,36,10,100,615,54);
    tile(1022,34,155,30,690,96,321,62);
    tile(780,72,120,50,10,185,225,94);
    // The round skill button precedes the four ordinary buttons.
    tile(59,715,162,84,20,295,245,127);
    tile(145,796,75,32,700,316,160,68);
    [405,674,944,1215].forEach((x,i)=>{
      tile(x-115,754,230,45,10,432+i*82,391,76);
      tile(x+3,803,115,36,680,427+i*82,230,72);
    });
    return box;
  }

  function portraits(frame) {
    return [0,1].map(i=>{
      const c=canvas(128,128);
      c.getContext("2d").drawImage(frame,i?1533:23,13,127,127,0,0,128,128);
      return c.toDataURL("image/jpeg",.90);
    });
  }

  // Status icons have counters along their lower edge. Compare the upper and
  // central patch only. A match is a hint, never an authoritative status.
  function iconPatch(strip,x,y) {
    if(x<13||x>=strip.width-13||y<13||y>=strip.height-10)return null;
    const a=strip.data,values=[];
    for(let j=-12;j<=9;j+=3)for(let i=-12;i<=12;i+=3){
      const pos=((y+j)*strip.width+x+i)*4;
      for(let z=0;z<3;z++){
        const k=pos+z;
        values.push((2*a[k]+a[k-4]+a[k+4]+a[k-4*strip.width]+a[k+4*strip.width])/6);
      }
    }
    return values;
  }
  function contrast(patch){
    let sum=0,sq=0;
    for(let i=0;i<patch.length;i+=3) {
      const l=.299*patch[i]+.587*patch[i+1]+.114*patch[i+2];
      sum+=l;sq+=l*l;
    }
    const n=patch.length/3;
    return Math.sqrt(Math.max(0,sq/n-(sum/n)**2));
  }
  function distance(a,b) {
    let sum=0;
    for(let i=0;i<a.length;i++)sum+=Math.abs(a[i]-b[i]);
    return sum/a.length;
  }
  function teach(templates,kind,patch){
    if(!["controlled","immune"].includes(kind))throw Error("请选择受控或免控。");
    if(!patch||contrast(patch)<23)throw Error("这里没有清晰的图标，请重新点击图标中央。");
    const prior=templates.find(t=>distance(t.patch,patch)<16);
    if(prior&&prior.kind!==kind)throw Error("此图标与之前的标记冲突，请先清空模板。");
    if(!prior)templates.push({kind,patch});
    if(templates.length>12)templates.shift();
  }
  function matchStatus(strip,templates) {
    if(!templates.length)return null;
    const matches=new Set();
    // Scan the same strip as the annotation UI. Rounded bounding boxes can
    // move a couple of pixels when the source window is resized.
    for(let y=19;y<=33;y+=2)for(let x=14;x<strip.width-13;x+=2) {
      const sample=iconPatch(strip,x,y);
      if(!sample||contrast(sample)<20)continue;
      for(const t of templates) {
        if(distance(t.patch,sample)<15)matches.add(t.kind);
      }
    }
    return matches.size===1?[...matches][0]:null;
  }
  function statusStrip(frame){
    return frame.getContext("2d",{willReadFrequently:true}).getImageData(16,141,328,60);
  }

  const api={iconPatch,teach,matchStatus,statusStrip,canvas,dimensions,drawFrame,full,guess,findBars,nameContrast,pack,portraits,clamp};
  if(typeof module!=="undefined")module.exports=api;
  else root.ScreenRegions=api;
})(globalThis);
