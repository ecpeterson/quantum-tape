const rate=p=>p?Number(p.toPrecision(4)).toString():"0";

function systemSelection(keep){
  begin=0;
  end=r.elapsed-1;
  follow.faults=[];
  follow.byTick=new Map();
  r.tracks.forEach((track,q)=>{
    for(const e of track) for(const {raw,swap} of visitFaults(e)){
      const register=raw.split(":")[0], target=e.parallel?.[register]??e;
      const info=describeSite(r,target,raw,swap);
      // Changed decoded commands and switch decisions are consequences,
      // not additional independent location faults.
      if(info.kind!=="control") follow.faults.push({q,e,raw:swap?swapAddress(swap):raw,swap,target,info});
    }
  });
  follow.faults.sort((a,b)=>a.e.tick-b.e.tick||a.q-b.q);
  follow.faults.forEach((item,i)=>{
    const t=item.e.tick;
    item.id=i;
    if(!follow.byTick.has(t)) follow.byTick.set(t,[]);
    follow.byTick.get(t).push(item);
  });
  $("fault").disabled=!follow.faults.length;
  $("slot").replaceChildren(...r.tracks.map((_,i)=>new Option("q"+i,i)));
  $("groupLabel").hidden=r.lanes<=7;
  $("laneGroup").replaceChildren(...sequence(Math.ceil(r.lanes/7)).map(i=>new Option(`${7*i}–${7*i+6}`,i)));
  const stats=r.stats;
  const transport=r.swap_p==null?"":" · SWAP p = "+rate(r.swap_p);
  const swaps=r.swap_p==null?"":" ("+fmt(stats.swap_faults)+" on "+fmt(stats.quantum_swaps)+" SWAPs carrying qubits)";
  $("description").textContent=`${r.levels?"Steane L"+r.levels+" · "+fmt(r.lanes)+" lanes per block":"Bare qubits"}   ·   ${r.broadcast?"Fast wires":"Local relays"}   ·   ${fmt(follow.faults.length)} ring faults   ·   Gate p = ${rate(r.physical_p)}   ·   Logic p = ${rate(r.logic_p)}${transport}`;
  $("note").textContent=`${fmt(stats.recoveries)} recoveries · ${fmt(stats.quantum_faults)} quantum output faults${swaps} · ${fmt(stats.logic_faults)} measurement and decoder faults · ${fmt(stats.classical_faults)} separate control and readout circuit faults · ${r.errors.wire_flips} external wire flips`;
  if(keep) return time;
  scope.peer=false;
  follow.group=0;
  follow.q=follow.faults[0]?.q??0;
  return follow.faults[0]?.e.tick??r.tracks[0].find(e=>e.op!=="I"&&e.tick>=r.width)?.tick??0;
}

function loadRecovery(t,{hit,slot,group,step,register}={}){
  hit??=faultTrail.ringHit(r,t);
  const preferred=faultTrail.preferred(r,t);
  if(slot==null&&preferred){
    slot=preferred.q;
    register=preferred.name;
  }
  const sameSlot=slot==null && !hit && scope.peer && scope.tick+1===t;
  if(sameSlot) register=scope.target.register;
  if(slot!=null) follow.q=slot;
  if(hit) follow.q=hit.q;
  if(!visit(follow.q,t)) follow.q=t%r.width;
  // At the final drain the live suffix begins at t - ticks + 1.
  if(!visit(follow.q,t)) follow.q=t-r.ticks+1;
  const e=visit(follow.q,t);
  const selected=e.parallel?.[register]??e;
  const target=hit?.target??selected;
  if(group!=null) follow.group=group;
  else if(hit) follow.group=hit.info.group;
  else if(!r.levels||follow.group>=r.lanes/7) follow.group=0;
  $("slot").value=follow.q;
  $("laneGroup").value=follow.group;
  Object.assign(scope,{tick:t,hit,peer:target!==e,target,visit:e,steps:[],jumps:[],at:0,hitAt:-1});
  if(!target.recovery?.length) return;
  Object.assign(scope,extraction(recordings.microscope,r,target,follow.group));
  if(hit) scope.hitAt=faultStep(hit.info,scope.steps);
  const found=step?scope.steps.findIndex(s=>s.stage===step.stage&&s.k===step.k&&s.i===step.i&&
    s.row===step.row&&s.level===step.level&&!!s.preFault===!!step.preFault):-1;
  // On fault-free visits, show the physical result of this clock tick.
  scope.at=found>=0?found:hit?scope.hitAt:scope.steps.length-1;
}

function ringSequence(){
  // Keep the clock-wide fault strip independent of the monitored qubit.
  const hits=follow.faults;
  const windowSize=28;
  const i=hits.findIndex(f=>f.e.tick>=time);
  const first=Math.min(Math.max(0,hits.length-windowSize),Math.max(0,(scope.hit?.id??(i<0?hits.length:i))-5));
  const items=hits.slice(first,first+windowSize);
  $("sequence").innerHTML=`<div class="seqHead"><h3>Ring faults · ${fmt(hits.length)}</h3><span>${hits.length?"Select a location to inspect its circuit":"No ring locations failed in this sample"}</span></div>
    <div class="strip">`+items.map(f=>`<button class="${f===scope.hit?'active':''}" data-hit="${f.id}" title="${xml(f.raw)}"><small>t ${f.e.tick}</small>${xml(f.info.register)} · ${xml(f.info.title)}</button>`).join("")+"</div>";
  const active=$("sequence").querySelector?.(".active");
  if(active) active.parentElement.scrollLeft=Math.max(0,active.offsetLeft-active.parentElement.offsetLeft-80);
}

function summaryFrame(e){
  // Show the prior and outgoing masks even when the physical timeline
  // is paused in the middle of the tick. These masks are diagnostic.
  let rows="";
  for(const [key,title] of [["before","In"],["correction","Repair"],["after","Out"]]){
    const cells=sequence(Math.min(r.lanes,7)).map(i=>{
      const v=symbolAt(e[key],follow.group*7+i);
      const cls=v==="·"?"":key==="correction"?"fixed":"err";
      return `<b class="${cls}">${v}</b>`;
    });
    rows+=`<div class="maskRow"><span>${title}</span>${cells.join("")}</div>`;
  }
  return `<div class="masks" title="Pauli masks in physical lane order">${rows}</div>`;
}

function unifiedInspector(){
  const {hit,target:e,visit:owner,peer,at,hitAt}=scope;
  const step=scope.steps[at], q=follow.q;
  const role=peer?"Spare path":q>=r.n?"Workspace":"Program data";
  const fault=hit?.info;
  const offPath=fault&&fault.register!==e.register;
  let top=`<div class="ringHead"><h3>Tick ${time} · q${q} · Station ${e.station}</h3>`;
  if(fault){
    const detail=offPath?`The fault is on ${xml(fault.register)}. The lanes below follow ${xml(e.register)}.`:
      peer?"This register is on a spare path. The payload follows "+xml(owner.register)+".":
      !fault.direct?"This location precedes the recovery shown here.":"";
    const label=scope.at===hitAt&&fault.group===follow.group?(fault.direct?"At fault":"At entry"):"Go to fault";
    top+=`<div class="location"><div class="seqHead"><h3>Fault ${hit.id+1} / ${follow.faults.length}</h3>
      <button data-hit="${hit.id}">${label} ↗</button></div>
      <h2>${xml(fault.title)}</h2><p>${xml(fault.detail)}</p>
      <code>${xml(hit.raw)}</code>${detail?"<p>"+detail+"</p>":""}</div>`;
  }else{
    top+=`<h2>${owner.lost?"Missed return":e.op==="I"?(e.path==="mem"?"Memory shift":"On the "+e.path+" path"):e.op+" tile"}</h2>
          <p>${owner.lost?"A missing return pulse discarded this payload.":xml(pulseText(e))}</p>`;
  }
  if(owner.faults.some(f=>!f.includes(":"))) top+='<p class="danger">'+owner.faults.filter(f=>!f.includes(":")).map(xml).join(" · ")+"</p>";
  const peers=Object.values(owner.parallel??{});
  if(peers.length) top+='<div class="simultaneous">'+[owner,...peers].map(block=>
    `<button data-reg="${block.register}" class="${block===e?'chosen':''}">${block.register} · ${block===owner?"payload":"spare"}</button>`).join("")+"</div>";
  top+=line(role,`${xml(e.register)} · ${xml(owner.source)}`)+summaryFrame(e)+
       line("Residual frame",residualText(e));
  const next=visit(q,time+1);
  if(laneBits(e.after)&&next&&(!peer||next.parallel?.[e.register])){
    top+=`<button class="carry" data-carry>Follow ${peer?e.register:"q"+q} to station ${next.station} →</button>`;
  }
  top+="</div>";
  if(step) top+='<div class="liveGate">'+physicalInspector(step)+'</div>';
  const [a,b,z]=owner.bloch;
  return top+block("Payload after this tick",line("P(1)",percentage((1-z)/2))+
    line("⟨X⟩, ⟨Y⟩",`${a.toFixed(3)}, ${b.toFixed(3)}`)+
    (r.reads.length?allBits(r.reads.map((i,j)=>i+1<=time?r.output[j]:"·")):""));
}

function showRecovery(){
  if(atlas.visible())atlas.paint();
  $("inspector").innerHTML=atlas.inspector()||unifiedInspector();
}

function seekRecovery(i){
  pause();
  scope.at=Math.max(0,Math.min(i,scope.steps.length-1));
  showRecovery();
}

function chooseFault(hit){
  if(!hit)return;
  faultTrail.selectRing(r,hit.e.tick,hit);
  seek(hit.e.tick,null,{hit});
}
function jumpFault(){
  const next=scope.hit?follow.faults[scope.hit.id+1]:follow.faults.find(f=>f.e.tick>=time);
  chooseFault(next??follow.faults[0]);
}
function switchSlot(q,t){
  if(!r.tracks[q]?.length)return;
  faultTrail.clear();
  seek(Math.min(q+r.ticks-1,Math.max(q,t)),null,{slot:q});
}
function chooseRegister(reg){
  faultTrail.clear();
  seek(time,null,{slot:follow.q,register:reg});
}

function followResidual(){
  // Keep the same data even if a different slot fails at the next tick.
  const register=scope.peer?scope.target.register:undefined;
  seek(time+1,null,{slot:follow.q,register,group:follow.group});
  if(scope.steps.length) seekRecovery(0);
}

