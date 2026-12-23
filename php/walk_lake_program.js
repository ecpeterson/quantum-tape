// Program annotations refer to the current recording, never the RTL clock.
const violet="#c4afff", dim="#99b6cd";
let blocks=[], selectedBlock=-1, instruction=0, bandLimits=[], scrubBand, series=[];
const labelAt=(i,n)=>R.roles[i].findLast(([start])=>start<=n)?.[1]||"";
const siteName=i=>R.life[i].slot;
// Physical addresses use the two module lengths at every historical tick.
const stripRow=i=>slots.indexOf(siteName(i)[0]);
const stripLength=r=>R.flyby.lengths[r];
const panelBase=r=>R.flyby.lengths.slice(0,r).reduce((a,b)=>a+b,0);
const homePanel=(r,j)=>r===1&&j>=5?j+1:j;
const bankSlot=(r,x)=>{
  const j=mod(x-Math.floor(stripPosition(r,t)/(2*R.d+2)),stripLength(r));
  for(let k=0;k<7;k++)if(homePanel(r,k)===j)return slots[r]+k;
  return "";
};
const stripWidth=()=>lab?Math.max(...R.flyby.lengths):7;
// Distance travelled and position in the lab differ by the reset phase.
const stripPosition=(r,n)=>clamp(n,0,R.terminal)+(r>=2?(R.data_phase||0)*2*(R.d+1):0);
const stripMoving=(r,n)=>n<R.terminal;
function stripCounter(r,n){
  const N=stripLength(r),lap=N*2*(R.d+1),position=clamp(n,0,R.terminal);
  return {N,lap,laps:Math.floor(position/lap),offset:mod(position,lap),moving:stripMoving(r,n)};
}
function configureStrips(){
  $("speed").querySelector('[value="lap"]').textContent=word(14*(R.d+1))+" ticks/s";
  nav.approach=R.flyby.apertures.map(p=>p.join-p.wait);
  nav.bridge=R.flyby.apertures.map(p=>p.join);
}
// The aperture is hardware, including on programs that never request XX.
// The installed set is the union of actual couplers in a complete transit.
// Only the current shot's command words can light up a gate in blue.
const portEdges=new Set(direct.flyby.gates.links.flatMap(a=>a[2].flat()));
const portGold="#ffcd70";
function drawBridges(c,at,scale,callout=false){
  if(!lab)return [];
  const frame=R.flyby.gates.links.find(a=>a[0]===t);
  const active=frame?.[2].flat()||[];
  const pitch=2*(R.d+1),dark="#081827";
  const a=at(0,2),b=at(2,2),width=clamp(scale*.11,5,10);
  c.save();
  c.lineCap="butt";
  line(c,...a,...b,dark,width+3);
  line(c,...a,...b,"#72552e",width);
  line(c,...a,...b,"#172939",width-2);
  for(const k of portEdges){
    const x=k|1,y=2*k+1-x,live=active.includes(k);
    line(c,...at((x+.5)/pitch,1.93),...at((y+.5)/pitch,2.07),
      live?base[1]:"#dfb769",live?2.5:1);
  }
  // A bracket at each end spans the interface only. It stays on the
  // hardware as the patches, colored bank marks and decoder events move.
  const theta=Math.atan2(b[1]-a[1],b[0]-a[0]);
  for(const [i,q] of [a,b].entries()){
    c.save();
    c.translate(...q);c.rotate(theta);c.scale(i?-1:1,1);
    const half=width*.5+3;
    c.beginPath();
    c.moveTo(half,-half);c.lineTo(0,-half);c.lineTo(0,half);c.lineTo(half,half);
    for(const [color,w] of [[dark,5],[portGold,2.5]]){
      c.lineWidth=w;c.strokeStyle=color;c.stroke();
    }
    c.restore();
  }
  if(callout&&Math.abs(theta)<.48){
    // Lead around the row names, keeping the label clear of live data.
    const left=Math.max(7,Math.min(a[0],at(0,0)[0])-26);
    const y=Math.min(at(0,0)[1],at(2,0)[1])-35;
    const size=scale<42?10:12,w=size*7;
    c.lineJoin="round";
    c.beginPath();c.moveTo(...a);c.lineTo(left,a[1]);c.lineTo(left,y);c.lineTo(left+9,y);
    for(const [color,width] of [[dark,3.5],[portGold,1.5]]){
      c.lineWidth=width;c.strokeStyle=color;c.stroke();
    }
    box(c,left+8,y-10,w,20,4,"#352d22",portGold,1.3);
    text(c,"PORT 0–1",left+8+w/2,y+.5,portGold,size,"center",760);
  }
  c.restore();
  return active;
}
const slotPair=a=>siteName(a.a)+"–"+siteName(a.b);
const jointName=a=>(a.axis?"XX ":"ZZ ")+slotPair(a);
const group=i=>"FW".includes(siteName(i)[0])?0:1;
const clockOf=k=>R.timers.slice(0,k).reduce((a,b)=>a+b,0);
const deadline=()=>clockOf(R.timers.length);
function windowOf(c,k){
  const delay=clockOf(k);
  return {start:c.start+delay*2,stop:c.stop+delay,open:c.start+delay,close:c.stop+delay+(R.timers[k]||0)};
}
function blockName(step,i){
  if(!R.attempts)return "NARROW";
  if(R.requests)return feedback.blockName(step);
  const n=i%35;
  if(step.right.startsWith("FIX"))return "Consumer · parity phase";
  const attempt="A"+(1+Math.floor(i/35))+" · ";
  if(step.left==="PORT")return attempt+"PORT · Bell transfer";
  if(n>=2&&n<=31)return attempt+"T"+Math.floor(n/2)+" · "+step.left;
  return attempt+step.left;
}
function configureProgram(){
  const bar=$("tour");
  bar.replaceChildren();
  series=[];
  blocks=R.steps.length?R.steps.map((step,i)=>({...step,label:blockName(step,i)})):
    [{start:R.start,stop:R.stop+1,label:R.title}];
  $("block").replaceChildren(...blocks.map((s,i)=>option(i,(i+1)+" / "+blocks.length+"   "+s.label)));
  $("block").parentElement.hidden=!R.attempts;
  if(!R.attempts)$("block").parentElement.style.display="none";
  else $("block").parentElement.style.display="";
  feedback.configure();
  for(const [j,attempt] of (R.cultivation||R.pipeline?[]:R.attempts||[]).entries()){
    const line=document.createElement("div");
    line.className="trip";
    line.innerHTML='<b data-id="A'+(j+1)+'">Try '+(j+1)+'</b>';
    const start=R.requests?blocks.findIndex(b=>b.start===attempt.start):j*35;
    const rotations=R.decisions.filter(d=>d.kind==="T"&&d.t>attempt.start&&d.t<=blocks[start+33].stop);
    const check=R.decisions.find(d=>d.kind==="CHECK"&&d.t===blocks[start+34].start);
    if(R.requests)line.dataset.request=blocks[start].request;
    const cell=(lo,hi,name,d)=>{
      const first=blocks[start+lo], last=blocks[start+hi];
      const b=document.createElement("button");
      b.onclick=()=>go(first.start,1);
      line.append(b);
      series.push({b,first,last,name,d});
    };
    cell(0,1,"Init");
    for(let r=1;r<=15;r++)cell(r*2,r*2+1,"T"+r,rotations[r-1]);
    cell(32,33,"Check");
    cell(34,34,"Gate",check);
    if(attempt.accepted)cell(35,35,blocks[start+35].right==="TAKE"?"Take":"Dock",
      R.decisions.find(d=>d.kind==="DOCK"&&d.t>=blocks[start+35].start&&d.t<=blocks[start+35].stop));
    bar.append(line);
  }
  const clip=a=>unique(a.filter(n=>n>=R.start&&n<=R.stop));
  nav.block=clip(blocks.map(s=>s.start));
  nav.action=clip([...nav.merge,...nav.branch,...nav.block,...R.sources.map(s=>s.t-s.rounds),
      ...blocks.flatMap(b=>(b.layers||[]).filter(l=>l.ops[0][0]==="join").map(l=>l.stop)),
      ...(R.readers||[]).flatMap(s=>[s.t,s.t+s.rounds]),
      ...R.life.flatMap(p=>p.end==null?[p.birth]:[p.birth,p.end])]);
}
function updateProgram(){
  instruction=blocks[selectedBlock]?.start===t?selectedBlock:Math.max(0,blocks.findLastIndex(s=>s.start<=t));
  const curr=blocks[instruction];
  for(const {b,first,last,name,d} of series){
    const on=t>=first.start&&(t<last.stop||last===blocks.at(-1));
    const done=t>=last.stop;
    const known=d&&d.t<=t;
    const result=known&&d.kind==="CHECK"?(d.value?"retry":"pass"):"";
    const label=result?(d.value?"Retry":"Port"):name;
    const choice=known&&!result?(d.value?"S":"–"):"";
    const html=label+(choice?'<span class="choice">'+choice+'</span>':"");
    if(b.innerHTML!==html)b.innerHTML=html;
    b.setAttribute("aria-current",on?"step":"false");
    b.setAttribute("aria-label",first.label+(choice?d.value?", install S":", discard Y":""));
    b.classList.toggle("used",done);
    b.dataset.result=result;
    if(on)b.style.setProperty("--done",100*clamp((t-first.start)/(last.stop-first.start),0,1)+"%");
  }
  $("block").value=instruction;
  $("prevBlock").disabled=!instruction;
  $("nextBlock").disabled=instruction+1===blocks.length;
  $("extent").textContent=curr.start===curr.stop?"Frame update · 0 walking ticks":word(curr.start)+" – "+word(curr.stop-1)+"   ·   "+word(curr.stop-curr.start)+" ticks";
  if(R.requests){
    feedback.render(curr);
    return curr;
  }
  const n=instruction%35, isDock=curr.right?.startsWith("FIX");
  const gate=R.decisions.at(-1);
  const rotations=n>=2&&n<=31&&!isDock?Math.floor(n/2):0;
  const computer=isDock?(t<gate.t?"D4–D5 ZZ → Y+ launch":gate.value?"S → return CX":"Discard Y+ → return CX"):
    curr.right==="CX"?"Compute A⊕E":instruction>=35?"Hold A⊕E":"Store A…E";
  const action=rotations?"Rotation "+rotations+"/15 · "+R.rotations[rotations-1]:
    curr.left==="PORT"?"Bell transfer F0 → D5":curr.left==="REJECT"?"Discard F0":
    isDock?"New factory":curr.left;
  $("position").textContent=R.attempts?action+"    /    "+computer:R.title;
  return curr;
}
function phaseTitle(step){
  if(R.pipeline)return pipeline.title(step);
  if(R.cultivation&&t===R.sources[0].t)return "Cultivation accepted · F0 enters the walking decoder";
  if(R.cultivation&&step.block===47)return cultivation.title();
  if(R.requests&&t===R.stop)return R.readout?"Readout released after drain":"Final frame after drain";
  if(R.requests&&t===R.terminal)return R.readout?"Walking stops · terminal probe":"Walking stops · known frame updated";
  if(t>R.terminal)return "Final drain";
  const launch=R.sources.find(x=>x.t-x.rounds<=t&&t<x.t);
  const joins=R.contacts.filter(a=>a.start<=t&&t<a.stop);
  const port=step.left==="PORT";
  if(launch)return siteName(launch.i)+" · "+(launch.kind==="Y"?"Y+":"T")+" launch"+(launch.strike?" · Z on seed":"");
  if(joins.length){
    let title=joins.map(jointName).join("   /   ");
    if(port&&joins.some(a=>group(a.a)===0)){
      title=(joins.some(a=>siteName(a.a)==="F0")?"Bell projection":"Bell preparation")+"   ·   "+title;
    }
    return title;
  }
  const arrival=R.flyby.apertures.find(p=>p.join-p.wait<=t&&t<p.join);
  if(arrival)return "Align W5 and D5 · "+tickCount(arrival.join-t)+" left";
  const guard=splitGuard(step);
  if(guard){
    const left=guard.stop-t;
    return guard.label+" · "+left+" round"+(left===1?"":"s")+" left";
  }
  const out=R.life.filter(p=>p.end===t+1);
  if(out.length)return "Read "+out.map(p=>p.slot+" in "+p.read).join("  ·  ");
  const born=R.life.filter(p=>p.birth===t&&p.prep);
  if(born.length)return "Prepare "+born.map(p=>p.slot+" in "+p.prep).join("  ·  ");
  if(port){
    const last=R.contacts.find(a=>a.start>=step.start&&siteName(a.a)==="F0"&&siteName(a.b)==="W0");
    if(last){
      if(t<last.start)return t<step.start+last.stop-last.start?"Prepare the Bell path":"Split · hold Bell pairs";
      if(t<last.stop+(last.stop-last.start))return "Split · settle Bell projections";
      return t<R.life[last.a].end?"Prepare four Bell readouts":"T delivered to D5";
    }
  }
  if(step.left==="REJECT")return "Discard rejected resource";
  if(R.requests)return feedback.phase(step);
  if(step.right?.startsWith("FIX")&&t<R.decisions.at(-1).t)return "Consume T · pending S decision";
  if(!R.attempts)return R.kind==="probe"?"Delayed surgery geometry":R.title;
  return step.left+" · walking memory";
}

function guardEnd(a,step){
  // The flyby changes the open duration alone. The full split guard
  // remains in effect for a one-pitch XX as well as ordinary joints.
  return step.layers?.find(l=>l.start===a.start)?.stop??a.stop+2*(deadline()+1);
}
function splitGuard(step){
  const seams=R.contacts.filter(a=>step.start<=a.start&&a.stop<=t&&t<guardEnd(a,step));
  if(!seams.length)return null;
  const name=seams.length===1?jointName(seams[0]):seams.length+" seams";
  return {stop:guardEnd(seams[0],step),label:"Split "+name+" · guard"};
}

function band(){
  if(R.pipeline)return pipeline.drawBand();
  const [c,w,h]=canvas("band");
  const {start,stop:end}=blocks[instruction];
  const stop=end===start?(start===R.terminal?R.stop+1:blocks[instruction+1]?.stop||start+1):end;
  const dark=matchMedia("(prefers-color-scheme:dark)").matches;
  const ink=getComputedStyle(document.body).color;
  const left=w<480?36:79, width=w-left-4;
  const x=n=>left+width*(n-start)/(stop-start);
  bandLimits=[start,stop,left,width];
  const lane=y=>y?33:12;
  const fill=(a,b,i,col,label="",align=false)=>{
    const l=x(Math.max(a,start)),r=x(Math.min(b,stop));
    if(r<=l)return;
    const cy=lane(i);
    c.fillStyle=col;
    c.fillRect(l,cy-8,Math.max(1,r-l-1),16);
    if(label.length&&r-l>18){
      const txt=r-l>label.length*6.7+6?label:label.split(" ")[0];
      if(r-l>txt.length*6.7)text(c,txt,align?l+5:(l+r)/2,cy,"#102739",11,align?"left":"center",600);
    }
  };
  for(const i of [0,1]){
    const name=i&&!R.attempts?(w<480?"CA":"Decoder"):w<480?(i?"D":"F"):i?"Computer":"Factory";
    text(c,name,left-9,lane(i),ink,11,"right",600);
    fill(start,stop,i,dark?"#31495e":"#dfe8ed");
  }
  if(!R.attempts){
    for(const kind of ["hit","up","out","reject"])for(const n of nav[kind]||[]){
      c.fillStyle={hit:"#8cadc4",up:"#926ad1",out:"#18988c",reject:"#df4a74"}[kind];
      c.fillRect(x(n),kind==="hit"?32:25,2,kind==="hit"?6:15);
    }
  }
  for(const {join:b,wait} of R.flyby.apertures){
    const a=b-wait;
    if(a>=stop||b<=start)continue;
    const affected=new Set();
    for(const joint of R.contacts)if(joint.axis&&joint.start===b){
      affected.add(group(joint.a));affected.add(group(joint.b));
    }
    for(const i of affected)fill(a,b,i,"#93dfc3","Align");
  }
  if(blocks[instruction].block===47){
    const launch=stop-R.cultivation.gates.length/6;
    fill(start,launch,0,"#c5d7e7","Wait for F0 departure slot");
    fill(launch,stop,0,violet,"Cultivate");
    fill(start,stop,1,"#98d9cd","Walking memory");
  }
  const ops=new Map();
  for(const [i,p] of R.life.entries()){
    if(p.prep&&p.birth>=start&&p.birth<stop)fill(p.birth,p.birth+1,group(i),"#1c9e79");
    if(p.end>start&&p.end<=stop)fill(p.end-1,p.end,group(i),"#d05a7e");
  }
  for(const a of R.contacts){
    if(a.start>=stop||a.stop<=start)continue;
    for(const lane of new Set([group(a.a),group(a.b)])){
      const key=a.start*2+lane;
      if(!ops.has(key))ops.set(key,[]);
      ops.get(key).push(a);
    }
  }
  for(const [key,list] of ops){
    const a=list[0],col=list.some(b=>b.axis!==a.axis)?"#beb1f3":a.axis?"#86d4fa":"#f3c869";
    fill(a.start,a.stop,key%2,col,list.map(jointName).join(" + "));
    const end=guardEnd(a,blocks[instruction]);
    if(end>a.stop)fill(a.stop,end,key%2,"#bcd2dc","Guard");
  }
  for(const src of R.sources)fill(src.t-src.rounds,src.t,group(src.i),"#c197ef",src.kind);
  for(const reader of R.readers||[])fill(reader.t,reader.t+reader.rounds,group(reader.i),"#fa90ad","MY");
  for(const d of R.decisions)if(d.t>=start&&d.t<stop)line(c,x(d.t),1,x(d.t),h-1,"#199285",2);
  if(R.requests)feedback.band(c,x,start,stop);
  const at=x(clamp(t,start,stop));
  line(c,at,0,at,h,ink,2);dot(c,at,3,3,ink);
}
function slotForInspection(){
  if(R.requests&&R.path&&t>=R.path.hit&&t<=R.path.exit)return R.path.slot;
  // Keep the W5 demonstration in view during the injection and the delayed read.
  if(R.burst&&t>=R.burst.t-2&&t<=R.focus+clockOf(R.timers.length-1)+4)return R.burst.slot;
  // Prefer upper registers and in-flight charge paths, then recent
  // promotions. Never select a later hit to explain the present.
  let slot="",score=-1;
  for(let ago=0;ago<=54;ago++){
    const row=rows.get(t-ago);
    if(!row)continue;
    const priority=(s,id)=>{
      if(s>score){score=s;slot=mslot(id)}
    };
    for(const [k,b,kind,src,dst] of row[0]){
      if(!ago&&b>pass)continue;
      const up=kind==="up";
      const value=(!ago?100:0)+(k+(up?1:0))*18+(up?12:0)-ago*.55;
      priority(value,Math.max(src,dst));
    }
    if(!ago)for(const [k,b,ids] of row[1])if(b===pass)for(let j=0;j<ids.length;j+=3)
      priority(100+18*k+(ids[j+1]===0?3:-25),ids[j]);
    if(score>=100)break;
  }
  if(slot)return slot;
  const joint=R.contacts.find(a=>a.start<=t&&t<a.stop);
  return joint?siteName(joint.a):R.requests?feedback.focus():"F0";
}
function focusContact(slot){
  return R.contacts.find(a=>a.start<=t&&t<a.stop+deadline()&&
    (slot===siteName(a.a)||slot===siteName(a.b)));
}
function pickBlock(i){return go(blocks[i].start,1,false,i)}
$("block").onchange=e=>pickBlock(+e.target.value);
$("prevBlock").onclick=()=>pickBlock(instruction-1);
$("nextBlock").onclick=()=>pickBlock(instruction+1);
$("expand").onclick=()=>{
  enlarged=$("joined").classList.toggle("enlarged");
  $("expand").setAttribute("aria-pressed",String(enlarged));
  $("expand").textContent=enlarged?"Show history":"Enlarge tape";
  redraw();
};
$("span").onchange=()=>{timeOrigin=null;go(t)};
function jump(e){
  const [start,stop,left,width]=scrubBand||bandLimits;
  const n=clamp((e.offsetX-left)/width,0,1);
  go(Math.min(stop-1,start+Math.floor(n*(stop-start))),1);
}
$("band").onpointerdown=e=>{
  scrubBand=bandLimits;
  $("band").setPointerCapture(e.pointerId);
  jump(e);
};
$("band").onpointermove=e=>{if(e.buttons&1)jump(e)};
$("band").onlostpointercapture=()=>{scrubBand=null};
