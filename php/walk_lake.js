"use strict";
const $ = id => document.getElementById(id);
const {runs,chunk,handoffListing} = JSON.parse($("records").textContent);
$("records").remove();
const direct=runs.find(r=>r.id==="pass");
for(const r of runs)if(r.burst||r.stress)r.chunks={...direct.chunks,...r.chunks};
const word = n => Number(n).toLocaleString("en-US");
const clamp = (x,a,b)=>Math.max(a,Math.min(b,x));
const mod=(a,n)=>((a%n)+n)%n, unique=a=>Array.from(new Set(a)).sort((x,y)=>x-y);
const option=(value,label)=>new Option(label,value);
const mslot=(id)=>R.life[id>>16].slot;
const decode=id=>[id>>16,(id>>15)&1,(id>>7)&255,id&127];
const sector=id=>id&32768?"X":"Z";
const describe=id=>mslot(id)+" "+sector(id)+" ("+decode(id).slice(2).join(",")+")";
const cache=new Map();
let R,t,pass,rows=new Map(),serial=0,active=-1,pin="",lab=false,fields=true;
let showFaults=true, physical=[], faultTicks=[];
let running=false,clock=0,fraction=0,drag=false,pos=[],landmarks=[],view={},nav;
const selected=k=>active<0||active===k;
const slots="FWDV";
const base=["#ffcf78","#83d7ff"], mint="#86f2d2", purple="#c6abff", rose="#ff99c2", fg="#f2f8ff";
const color=id=>base[(id>>15)&1];
const plane=k=>k===0?"Fine":k===R.timers.length?"Receiver":"L"+k;
const bits=(x,w=1)=>x.toString(2).padStart(w,"0");
function find(a,tick){
  let lo=0,hi=a.length;
  while(lo<hi){let m=(lo+hi)>>1;if(a[m]<tick)lo=m+1;else hi=m}
  return lo;
}
function nextEvent(dir){
  const a=nav[$("event").value];
  const i=dir>0?find(a,t+1):find(a,t)-1;
  if(a.length){
    const n=a[mod(i,a.length)];
    if($("event").value==="story")feedback.jump(n);
    else if(["hit","fault","write"].includes($("event").value))seekSignal($("event").value,n);
    else go(n,1);
  }
}
// A fault is simulator ground truth, a hit is a decoder input, and a
// frame toggle is a sign committed by the decoder. Keep separate clocks
// and indexes. They need not coincide or have a one-to-one correspondence.
const signals=[...$("activity").querySelectorAll("[data-signal]")];
function faultWindow(a,b=t){
  return physical.slice(find(faultTicks,a),find(faultTicks,b+1));
}
function faultSites([,i,,,sites,pauli]){
  // Doubled lattice coordinates relative to the incoming rectangle's
  // origin. A merged rectangle can extend onto its neighbour.
  return sites.flatMap(([x,y],j)=>pauli[j]&&pauli[j]!=="I"?
    [{i,u:(1+x)/2,v:(1+y)/2,pauli:pauli[j]}]:[]);
}
function faultRegion([n,i,,,sites]){
  if(sites.some(([x,y])=>Math.max(x,y)>2*R.d)){
    const joint=R.contacts.find(a=>a.a===i&&a.start<=n&&n<a.stop);
    if(joint)return siteName(i)+"/"+siteName(joint.b);
  }
  return siteName(i);
}
const parkedReaders=()=> (R.readers||[]).filter(r=>r.t<=t&&t<r.t+r.rounds);
const tickCount=n=>word(n)+(n===1?" tick":" ticks");
function runway(i){
  const slot=siteName(i);
  return [slot,slot[0]+mod(+slot[1]-1,7)];
}
// Offset relative to this tick's moving slot, in data-site spacings.
function parkedAt(n){
  const now=Math.min(t,R.terminal);
  return [(n-now)/2,(n%2-now%2)/2];
}
function seekSignal(key,n){
  active=-1;pin=track="";timeOrigin=null;
  if(key==="fault")showFaults=true;
  return go(n,key==="write"?"write":1);
}
function signalBar(e,taps){
  const live={
    fault:find(faultTicks,t)<find(faultTicks,t+1),
    hit:e.some(([k,b,kind])=>!k&&kind==="in"&&b<=pass),
    write:taps.length>0||e.some(row=>row[1]<=pass&&row[6])
  };
  for(const box of signals){
    const key=box.dataset.signal,a=nav[key]||[];
    box.hidden=!a.length;
    if(box.hidden)continue;
    box.classList.toggle("now",live[key]);
    const title={fault:"physical fault",hit:"detector hit",write:"frame toggle"}[key];
    box.title=title+" · "+(live[key]?"now · ":"")+word(a.length)+" ticks across this recording";
    for(const prev of [true,false]){
      const el=prev?box.firstElementChild:box.lastElementChild;
      const n=prev?a[find(a,t)-1]:a[find(a,t+1)];
      if(el.dataset.tick===String(n))continue;
      el.dataset.tick=String(n);
      const value=n==null?"—":word(n);
      el.disabled=n==null;
      el.textContent=prev?"‹ "+value:value+" ›";
      el.setAttribute("aria-label",(prev?"Previous ":"Next ")+title+(n==null?"":" at tick "+n));
      el.onclick=()=>seekSignal(key,n);
    }
  }
  $("physicalKey").hidden=$("truth").hidden=!physical.length;
  $("truth").setAttribute("aria-pressed",String(showFaults));
}
function activityButton(){
  const playing=running&&$("speed").value==="activity";
  $("activePlay").setAttribute("aria-pressed",String(playing));
  $("activePlay").textContent=playing?"Ⅱ Active passes":"▶ Active passes";
}
// A gap can end at a fault, a new input or a chart change. Adjacent
// rows may hold only charges or messages, so never rely on hit times to
// advance a running decoder. go() keeps the following tick paged in.
function advanceActivity(){
  const occupied=n=>rows.get(n)?.some(v=>v.length)||faultTicks[find(faultTicks,n)]===n;
  if(pass<3&&occupied(t))return advance(1,true);
  if(t===R.stop)return stop();
  let next=R.stop;
  if(occupied(t+1))next=t+1;
  else for(const key of ["fault","hit","write","out","up"]){
    const a=nav[key]||[];
    next=Math.min(next,a[find(a,t+1)]??R.stop);
  }
  return go(next,1,true);
}
function page(index){
  const raw=R.chunks[index], key=R.id+"/"+index;
  if(!raw)return [];
  if(!cache.has(key)){
    if(cache.size>9)cache.delete(cache.keys().next().value);
    const data=Uint8Array.from(atob(raw),c=>c.charCodeAt(0));
    const stream=new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip"));
    cache.set(key,new Response(stream).json());
  }
  return cache.get(key);
}
const focus=()=>R.id==="retry"?421450:R.id==="dirRaw"?R.path.exit:R.focus;
function load(link){
  stop();
  R=runs.find(x=>x.id===link.get("lake"))||runs[0];
  $("run").value=R.id;
  const input=$("download");
  $("handoffInput").hidden=R.example!=="handoff";
  $("handoffBytes").textContent=R.binary.match(/../g).join(" ").toUpperCase();
  $("handoffListing").textContent=R.example==="handoff"?handoffListing.join("\n"):"";
  input.download=R.example+".lake";
  input.href="data:application/octet-stream;base64,"+btoa(String.fromCharCode(...R.binary.match(/../g).map(x=>parseInt(x,16))));
  input.textContent="↓ "+input.download+" · "+(R.binary.length/2)+" B";
  $("model").textContent="Recorded RTL + simulated quantum noise  ·  seed "+R.seed+"  ·  "+word(R.terminal/112)+" laps";
  $("profile").textContent="Station solver in software  ·  "+(R.gateBus?
    R.replaySolver+" replay  /  "+R.gateSolver+" gate run":"weighted matching");
  nav={...R.nav,merge:unique(R.contacts.flatMap(c=>[c.start,c.stop]).filter(i=>i>=R.start&&i<=R.stop)),
       branch:R.decisions.map(d=>d.t)};
  const burst=R.burst;
  physical=R.physical||(burst?burst.sites.map(site=>[
    burst.t,R.life.findIndex(p=>p.slot===burst.slot&&p.birth<=burst.t&&endOf(p)>burst.t),
    burst.layer,burst.op,[site],burst.pauli
  ]):[]);
  faultTicks=physical.map(e=>e[0]);
  nav.fault=unique(faultTicks);
  showFaults=link.get("faults")!=="0";
  configureProgram();
  gateDisplay.configure(link);
  for(const o of $("event").options)o.disabled=!nav[o.value]?.length;
  if(!nav[$("event").value]?.length)$("event").value="hit";
  $("tick").min=R.start;
  $("tick").max=R.stop;
  const names=Array.from(new Set(R.life.map(p=>p.slot))).sort();
  $("zoom").replaceChildren(option("","Whole tape"),...names.map(s=>option(s,"Focus "+s)));
  if(R.requests&&!link.has("view")){
    link.set("view","trail");
    link.set("scale","log");
  }
  space.configure(link);
  pin=link.has("pin")?link.get("pin"):(R.burst&&space.on()?R.burst.slot:"");
  if(!names.includes(pin))pin="";
  $("zoom").value=pin;
  timeOrigin=null;
  track=names.includes(link.get("track"))?link.get("track"):"";
  $("span").value=["40","112","163","240","656","1312"].includes(link.get("span"))?link.get("span"):R.requests?"1312":R.burst&&space.on()?"163":"240";
  enlarged=link.get("large")==="1";
  $("joined").classList.toggle("enlarged",enlarged);
  $("expand").setAttribute("aria-pressed",String(enlarged));
  $("expand").textContent=enlarged?"Show history":"Enlarge tape";
  active=link.has("plane")?clamp(+link.get("plane")||0,-1,R.timers.length):-1;
  fields=link.get("fields")!=="0";
  lab=link.get("cam")==="lab";
  if(lab){pin="";track=""}
  $("note").textContent=R.note+(R.rtl?" RTL simulation · all three motion passes checked.":"");
  $("faultKey").hidden=!R.burst;
  $("timeoutKey").hidden=!R.nav.reject?.length;
  const rate=R.stress?"p = "+R.p.toExponential()+"  ·  window p = "+R.stress.p.toExponential()+"  ·  logical failure  ·  ":
    R.p?"p = "+R.p.toExponential()+"  ·  ":"";
  $("meta").textContent="d = "+R.d+"  ·  "+rate+(physical.length?word(physical.length)+" gate faults  ·  ":"")+
    word(R.hits)+" detections  ·  drift phase "+R.phase;
  landmarks=[[focus(),"Key moment"],[R.start,"Start of run"]];
  if(R.stress)landmarks.push([R.stress.start,"Begin 20× noise"],[200878,"D0 · rises to L3"],[R.stress.stop,"End 20× noise"]);
  if(R.burst)landmarks.push([R.burst.t,"W5 · three X faults"],[203121,"W5 · rises to L1"],[203133,"W5 · rises to L2"],
    [203169,"W5 · rises to L3"],[203176,"W5 · drift and return"],[203208,"W5 · physical read"],[203263,"W5 · delayed exit"]);
  if(R.requests){
    landmarks.push(...feedback.landmarks());
  }else if(R.attempts){
    for(const [n,a] of R.attempts.entries()){
      const s=R.steps[35*n],first=R.sources.find(x=>x.t>s.start&&x.kind==="T");
      landmarks.push([a.start,"Attempt "+(n+1)], [first.t-2,"T launch "+(n+1)],
        [R.sources.find(x=>x.t>first.t&&x.kind==="Y").t-2,"Y launch "+(n+1)],
        [R.decisions[n*16+15].t,"CHECK "+(n+1)+(a.accepted?" · pass":" · reject")]);
    }
    landmarks.push([R.steps.at(-2).start,"Open PORT"]);
    if(!R.stress)landmarks.push([R.burst?direct.focus:R.focus,"First seam hit"]);
    landmarks.push([R.contacts.find(c=>c.start>=R.steps.at(-2).start&&siteName(c.a)==="F0"&&siteName(c.b)==="W0").start,"Second Bell joints"],
      [R.decisions.at(-1).t,"Dock decision"]);
    if(R.id==="retry")landmarks.push([136297,"Two sectors promote"],[136300,"Messages cross W1–W2"],[421436,"Promotion during PORT"],
      [421970,"W5 promotion"],[421972,"W5 frame change"],[422016,"Bell projections"]);
    else{
      landmarks.push([3952,"Delayed seam absorbs"],[68894,"Attraction on D4"],
        [R.stress?R.focus:200689,"Simultaneous handoff"],[203208,"Four Bell readouts"]);
    }
  }
  if(R.station)landmarks.push([R.station.peak,"Peak decoder load"]);
  if(R.station?.inputs)landmarks.push([R.station.inputs.peak,"Most parity changes"]);
  if(R.station?.upset)landmarks.push([R.station.upset.upset_tick,"T result flipped in controller B"]);
  landmarks.push([R.stop,"End of run"]);
  $("chapter").replaceChildren(option("","Jump to moment…"),...landmarks.map(([n,l])=>option(n,l)));
  $("chapter").value="";
  const at=link.has("t")?+link.get("t"):focus();
  return go(at, +(link.get("pass")|| 1));
}
function updateLink(){
  const h=new URLSearchParams({lake:R.id,t,pass,pin});
  space.write(h);
  gateDisplay.write(h);
  if(track)h.set("track",track);
  if(enlarged)h.set("large",1);
  if($("span").value!=="240"||R.burst||R.requests)h.set("span",$("span").value);
  if(active>=0)h.set("plane",active);
  if(!fields)h.set("fields","0");
  if(!showFaults)h.set("faults","0");
  if(lab)h.set("cam","lab");
  history.replaceState(null,"","#"+h);
}
async function go(n,s=pass,playing=false,block=-1){
  if(!playing)stop();
  const ticket=++serial, dest=clamp(Math.round(n)||0,R.start,R.stop);
  const [lo,hi]=windowRange(dest);
  const first=Math.floor(Math.min(lo-56,dest-spanTicks(),dest-deadline())/chunk),last=Math.floor((Math.max(hi-1,dest+1))/chunk);
  const key=R.id+"/"+first+"/"+last;
  if(view.key!==key){
    const [pages]=await Promise.all([
      Promise.all(Array.from({length:last-first+1},(_,j)=>page(first+j))),
      loadTiming(R.station),gateDisplay.load(R.gateBus)
    ]);
    if(ticket!==serial)return;
    rows=new Map(pages.flat().map(([u,...rest])=>[u,rest]));
    view.key=key;
  }
  if(s==="write"){
    const row=rows.get(dest);
    s=row?.[2].length?1:row?.[0].find(e=>e[6])?.[1]||1;
  }
  selectedBlock=block;
  t=dest; pass=clamp(Math.round(s)||1,1,3);
  if(!drag){
    const radius=Math.min(90,Math.ceil((R.stop-R.start)/2));
    const lo=clamp(t-radius,R.start,Math.max(R.start,R.stop-radius*2));
    $("local").min=lo; $("local").max=Math.min(lo+2*radius,R.stop);
    $("lo").textContent=word(lo);$("hi").textContent=word($("local").max);
  }
  $("local").value=t; $("tick").value=t; $("slice").value=pass;
  draw();
  if(!running)updateLink();
}
function advance(n,play=false){
  let v=clamp(3*t+pass-1+n,3*R.start,3*R.stop+2);
  if(v===3*R.stop+2)stop();
  return go(Math.floor(v/3),1+v%3,play);
}
function stop(){
  if(!running)return;
  running=false;$("play").textContent="▶ Play";activityButton();updateLink();
}
async function animate(now){
  if(!running)return;
  const rate=$("speed").value, story=rate==="story";
  const passes=rate==="activity"?6:rate==="lap"?3*14*(R.d+1):+rate;
  fraction+=Math.min(.15,(now-clock)/1000)*(story ? .5 : passes);
  clock=now;
  const count=Math.floor(fraction);
  if(count){
    fraction-=count;
    if(story)await feedback.advance();
    else if(rate==="activity")await advanceActivity();
    else await advance(count,true);
  }
  if(running)requestAnimationFrame(animate);
}
async function play(){
  if(running)return stop();
  if(t===R.stop)await go(R.start,1);
  running=true;$("play").textContent="Ⅱ Pause";activityButton();
  fraction=0;clock=performance.now();requestAnimationFrame(animate);
}


// Device pixel scaling keeps the sub-cell glyphs crisp in either camera.
function canvas(id){
  const el=$(id), c=el.getContext("2d"), {width:w,height:h}=el.getBoundingClientRect();
  const d=Math.min(3,window.devicePixelRatio||1);
  if(el.width!==Math.round(w*d)||el.height!==Math.round(h*d)){
    el.width=Math.round(w*d);el.height=Math.round(h*d);
  }
  c.setTransform(d,0,0,d,0,0);
  c.clearRect(0,0,w,h);
  return [c,w,h];
}
function line(c,x,y,X,Y,color,width=1){
  c.strokeStyle=color;c.lineWidth=width;c.beginPath();c.moveTo(x,y);c.lineTo(X,Y);c.stroke();
}
function text(c,s,x,y,color,size=12,align="center",weight=500){
  c.fillStyle=color;c.textAlign=align;c.textBaseline="middle";
  c.font=weight+" "+size+"px ui-monospace, Menlo, Consolas, monospace";
  c.fillText(s,x,y);
}
function dot(c,x,y,r,color){
  c.fillStyle=color;c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.fill();
}
function box(c,x,y,w,h,r,fill,stroke,width=1){
  c.beginPath();c.roundRect(x,y,w,h,r);
  if(fill){c.fillStyle=fill;c.fill()}
  if(stroke){c.strokeStyle=stroke;c.lineWidth=width;c.stroke()}
}
function arrow(c,x,y,X,Y,col,w=2,size=5){
  const a=Math.atan2(Y-y,X-x);
  line(c,x,y,X,Y,col,w);
  for(const s of [-.6,.6])line(c,X,Y,X-size*Math.cos(a+s),Y-size*Math.sin(a+s),col,w);
}
/* gates */
/* program */
/* history */
/* space */
/* feedback */

// These symbols encode different events. None is a proposed recovery.
function faultMark(c,x,y,r,pauli,outline=false){
  function hex(a){
    c.beginPath();
    for(let j=0;j<6;j++)c.lineTo(x+a*Math.cos(j*Math.PI/3),y+a*Math.sin(j*Math.PI/3));
    c.closePath();
  }
  if(outline){
    hex(r+4);c.strokeStyle="#ffab74da";c.lineWidth=1.5;c.stroke();
  }
  hex(r);
  c.fillStyle="#ffab74";c.fill();c.strokeStyle="#411e27";c.lineWidth=1.4;c.stroke();
  if(r>=5.5)text(c,pauli,x,y+.3,"#33172b",r*1.38,"center",800);
}
function cancelMark(c,x,y,r){
  dot(c,x,y,r+1,"#361d33");
  for(const side of [-1,1]){
    const tip=x+side*r*.245;
    c.beginPath();c.moveTo(tip,y);
    for(const dir of [-1,1])c.lineTo(x+side*r*.92,y+dir*r*.74);
    c.closePath();c.fillStyle=rose;c.fill();
  }
}
function timeoutMark(c,x,y){
  dot(c,x,y,7,rose);
  text(c,"!",x,y,"#411127",12,"center",800);
}
function point(id,k=0,age=0){
  const [i,s,u,v]=decode(id), p=pos[i], d=R.d;
  const a=u===d?d+.5:u, b=2*v+(u+s)%2;
  const offset=Math.min(view.unit*.23,3)*k;
  const now=Math.min(t,R.terminal), elapsed=lab?now-Math.min(t-age,R.terminal):age;
  const x=p.x+(.5+(s?b:a))*view.unit+offset-elapsed*view.trail;
  const gait=lab&&elapsed%2?(now%2?-1:1)*view.unit/2:0;
  return [x,p.y+(.5+(s?a:b))*view.unit-offset+gait];
}
function frame(){
  const [c,w,h]=canvas("scene");
  const nr=R.attempts?4:2,d=R.d;
  const hpad=w<520?12:25;
  const dual=pin&&(R.attempts&&["W5","D5"].includes(pin));
  const reader=pin&&parkedReaders().find(r=>runway(r.i).includes(pin));
  const scale=pin?(dual?2.19:1.19):nr;
  const pitch=Math.min((w-2*hpad)/(reader?2.19:pin?1.66:7), (h-34)/scale);
  const unit=pitch/(d+1);
  const period=7*pitch, displayT=Math.min(t,R.terminal);
  const walk=lab?displayT*unit/2:0;
  const org=lab?3:reader?+siteName(reader.i)[1]-.5:pin?+pin[1]:(blocks[instruction]?.left==="PORT"?6:2);
  const center=pin?(dual&&R.attempts?1.5:slots.indexOf(pin[0])):(nr-1)/2;
  const left=pin?0:(w-period)/2,right=w-left;
  const top=h/2-(center+.5)*pitch+(lab?(displayT%2)*unit/2:0);
  const X=col=>w/2+mod((col-org)*pitch+walk+period/2,period)-period/2;
  pos=R.life.map(p=>({x:X(+p.slot[1])-pitch/2,y:top+slots.indexOf(p.slot[0])*pitch}));
  Object.assign(view,{c,w,h,pitch,unit,trail:lab?unit*.5:0,period,left,right,top,click:[],readers:[]});
  c.lineJoin=c.lineCap="round";
  for(let y=0;y<nr;y++){
    const y0=top+y*pitch;
    c.fillStyle=y%2?"#13293c":"#142e43";
    c.fillRect(left,y0,right-left,pitch);
    if(!pin&&w>490){
      text(c,slots[y],left-19,y0+pitch/2,"#bfd6e7",13,"center",700);
      text(c,"→",right+17,y0+pitch/2,"#7294ad",16);
    }
    if(y===2)line(c,left,y0,right,y0,"#516a84",1.5);
  }
  c.save();c.beginPath();c.rect(left,0,right-left,h);c.clip();
  // Fine hardware sites are fixed in Lab and slide under the Follow camera.
  const delta=lab?0:-displayT*unit/2;
  for(let x=left+mod(delta,unit*2);x<right;x+=unit*2){
    for(let y=mod(top-(lab?(displayT%2)*unit/2:0),unit*2);y<h;y+=unit*2)
      dot(c,x,y,.8,"#3a5265");
  }
  for(let col=0;col<7;col++){
    const x=X(col);
    if(!pin)text(c,col,lab?left+(col+.5)*pitch:x,top-9,"#94b5ca",11);
    for(let y=0;y<nr;y++){
      view.click.push([x,top+(y+.5)*pitch,slots[y]+col]);
      text(c,slots[y]+col,x,top+(y+.5)*pitch,"#486578",11);
    }
  }
  return c;
}


function patch(c,i,p,ghost,source){
  const {x:x0,y:y0}=pos[i],{unit,pitch,period}=view;
  const [dx,dy]=source?parkedAt(p.birth):[0,0];
  const x=x0+dx*unit,y=y0+dy*unit;
  const d=R.d,g=unit*.41,w=pitch-2*g;
  const busy=p.birth<=t&&t<p.birth+8&&p.prep;
  const retiring=p.end&&t>=p.end-8&&t<p.end;
  const tone=p.slot===sight&&!source&&!ghost?"#b5ffea":source?"#e4b3ff":retiring?"#fda2be":busy?mint:ghost?purple:"#7495aa";
  for(let xx of [x-period,x,x+period]){
    if(xx+pitch<view.left||xx>view.right||y+pitch<0||y>view.h)continue;
    c.save();
    if(ghost)c.setLineDash([4,4]);
    box(c,xx+g,y+g,w,w,Math.min(7,w*.08),ghost?"#342f5133":source?"#432e59":"#19394e",tone,source||busy?1.6:.9);
    c.setLineDash([]);
    const r=clamp(unit*.077,.65,1.85);
    if(!ghost&&!source){
      for(let a=1;a<=d;a++)for(let b=1;b<=d;b++){
        dot(c,xx+a*unit,y+b*unit,r,"#628397");
        if(a<d&&b<d&&unit>7){
          const X=xx+(a+.5)*unit,Y=y+(b+.5)*unit;
          c.beginPath();c.moveTo(X-unit*.45,Y);c.lineTo(X,Y-unit*.45);
          c.lineTo(X+unit*.45,Y);c.lineTo(X,Y+unit*.45);c.closePath();
          c.fillStyle=(a+b)%2?"#74d0ff11":"#f0c26f0e";c.fill();
        }
      }
      if(unit>6){
        line(c,xx+g,y+2*g,xx+g,y+pitch-2*g,"#cdad73",1.6);
        line(c,xx+2*g,y+g,xx+pitch-2*g,y+g,"#79b9d8",1.6);
      }
    }
    const caption=p.slot+(retiring?" M"+p.read:busy?" +"+p.prep:ghost?" ◌":"");
    const label=source?source.kind+(source.kind==="Y"?"+":"")+" launch":caption;
    const size=pitch<70?10:12;
    if(!source||pitch>70){
      box(c,xx+g+2,y+g+2,label.length*size*.61+7,size+5,3,"#11283af5");
      text(c,label,xx+g+5,y+g+size*.5+5,ghost?purple:source||retiring||busy?tone:"#bfd7e5",size,"left",600);
    }
    const role=labelAt(i,t);
    if(!source&&!ghost&&role&&role!==p.slot&&pitch>44){
      const fs=Math.min(15,Math.max(10,(w-7)/(.63*role.length)));
      const tw=fs*.62*role.length+5;
      if(tw<w){
        box(c,xx+(pitch-tw)/2,y+pitch*.57-fs*.66,tw,fs*1.32,3,"#0d2339cb");
        text(c,role,xx+pitch*.5,y+pitch*.57,["T","T?","Y+"].includes(role)?base[0]:toneOf(p.slot),fs,"center",650);
      }
    }
    if(ghost&&p.slot===sight&&w>42)text(c,"read",xx+pitch/2,y+pitch*.79,rose,11);
    if(source){
      text(c,source.kind==="Y"?"Y+":"T",xx+pitch/2,y+pitch/2,"#e6bdff",18,"center",700);
      if(pitch>85)text(c,tickCount(p.birth-t),xx+pitch/2,y+pitch*.73,"#e6bdff",11);
    }
    c.restore();
  }
}
function parkedRead(c,{i,t:n,rounds}){
  const {unit,pitch,period,left,right}=view,[dx,dy]=parkedAt(n);
  const x=pos[i].x+unit*dx,y=pos[i].y+unit*dy;
  const g=unit*.41,width=pitch-2*g,leftTicks=n+rounds-t;
  view.readers.push({i,n,leftTicks,q:[left+mod(x+pitch/2-left,period),y+pitch/2]});
  for(const xx of [x-period,x,x+period]){
    if(xx+pitch<left||xx>right)continue;
    box(c,xx+g,y+g,width,width,5,"#4e2843",rose,2);
    const label=pitch>76?siteName(i)+" MY":"MY";
    text(c,label,xx+pitch/2,y+pitch*.43,rose,clamp(pitch*.19,10,17),"center",750);
    if(pitch>82)text(c,tickCount(leftTicks),xx+pitch/2,y+pitch*.65,fg,12);
    line(c,xx+g,y+pitch*.8,xx+g+width*leftTicks/rounds,y+pitch*.8,rose,2);
  }
}
function seam(c,a,physical,delayed){
  const {pitch:p,unit:u,period}=view;
  const {x,y}=pos[a.a], s=a.axis;
  const col=physical?base[s]:purple;
  for(const dx of [-period,0,period]){
    const X=x+dx+p*(s?.5:1),Y=y+p*(s?1:.5);
    if(physical){
      box(c,X-(s?p*.44:u*.72),Y-(s?u*.72:p*.44),s?p*.88:u*1.44,s?u*1.44:p*.88,3,
          s?"#214763":"#554735",col,1);
      for(let n=-R.d/2+.5;n<=R.d/2;n++)dot(c,X+s*n*u,Y+(1-s)*n*u,clamp(u*.14,1,2.3),col);
    }
    if(delayed){
      c.setLineDash([4,4]);
      line(c,X-s*p*.48,Y-(1-s)*p*.48,X+s*p*.48,Y+(1-s)*p*.48,purple,2);
      c.setLineDash([]);
    }
    if(p>=64){
      const a=X+(s?p*.32:0),b=Y+(s?0:p*.32);
      box(c,a-12,b-8,24,16,4,col);
      text(c,physical?(s?"XX":"ZZ"):"Δ",a,b,"#112536",11,"center",700);
    }
  }
}
function showEdges(c,e,age,tag){
  const {unit,period}=view, counts=new Map(), size=clamp(unit*.47,4,10);
  for(const [k,b,kind,src,dst,,mask] of e){
    if(!selected(k)||b>tag)continue;
    const id=dst<0?src:dst;
    if(dst>=0&&kind!=="up"){
      const key=[k,b,kind==="drift"?"d":"m",dst].join(",");
      counts.set(key,(counts.get(key)||0)+1);
    }
    if(src===dst&&kind!=="up")continue;
    let [X,Y]=point(id,k,age);
    const col=color(id);
    if(kind==="in"||kind==="up"){
      const up=k||kind==="up";
      c.strokeStyle=up?purple:col;c.lineWidth=1.45;
      c.beginPath();c.arc(X,Y,size+(up?6:3)+age,0,2*Math.PI);c.stroke();
      if(kind==="up"&&!age)text(c,"↑"+plane(k+1),X+size+5,Y-size-7,purple,12,"left",650);
    }else if(dst<0){
      const reject=kind==="reject";
      const end=reject?rose:mint;
      const z=kind==="low"?-1:kind==="high"?1:0;
      const [a,b]=sector(src)==="X"?[X,Y+z*unit]:[X+z*unit,Y];
      if(z)arrow(c,X,Y,a,b,end,2,5);
      dot(c,a,b,size+2,end);dot(c,a,b,size-1,"#10293b");
      text(c,reject?"!":mask?"⊕":"·",a,b,end,13,"center",700);
    }else{
      let [x,y]=point(src,k,age);
      if(Math.abs(x-X)>period/2)x+=Math.sign(X-x)*period;
      arrow(c,x,y,X,Y,col,2.5,clamp(unit*.38,3,7));
    }
  }
  const crosses=[];
  for(const [key,n] of counts)if(n%2===0){
    const [k,, ,id]=key.split(",").map(Number);
    const [x,y]=point(id,k,age),r=size+2;
    cancelMark(c,x,y,r);
    crosses.push(id);
  }
  return crosses;
}


function renderTape(edges,states){
  const c=frame(),{unit,pitch}=view;
  const cells=states.filter(([k,b])=>b===pass&&selected(k));
  const retained=new Set(), activePlanes=new Set();
  for(const [k,,a] of cells){
    activePlanes.add(k);
    for(let i=0;i<a.length;i+=3)retained.add(a[i]>>16);
  }
  for(const [k,b,,a,d] of edges)if(selected(k)&&b<=pass){
    activePlanes.add(k);
    for(const p of [a,d])if(p!==-1)retained.add(p>>16);
  }
  for(let age=1;age<=8;age++){
    for(const [k,,,a,b] of rows.get(t-age)?.[0]||[]){
      if(selected(k))for(const id of [a,b])if(id>=0)retained.add(id>>16);
    }
  }
  const borders=[];
  for(const a of R.contacts){
    if(a.start>t||a.stop+deadline()<t)continue;
    const physical=t<a.stop;
    let delayed=false;
    for(let k=0;k<=R.timers.length;k++){
      if(active<0?!activePlanes.has(k):active!==k)continue;
      const {start,stop,open,close}=windowOf(a,k);
      const live=t>=start&&t<stop, across=t>=open&&t<close;
      if(live!==physical||across!==physical)delayed=true;
    }
    if(physical||delayed)borders.push([a,physical,delayed]);
  }
  for(const [i,p] of R.life.entries()){
    const visible=p.birth<=t&&(p.end==null||p.end>t)&&t<=R.terminal;
    if(visible||retained.has(i))patch(c,i,p,!visible);
  }
  for(const s of R.sources)if(s.t-s.rounds<=t&&t<s.t)patch(c,s.i,R.life[s.i],false,s);
  for(const reader of parkedReaders())parkedRead(c,reader);
  for(const a of borders)seam(c,...a);
  // The camera cuts the periodic grid, including moving checks at the
  // cut. Repaint the overlay one period either side under the same clip.
  let summary;
  for(const dx of pin?[0]:[0,-view.period,view.period]){
    c.save();
    c.translate(dx,0);
    const out=overlay(c,unit,pitch,cells,edges);
    if(!dx)summary=out;
    c.restore();
  }
  c.restore();
  return {...summary,borders};
}
function overlay(c,unit,pitch,cells,edges){
  // Registers in each local (u,v) basis. The X basis transposes u and v.
  const charges=[];
  for(const [k,,a] of cells)for(let i=0;i<a.length;i+=3){
    const id=a[i],f=a[i+1],age=a[i+2],[x,y]=point(id,k);
    if(!f){charges.push([x,y,id,k,age]);continue}
    if(!fields)continue;
    const s=decode(id)[1], du=f===3?-1:1,dv=f===2?-1:1;
    const u=s?dv:du,v=s?du:dv;
    const r=clamp(unit*.41,2.4,10);
    c.globalAlpha=.74-.37*age/R.timers[k];
    arrow(c,x+u*r*.16,y+v*r*.16,x+u*r,y+v*r,["",purple,"#84dfd3","#ffa7cf"][f],r>5?1.45:1,Math.max(1.6,r*.5));
    c.globalAlpha=1;
  }
  for(let a=8;a>0;a--){
    const last=rows.get(t-a);
    if(!last)continue;
    c.globalAlpha=(9-a)/16;
    showEdges(c,last[0],a,3);
  }
  c.globalAlpha=1;
  const crosses=showEdges(c,edges,0,pass);
  if(selected(0))for(const [,id,mask] of rows.get(t)?.[2]||[])if(mask){
    const [x,y]=point(id);
    dot(c,x,y,8,"#0c2637");
    text(c,"⊕",x,y,mint,17,"center",700);
  }
  for(const [x,y,id,k,age] of charges){
    const r=clamp(unit*.43,5,12);
    c.save();c.translate(x,y);c.shadowColor=color(id);c.shadowBlur=10;
    if(id&32768)c.rotate(Math.PI/4);
    const radius=id&32768?1:r;
    box(c,-r,-r,2*r,2*r,radius,color(id),"#11202c",1.4);
    c.restore();
    if(r>6)text(c,age,x,y+1,"#0c2435",r>=10?12:10,"center",700);
    if(k>0||pitch>155){
      const name=plane(k)+(r<=6?"·"+age:"");
      const a=x+7*name.length+16>view.right?x-r-9-7*name.length:x+r+3;
      box(c,a,y-16,7*name.length+6,14,3,"#0c2035eb");
      text(c,name,a+3,y-8,k?purple:fg,11,"left",650);
    }
  }
  if(showFaults)for(const row of faultWindow(t))for(const {i,u,v,pauli} of faultSites(row)){
    const p=pos[i];
    faultMark(c,p.x+unit*u,p.y+unit*v,clamp(unit*.43,5.7,9),pauli);
  }
  return {crosses,charges};
}

function inspect(edges,states,taps,seen){
  const counts=R.timers.map(()=>[0,0]);
  for(const [k,b,a] of states)if(b===pass)
    for(let i=0;i<a.length;i+=3)counts[k][+(a[i+1]!==0)]++;
  if(!space.on())miniatures(edges,states,counts);
  const events=[],xors=[];
  for(const r of parkedReaders())
    events.push("Stationary MY · "+siteName(r.i)+" · "+tickCount(r.t+r.rounds-t)+" left");
  for(const fault of faultWindow(t)){
    const [,,layer,op,sites,pauli]=fault;
    const xy=sites.map(([x,y])=>"("+x+","+y+")").join(" → ");
    events.push("Fault "+pauli+" · "+faultRegion(fault)+" "+op+" · gate layer "+layer+" · "+xy);
  }
  for(const [k,b,kind,src,dst,age,mask] of edges){
    if(!selected(k)||b>pass)continue;
    const id=dst<0?src:dst, label=plane(k)+" · "+describe(id);
    if(kind==="up")events.push(describe(id)+" → "+plane(k+1)+" at age "+age);
    if(kind==="in"&&!k)events.push("Hit on "+describe(dst));
    if(kind==="reject")events.push("Timeout on "+describe(src));
    if(kind==="low"||kind==="high"||kind==="exit"){
      events.push(label+" → "+(kind==="exit"?"wall":kind+" lip"));
      if(mask)xors.push("Exit ⊕ "+mask);
    }
    if((kind==="drift"||kind==="move")&&src!==dst&&(!b||b===pass))
      events.push((b?"Move ":"Drift ")+describe(src)+" → "+(mslot(src)!==mslot(dst)?mslot(dst)+" ":"")+"("+decode(dst).slice(2).join(",")+")");
  }
  for(const [kind,,m] of taps)xors.push((kind==="chart"?"Chart":"Entry")+" ⊕ "+m);
  for(const id of seen.crosses)events.unshift("Cancel at "+describe(id));
  if(seen.charges.length){
    for(const [,,id,k,a] of seen.charges)events.push(plane(k)+" · "+describe(id)+" · age "+a);
  }
  $("what").textContent="Tick "+word(t)+" · through pass "+pass;
  $("detail").innerHTML=events.length?events.join("<br>"):states.length?"Only messages remain in view.":"No motion on this tick.";
  $("readouts").innerHTML=xors.join("<br>");
  const ledger=$("ledger");
  ledger.replaceChildren();
  const end=find(nav.write||[],t+1);
  for(const n of (nav.write||[]).slice(Math.max(0,end-3),end).reverse()){
    const past=rows.get(n);
    if(!past)continue;
    const label=past[2].map(a=>a[2]).concat(past[0].filter(a=>a[6]&&(n<t||a[1]<=pass)).map(a=>a[6]));
    if(!label.length)continue;
    const el=document.createElement("button");
    el.onclick=()=>seekSignal("write",n);
    el.textContent=word(n)+"  ⊕ "+label.join(" + ");
    ledger.append(el);
  }
  if(!ledger.children.length)ledger.textContent="No recent toggles";
}


function decisions(step){
  const box=$("decision");
  if(R.requests){feedback.decision(box);return}
  if(R.attempts){
    const d=R.decisions.findLast(x=>x.t<=t);
    let lines='<h3>Latest decision</h3>';
    if(d){
      const n=d.kind==="CHECK"?4:1;
      const label=n===4?(d.value?"Reject & retry":"Accept → PORT"):(d.value?"Install S":"Discard Y+");
      lines+="<b>"+d.kind+(d.j?" "+d.j:"")+" · "+label+"</b><br>";
      lines+='<span class="num">'+bits(d.raw,n)+" ⊕ "+bits(d.correction,n)+" = "+bits(d.value,n)+"</span>";
      lines+='<div class="muted">Raw ⊕ repair · tick '+word(d.t)+"</div>";
    }else lines+="Waiting for the first T selector.";
    if(t===R.stop)lines+="<b>"+(R.released?"Released":"Flagged")+" · fidelity "+R.fidelity.toFixed(5)+"</b>";
    box.innerHTML=lines;
  }else{
    const status=R.rejected?"Receiver rejection":R.truth===R.output?"Frame recovered":"Wrong accepted frame";
    box.innerHTML="<h3>Recorded outcome</h3><b>"+status+"</b><br><span class='num'>"+bits(R.output,10)+"</span> decoded<br><span class='num'>"+bits(R.truth,10)+"</span> expected";
  }
}
// The coordinates here are fixed to the hardware, independent of the
// camera. Attach the measured whole-row cost to all three motion passes.
function loadTiming(station){
  if(!station)return;
  async function unpack(raw){
    const data=Uint8Array.from(atob(raw),c=>c.charCodeAt(0));
    const stream=new Blob([data]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new DataView(await new Response(stream).arrayBuffer());
  }
  return station.ready??=Promise.all([
    unpack(station.costs).then(v=>station.words=v),
    station.inputs&&unpack(station.inputs.events).then(v=>station.pins=v)
  ]);
}
function delivery(station){
  const pins=station.pins,panels=[new Uint16Array(28),new Uint16Array(28)];
  $("delivery").hidden=!pins;
  if(!pins)return panels;
  // Records are sorted (tick, physical center), independent of the bank
  // permutation. A center may belong to the patch entering from the west.
  let lo=0,hi=pins.byteLength/6;
  while(lo<hi){
    const mid=(lo+hi)>>1;
    if(pins.getUint32(mid*6,true)<t)lo=mid+1;else hi=mid;
  }
  const totals=[0,0];
  for(let at=6*lo;at<pins.byteLength&&pins.getUint32(at,true)===t;at+=6){
    const panel=Math.floor(pins.getUint16(at+4,true)/(R.d+1)**2),side=+(panel>=28);
    panels[side][panel%28]++;totals[side]++;
  }
  $("contractions").textContent="▌ "+totals[0]+" incoming";
  $("expansions").textContent="▌ "+totals[1]+" outgoing";
  const upset=station.upset?.upset_tick;
  $("upset").hidden=upset==null;
  const changed=t>=upset;
  $("voting").classList.toggle("alert",changed);
  if(t===upset){
    const voted=R.decisions.find(d=>d.kind==="T"&&d.t===t).value;
    $("voting").textContent="T bit   A "+voted+"   B "+(voted^1)+"   C "+voted+"   →   "+voted+" on both paths · B isolated";
  }else{
    $("voting").textContent=changed?"A + C agree · B isolated since "+word(upset):"A + B + C agree · gates and decoder";
  }
  return panels;
}
function banks(states){
  const station=R.station;
  $("banks").hidden=!station?.words;
  if(!station?.words)return;
  const panels=delivery(station);
  const timing=station.summary.spatial, pitch=2*R.d+2, fixed=t>=R.terminal;
  const shift=Math.floor(Math.min(t,R.terminal)/pitch)%7, left=pitch-t%pitch;
  const cost=station.words.getUint16(2*t,true);
  $("budget").textContent=(cost>>9)+" / "+timing.period+" clocks   ·   shared "+(cost&511)+
                         "   ·   FIFO peak "+timing.peak_fill+"/"+timing.depth;
  $("transfer").textContent=fixed?"Stationary probe":left===1?"Shifts after pass 3":"Shifts in "+left+" ticks";
  $("hop").disabled=fixed||(pass===3&&t===R.terminal-1);
  const occupied=new Map(), spares=new Map();
  // Fresh D histories temporarily live on V while old D drains. Both
  // hardware banks rotate together. Physical pins remain on the D row.
  const readLayer=blocks[instruction]?.layers?.find(l=>l.start<=t&&t<l.stop&&l.ops[0][0]==="read");
  for(const [, ,slot,reset] of readLayer?.ops||[]){
    if(reset!=="Z")continue;
    const fresh=R.life.findIndex(l=>l.slot===slot&&l.birth>readLayer.start&&l.birth<=t);
    if(fresh>=0)spares.set("V"+slot[1],fresh);
  }
  for(const [level,sub,values] of states)if(sub===pass)
    for(let i=0;i<values.length;i+=3){
      const id=values[i]>>16,source=siteName(id),v="V"+source[1];
      const slot=spares.get(v)===id?v:source;
      occupied.set(slot,Math.max(occupied.get(slot)??-1,level));
    }
  const [c,w]=canvas("residents"),dx=w/7;
  const description=[];
  for(let col=0;col<7;col++){
    const x=dx*(col+.5);
    text(c,(dx>=80?"Bank ":"")+col,x,11,"#abc0d1",11);
    if(!fixed&&col<6)text(c,"→",x+dx/2,11,left===1?mint:"#628998",13);
    for(let row=0;row<4;row++){
      const slot=slots[row]+mod(col-shift,7),level=occupied.get(slot);
      const y=29+row*18+(row>1?3:0),live=level!==undefined,focus=pin===slot;
      const ink=level?purple:mint;
      box(c,col*dx+1,y-8,dx-2,16,3,live?(level?"#433e64":"#17534f"):"#1d384c",focus?fg:live?ink:null);
      const replacement=spares.has(slot);
      const name=replacement?slot+(dx>=65?" ← D"+slot[1]:"+"):slot;
      if(replacement)description.push(slot+" at bank "+col+" tracking fresh D"+slot[1]);
      const label=live?slot+" "+(level?"L"+level:(dx>=80?"Fine":"F")):name;
      text(c,label,x,y+.3,live?fg:focus?fg:replacement?mint:"#9cb6c7",dx<50?10:11, "center",live?650:500);
      if(live)description.push(slot+" at bank "+col+" on "+plane(level));
      for(let side=0;side<2;side++){
        const count=panels[side][row*7+col];
        if(!count)continue;
        const width=Math.min(Math.max(2,dx*.12),2+count*2);
        const start=side?(col+1)*dx-2-width:col*dx+2;
        box(c,start,y-6,width,12,1,base[side]);
        description.push(slots[row]+" panel "+col+", "+count+(side?" outgoing":" incoming"));
      }
    }
  }
  $("residents").setAttribute("aria-label",description.join(", ")||"No occupied decoder registers");
}
function draw(){
  const [e,s,a]=rows.get(t)||[[],[],[]];
  signalBar(e,a);
  const step=updateProgram();
  gateDisplay.draw();
  // Don't leave the camera following an empty slot on a program jump.
  if(space.on()&&pin&&!R.life.some(p=>p.slot===pin&&p.birth<=t&&endOf(p)>=t-Math.max(spanTicks(),deadline()))&&
      !R.sources.some(s=>siteName(s.i)===pin&&t>=s.t-s.rounds&&t<s.t))pin="";
  sight=pin||track||slotForInspection();
  const h=phaseTitle(step);
  $("heading").textContent=h;
  $("auto").setAttribute("aria-pressed",String(!pin&&!track));
  const rev=14*(R.d+1), moved=Math.min(t,R.terminal);
  $("moment").textContent="Tick "+word(t)+"."+pass+"  ·  "+word(Math.floor(moved/rev))+
    " laps + "+moved%rev+"/"+rev+(t>=R.terminal?"  ·  stationary probe":"")+
    "  ·  "+(lab?"hardware coordinates":"moving coordinates");
  for(const [id,on] of [["lab",lab],["follow",!lab],["field",fields]])$(id).setAttribute("aria-pressed",String(on));
  $("zoom").value=pin;
  band();
  banks(s);
  if(!space.on())drawHistory();
  const seen=space.on()?space.render(e,s):renderTape(e,s);
  inspect(e,s,a,seen);
  decisions(step);
  $("scene").setAttribute("aria-label",h+" at tick "+t+", pass "+pass+". "+$("detail").innerText);
  document.body.dataset.ready=R.id+"/"+t+"/"+pass;
}
function redraw(){
  if(t==null)return;
  draw();updateLink();
}
for(const [title,group] of [["Programs",runs.filter(r=>r.requests)],["Same handoff input",runs.filter(r=>!r.requests)]]){
  const menu=document.createElement("optgroup");
  menu.label=title;
  menu.append(...group.map(r=>option(r.id,r.title)));
  $("run").append(menu);
}
$("tryT").onclick=()=>load(new URLSearchParams({lake:"dirRaw",cam:"lab",span:"112"}));
$("run").onchange=e=>{
  const lake=e.target.value, next=runs.find(r=>r.id===lake);
  const link=new URLSearchParams({lake});
  if(lab)link.set("cam","lab");
  if(lab||!next.requests||R.requests){
    link.set("view",space.mode());
    link.set("scale",$("depthScale").value);
    if(next.requests)link.set("span",$("span").value);
  }
  load(link);
};
$("chapter").onchange=e=>{
  if(e.target.value==="")return;
  const dest=+e.target.value;
  active=-1;track="";
  pin=!lab&&R.burst&&space.on()&&dest>=R.burst.t&&dest<=R.focus+clockOf(R.timers.length-1)?R.burst.slot:"";
  go(dest,1);e.target.value="";
};
$("upset").onclick=()=>go(R.station.upset.upset_tick,1);
$("hop").onclick=()=>{
  const pitch=2*R.d+2;
  const last=t+pitch-1-t%pitch;
  go(Math.min(R.terminal-1,last+(last===t&&pass===3?pitch:0)),3);
};
$("play").onclick=play;
$("speed").onchange=activityButton;
$("activePlay").onclick=()=>{
  if(running&&$("speed").value==="activity")return stop();
  $("speed").value="activity";
  active=-1;track=pin="";timeOrigin=null;showFaults=true;
  redraw();activityButton();
  if(!running)play();
};
$("back").onclick=()=>advance(-1);
$("next").onclick=()=>advance(1);
$("slice").onchange=e=>go(t,+e.target.value);
$("tick").onchange=e=>go(+e.target.value);
$("local").oninput=e=>go(+e.target.value);
$("local").onpointerdown=()=>{drag=true};
window.addEventListener("pointerup",()=>{drag=false});
$("home").onclick=()=>load(new URLSearchParams({lake:R.id,view:space.mode(),scale:$("depthScale").value}));
$("prevEvent").onclick=()=>nextEvent(-1);
$("nextEvent").onclick=()=>nextEvent(1);
$("field").onclick=()=>{fields=!fields;redraw()};
$("truth").onclick=()=>{showFaults=!showFaults;redraw()};
$("lab").onclick=()=>{lab=true;pin="";track="";timeOrigin=null;space.reset();go(t)};
$("follow").onclick=()=>{lab=false;redraw()};
$("auto").onclick=()=>{space.reset();track="";pin="";redraw()};
$("zoom").onchange=e=>{space.reset();track="";pin=e.target.value;lab=false;redraw()};
$("scene").onclick=e=>{
  const reader=view.readers.find(({q:[x,y]})=>Math.max(Math.abs(x-e.offsetX),Math.abs(y-e.offsetY))<view.pitch/2);
  if(reader){go(reader.n,1);return}
  const item=view.click.find(([x,y])=>Math.max(Math.abs(x-e.offsetX),Math.abs(y-e.offsetY))<view.pitch/2);
  track="";pin=item&&pin!==item[2]?item[2]:"";lab=false;redraw();
};
document.addEventListener("keydown",e=>{
  if(e.metaKey||e.ctrlKey||e.altKey||e.target.matches("input,select"))return;
  if(e.code==="Space"&&!e.target.matches("button"))play();
  else if(["ArrowLeft","ArrowRight"].includes(e.code))advance((e.shiftKey?3:1)*(e.code==="ArrowLeft"?-1:1));
  else if(e.key==="]"||e.key==="[")nextEvent(e.key==="]"?1:-1);
  else return;
  e.preventDefault();
});
window.addEventListener("resize",redraw);
window.addEventListener("hashchange",()=>load(new URLSearchParams(location.hash.slice(1))));
load(new URLSearchParams(location.hash.slice(1)||"lake=dirRaw&cam=lab&span=112")).catch(e=>{
  $("heading").textContent="Trace unavailable";
  $("detail").textContent=e.message;
});
