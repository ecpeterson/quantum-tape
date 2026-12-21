// One encoded-device workspace. Both layouts run on the tape tick clock.
const $=id=>document.getElementById(id);
const recordings=JSON.parse($("data").textContent);
recordings.systems??={};
recordings.grids??={};
let mode,r,time=0,begin=0,end=0,running=false,timer,entries=[];
const saved={systems:0,grids:0},lastTick=new WeakMap();
const group=()=>mode==="grid"?"grids":"systems";
const heading=(tagline,title,caption)=>`<div><h3>${tagline}</h3><h2>${title}</h2><p>${caption}</p></div>`;
const line=(name,value)=>`<div class="line"><span>${name}</span><b>${value}</b></div>`;
const block=(title,body)=>`<div class="block"><h3>${title}</h3>${body}</div>`;
const percentage=p=>(100*p).toFixed(1)+"%";
const allBits=(bits,empty="·")=>`<div class="bitrow">${[...bits].slice(0,24).map(b=>`<span class="${b===empty?"empty":""}">${b}</span>`).join("")}${bits.length>24?"…":""}</div>`;

// §2.3.2 and §5.1.5. Show the actual protected window and output.
// Internal faults can make this differ from a vote on the received bits.
function metronomeInfo(run,t){
  const window=run.signals?.["clock.window"];
  if(!window)return "";
  const bits=window.map(s=>Number(s[t])),expected=Number(t%16===0);
  const word=bits.map((bit,i)=>
    `<span class="${bit!==expected?"flip":bit?"on":""}" title="Tick ${t+16*i} · expected ${expected}">${bit}</span>`
  ).join("");
  const mark=Number(run.inbound.pulses[t]);
  return block("Metronome · frame alignment",
    "<p>The host marks the start of each 16-tick program word with a 1 on a separate wire. The chip checks the same position in 16 consecutive frames. Nine or more ones mark a start. A tie gives zero.</p>"+
    line("Samples, stride 16",t+" … "+(t+240))+
    '<div class="clockWord" aria-label="Metronome samples">'+word+'</div>'+
    (bits.some(b=>b!==expected)?'<p>Orange marks samples that disagree with the expected '+expected+'.</p>':"")+
    line("Ones",bits.reduce((a,b)=>a+b,0)+" / 16")+
    line("Protected output",mark?"1 · accept window":"0 · ignore window")+
    '<p>The extra 240 input ticks supply lookahead. The physical clock keeps running at a fixed rate.</p>');
}

function makeSequence(){
  if(mode==="system"){
    entries=r.tracks[follow.q].filter(e=>e.op!=="I").map(e=>[e.tick,e.op]);
    $("jump").disabled=!entries.length;
    const mark=(t,cls)=>`<i class="${cls}" style="left:${100*t/Math.max(end,1)}%"></i>`;
    $("marks").innerHTML=entries.map(([t])=>mark(t,"")).join("")+
      [...follow.byTick.keys()].map(t=>mark(t,"fault")).join("");
    ringSequence();
    return;
  }
  entries=r.events.map(e=>[e.tick,e.kind==="gate"?e.op+" "+e.slots.join(" "):e.kind]);
  $("sequence").innerHTML='<div class="seqHead"><h3>Grid events</h3><span>Use ← and → to step one tick</span></div><div class="strip" id="strip"></div>';
  $("marks").innerHTML=entries.filter((_,i)=>i%Math.ceil(entries.length/800)===0)
    .map(([t])=>`<i style="left:${100*t/Math.max(1,end)}%"></i>`).join("");
}

function updateSequence(){
  const k=entries.findLastIndex(([i])=>i<=time);
  const start=Math.max(0,Math.min(entries.length-45,k-22));
  const strip=$("strip");
  if(strip.dataset.start!==String(start)){
    strip.dataset.start=start;
    strip.innerHTML=entries.slice(start,start+45).map(([i,name],index)=>
      `<button data-t="${i}" data-index="${index+start}"><small>${i}</small>${name}</button>`).join("");
  }
  for(const b of strip.children){
    const selected=Number(b.dataset.index)===k;
    b.classList.toggle("active",selected);
    if(selected&&(b.offsetLeft-strip.offsetLeft<strip.scrollLeft||
       b.offsetLeft+b.offsetWidth-strip.offsetLeft>strip.scrollLeft+strip.clientWidth))
      strip.scrollLeft=b.offsetLeft-strip.offsetLeft-strip.clientWidth/3;
  }
}

function draw(value,options={}){
  time=Math.max(0,Math.min(end,value));
  lastTick.set(r,time);
  $("position").textContent="Tick "+time+" / "+end;
  $("slider").value=time;
  $("next").disabled=time===end;
  $("back").disabled=!time;
  if(mode==="system"){
    loadRecovery(time,atlas.compiled()?ribbon.prepare(r,time,options):options);
    showRecovery();
    makeSequence();
  }else{
    gridPhysical.draw(r,gridRun.index(time),time,running);
    compareStationCounts(...gridPhysical.widths(),r.broadcast);
    updateSequence();
  }
  programView.draw(r,time,mode);
  instructionView.draw(r,time,mode);
  faultTrail.status(r,time);
  if(time===end)pause();
}

function selectView(next,reselect=false){
  pause();
  if(!reselect){live.cancel();gridRun.cancel()}
  faultTrail.clear();
  mode=next;
  const system=mode==="system";
  $("systemTools").hidden=!system;
  $("details").hidden=system;
  $("jump").disabled=false;
  $("gridLens").setAttribute("aria-pressed",!system);
  delete $("details").dataset.widths;
  const data=recordings[group()],names=Object.keys(data);
  $("example").replaceChildren(...names.map(n=>new Option(n,n)));
  $("example").selectedIndex=saved[group()];
  r=data[names[saved[group()]]];
  live.setup(system?r:null);
  gridRun.setup(system?null:r);
  atlas.attach(system?r:null);
  $("title").textContent="Encoded device";
  $("description").textContent=system?"":"§6 · "+r.side+" × "+r.side+" cells · "+r.slots+" slots per tape · "+
    (r.levels?"Steane L"+r.levels+" · "+fmt(r.lanes)+" lanes per block":"Bare qubits");
  $("seed").textContent="Seed "+r.seed;
  const options={};
  let start;
  if(system){
    start=systemSelection(false);
    if(!lastTick.has(r)&&follow.faults.length&&!comparisonView.paired(r)){
      options.hit=follow.faults[0];
      faultTrail.selectRing(r,start,options.hit);
    }
  }else{
    $("reference").textContent="§6 · Cell addressing ↗";
    $("reference").href="https://arxiv.org/pdf/2611.23919#page=60";
    start=gridRun.initial(r);
    makeSequence();
  }
  $("slider").max=end;
  comparisonView.show(r);
  if(comparisonView.paired(r))start=comparisonView.initial(r);
  draw(lastTick.get(r)??start,options);
}

function pause(){
  running=false;
  clearTimeout(timer);
  $("play").textContent="▶";
  $("play").setAttribute("aria-label","Play");
}
function play(){
  if(running)return pause();
  running=true;
  if(time===end)draw(0);
  $("play").textContent="Ⅱ";
  $("play").setAttribute("aria-label","Pause");
  const step=()=>{
    if(!running)return;
    timer=setTimeout(()=>{draw(time+1);step()},310/parseFloat($("speed").value));
  };
  step();
}
function seek(t,issue=null,options={}){pause();draw(t,options)}
$("slider").oninput=e=>seek(Number(e.target.value));
$("play").onclick=play;
$("back").onclick=()=>seek(time-1);
$("next").onclick=()=>seek(time+1);
$("jump").onclick=()=>{
  const points=entries.filter(([i])=>mode!=="grid"||r.events[gridRun.index(i)]?.kind==="gate");
  const dest=points.find(([i])=>i>time)?.[0]??points[0]?.[0]??0;
  if(mode==="system")switchSlot(follow.q,dest);
  else seek(dest);
};
$("slot").onchange=e=>switchSlot(Number(e.target.value),time);
$("laneGroup").onchange=e=>{
  faultTrail.clear();
  seek(time,null,{slot:follow.q,register:scope.target.register,group:Number(e.target.value)});
};
$("fault").onclick=jumpFault;
$("sequence").onclick=e=>{
  const b=e.target.closest("button");
  if(!b)return;
  if(b.dataset.hit!=null){
    chooseFault(follow.faults[Number(b.dataset.hit)]);
    if(atlas.compiled())atlas.centre("gate");
  }else seek(Number(b.dataset.t));
};
$("example").onchange=e=>{
  const i=e.target.selectedIndex;
  if(comparisonView.paired(Object.values(recordings[group()])[i]))return comparisonView.open(mode);
  saved[group()]=i;selectView(mode,true);
};
$("inspector").onclick=e=>{
  if(mode==="grid")return;
  const b=e.target.closest("button");
  if(!b)return;
  if(atlas.compiled())return ribbon.follow(b.dataset);
  if(b.dataset.carry!=null)followResidual();
  else if(b.dataset.reg!=null)chooseRegister(b.dataset.reg);
  else if(b.dataset.hit!=null)chooseFault(follow.faults[Number(b.dataset.hit)]);
};
$("simulate").onsubmit=live.submit;
$("simCancel").onclick=live.cancel;
$("gridLens").hidden=!Object.keys(recordings.grids).length;
$("gridLens").onclick=()=>{
  if(mode==="grid")return;
  if(comparisonView.paired(r))return comparisonView.open("grid");
  selectView("grid");
};
for(const b of document.querySelectorAll("[data-lens]")){
  b.hidden=!Object.keys(recordings.systems).length;
  b.onclick=()=>{
    if(mode==="grid"&&comparisonView.paired(r))return comparisonView.open("system",b.dataset.lens);
    if(mode!=="system")selectView("system");
    atlas.select(b.dataset.lens);
  };
}
document.addEventListener("keydown",e=>{
  if(e.target.tagName==="SELECT"||e.target.type==="number"||e.target.tagName==="TEXTAREA"||
    e.ctrlKey||e.metaKey||e.altKey)return;
  const dir=e.key==="ArrowRight"?1:e.key==="ArrowLeft"?-1:0;
  if(dir&&e.shiftKey&&mode==="grid")gridPhysical.step(dir);
  else if(dir&&e.shiftKey&&atlas.compiled())ribbon.step(dir);
  else if(dir)seek(time+dir);
  else if(e.key===" "&&e.target.tagName!=="BUTTON")play();
  else return;
  e.preventDefault();
});

const initialView=typeof location!=="undefined"?location.hash.slice(1):"";
comparisonView.install();
if(initialView==="compare"&&recordings.match){
  comparisonView.open("grid");
}else if((!$("gridLens").hidden&&["grid","grid1d"].includes(initialView))||(!Object.keys(recordings.systems).length&&!$("gridLens").hidden)){
  selectView("grid");
}else if(Object.keys(recordings.systems).length){
  selectView("system");
  if(["ribbon","device1d"].includes(initialView))atlas.select("device1d");
}else{
  $("title").textContent="No encoded circuits";
  $("description").textContent="Export a circuit to inspect its execution.";
  $("instrument").hidden=$("example").hidden=$("deviceBar").hidden=true;
}
