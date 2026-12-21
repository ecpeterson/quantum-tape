// §6.6.1, Compilation A. The same CS primitive can be requested by the
// source program or hidden inside a routing SWAP. Keep the compiler's
// planned wire assignment separate from the sampled hardware events.
const gridSteps=(()=>{
  const paths=new WeakMap();
  const length=s=>s.end-s.start;
  function steps(run,g){
    if(paths.has(g))return paths.get(g);
    const place=new Map();
    const occupant=q=>place.get(q)??q;
    function exchange(a,b){
      const left=occupant(a),right=occupant(b);
      place.set(a,right);place.set(b,left);
    }
    const result=run.source_steps[g.i].map(s=>{
      const homes=sequence(run.slots).map(occupant);
      const [a,b]=s.slots;
      let name;
      if(s.cell){
        const [x,y]=s.cell,base=(x+y*run.side)*run.slots;
        name=s.kind==="fetch"?"Fetch":"Return";
        for(const slot of s.slots)exchange(slot,base+slot);
      }else if(s.kind==="apply"){
        name="Apply "+g.op;
      }else{
        name=(s.kind==="undo"?"Undo ":"Swap ")+a+" ↔ "+b;
        exchange(a,b);
      }
      return {...s,name,homes,after:sequence(run.slots).map(occupant)};
    });
    paths.set(g,result);
    return result;
  }
  function at(run,t,g,events){
    if(!g||!run.source_steps?.[g.i])return;
    const all=steps(run,g),step=all.find(s=>s.start<=t&&t<s.end);
    if(!step)return;
    // A comparison with the intended move is useful even if the noisy
    // control plane suppresses it, redirects it or skips an address.
    const traffic=[];
    if(step.cell)for(let i=step.start;i<step.end;i++){
      const e=events.get(i);
      if(e)traffic.push(e);
    }
    // Several slots can be in flight. A correction selects the exchange
    // one rotation ago, even if another transfer started in between.
    const prior=events.get(t)?.kind==="fixup"?events.get(t-run.slots):
      traffic.findLast(e=>e.kind==="exchange"&&e.tick<=t);
    const pending=prior&&t<=prior.tick+run.slots?prior:null;
    const route=pending??traffic.find(e=>e.kind==="address");
    const labels=step.homes.slice();
    const arriving=new Set();
    for(const slot of step.slots)if(step.cell){
      const e=traffic.find(b=>b.kind==="exchange"&&b.slot===slot);
      if(!e||e.tick>t)continue;
      labels[slot]=step.after[slot];
      if(t<e.tick+run.slots)arriving.add(slot);
    }
    return {g,all,step,traffic,route,pending,labels,arriving};
  }
  function jump(t,label,active=false){
    return `<button data-step-tick="${t}" aria-current="${active}">${label} · t ${t}</button>`;
  }
  function movement(t,s){
    const {step,traffic,pending}=s;
    const e=pending??traffic.find(e=>e.kind==="exchange");
    const bits=traffic.find(e=>e.kind==="address");
    const slot=e?.slot??step.slots[0];
    const buttons=traffic.filter(e=>["address","exchange","fixup"].includes(e.kind)).map(e=>
      jump(e.tick,({address:"Address",exchange:"Bell",fixup:"Correct"})[e.kind],t===e.tick)).join("");
    let text;
    if(!e){
      text="No recorded exchange in this interval. Inspect the received address and control faults.";
    }else if(!pending){
      const fetch=step.kind==="fetch";
      const names=step.slots.map(i=>"q"+(fetch?step.after[i]:step.homes[i])).join(" and ");
      const slots=(step.slots.length>1?"slots ":"slot ")+step.slots.join(" and ");
      text=`Load ${bits?.bits??"the address"} for (${e.cell}). Exchange ${slots} to bring ${names} ${fetch?"to the primary":"back home"}.`;
    }else{
      const fetch=step.kind==="fetch",dir=fetch?"primary":"remote";
      const parity=(basis,k)=>e["to_"+dir].map(m=>m[basis]).join(" ⊕ ")+" = "+e[dir+"_fix"][k];
      const count=e.path.length-1;
      text=`${count} Bell ${count===1?"pair":"pairs"} each way. ${fetch?"Primary":"Remote"} slot ${slot} gets X from ZZ (${parity("zz",0)}) and Z from XX (${parity("xx",1)}).`;
    }
    return {buttons,text};
  }
  function local(r,t,s,events){
    const {step,g}=s;
    const [a,b]=step.slots,here=events.get(t);
    if(step.kind==="apply"){
      const inputs=step.slots.map(i=>"q"+step.homes[i]+" in slot "+i).join(", ");
      const direct=g.first===g.last;
      const missed=direct&&events.get(g.first)?.op!==g.op;
      const wait=length(step)-r.slots;
      const turn=wait>0?`${wait} alignment ${wait===1?"tick":"ticks"} + one ${r.slots}-tick turn.`:
        `The primary tape takes ${r.slots} ticks to make one turn.`;
      const text=missed?`Expected ${g.op} at tick ${g.first} on ${inputs}. Received ${events.get(g.first)?.op??"no matching gate"}.`:direct?
        `${g.op} acts at tick ${g.first} on ${inputs}. ${turn}`:
        `${g.op} on ${inputs} uses gates from tick ${g.first} through ${g.last}.`;
      return {text,buttons:jump(g.first,direct?g.op:"First gate",t===g.first)};
    }
    const amount=Math.floor(length(step)/r.slots);
    const rotation=amount-Math.floor((step.end-1-t)/r.slots);
    const now=here?.kind==="gate"?here.op+" for SWAP":"Tape turns";
    const text=`${now} · q${step.homes[a]} ↔ q${step.homes[b]}. One logical SWAP uses 3 CNOTs, each H, CS, CS, H. Each gate takes a ${r.slots}-tick turn.`;
    const detail=rotation>0?"Turn "+rotation+" / "+amount:"Align tape";
    return {text,buttons:"<strong>"+detail+"</strong>"};
  }

  // Pair i straddles a link. Measurement i consumes the incoming
  // half and the near half of that pair. Its far half feeds i+1.
  function chain(e,dir,source){
    const incoming=dir==="primary",reports=e["to_"+dir],h=reports.length;
    const cell="("+e.cell+")",title=incoming?cell+" → Primary":"Primary → "+cell;
    const [X,Z]=e[dir+"_fix"],blue="#3564b3";
    const x=i=>30+i*43,y=43,w=x(2*h)+35;
    let art="";
    for(const [i,m] of reports.entries()){
      const id=i+1+(incoming?0:h),a=x(2*i),b=a+43;
      art+=path(`M${b} ${y} q21.5 -40 43 0`,blue,1.7)+txt(b+21,11,"B"+id,blue,12,650);
      art+=`<g data-step-tick="${e.tick}" data-dir="${dir}" data-hop="${i}" role="button" tabindex="0"
        aria-label="Inspect M${id} at (${m.cell})"><title>M${id} at (${m.cell}) · open ZZ readout</title>`+
        box(a-18,55,79,48,5,"transparent")+
        path(`M${a} ${y} q21.5 40 43 0`,aqua,1.7)+txt(a+21,74,"M"+id,aqua,12,650)+
        txt(a+21,92,"ZZ "+m.zz+"  XX "+m.xx,ink,11,560)+"</g>";
    }
    for(let i=0;i<=2*h;i++){
      const end=i===2*h,port=!i||end,c=end?purple:!i?ink:blue;
      art+=dot(x(i),y,port?14:10,port?c:"#eef4ff",c,1.25)+
        txt(x(i),y,!i?"In":end?"Out":i%2?"a":"b",port?white:blue,11,650);
    }
    art+=txt(x(2*h),74,"X "+X,purple,12,650)+txt(x(2*h),92,"Z "+Z,purple,12,650);
    return `<div><strong>${title} · slot ${e.slot}${source}</strong><div class="chainScroll">
      <svg xmlns="http://www.w3.org/2000/svg" role="group" aria-label="Bell chain from ${title}"
        width="${w}" height="104" viewBox="0 0 ${w} 104">${art}</svg></div></div>`;
  }
  function explain(run,t,e,s,warning){
    const fix=e.tick+run.slots;
    const step=s.all.find(a=>a.start<=e.tick&&e.tick<a.end);
    const source=ids=>!step?.cell||warning?"":ids[e.slot]<run.n?" · q"+ids[e.slot]:" · spare";
    return `<section class="bellHelp">
      <div><b>Two simultaneous transfers</b> ${jump(e.tick,"Bell measurements",t===e.tick)}
        ${jump(fix,"Apply corrections",t===fix)}</div>
      <p>Each blue B prepares two entangled halves, a and b, in neighboring cells.
        Each green M measures two qubits in the same cell. The first consumes the input and a.
        The others pair the incoming b with the next a. Only the last b survives in each direction.</p>
      <div class="bellChains">${chain(e,"primary",source(step?.after))}${chain(e,"remote",source(step?.homes))}</div>
      <p>Select an M to inspect its readout. Odd ZZ parity calls for X, odd XX parity for Z.
        Both receivers apply these bits when slot ${e.slot} comes around again, ${run.slots} ticks later.</p></section>`;
  }
  function exchangeFor(s,events){
    if(s.pending)return s.pending;
    // During a local SWAP, keep the most recent fetch available.
    const prior=s.all.filter(step=>step.cell&&step.start<=s.step.start);
    const step=prior.at(-1)??s.all.find(step=>step.cell);
    if(step)for(let t=step.start;t<step.end;t++){
      const e=events.get(t);
      if(e?.kind==="exchange")return e;
    }
  }
  function panel(run,t,state,plan,expanded){
    const s=state.schedule;
    if(!s){
      if(t>=run.setup_ticks)return "";
      return `<section class="journey"><div><b>Initialization · ${run.setup_ticks} ticks</b>
        <span>Fetch each occupied row, reset its qubits to |1⟩ and return it.</span>
        ${run.setup_ticks<run.ticks?jump(run.setup_ticks,"First instruction"):""}</div></section>`;
    }
    const {g,all,step}=s;
    const {text,buttons}=step.cell?movement(t,s):local(run,t,s,plan.events);
    const costs={teleport:0,route:0,apply:0};
    const stages=all.map(part=>{
      const kind=part.cell?"teleport":part.kind==="apply"?"apply":"route";
      const active=part===step,n=length(part);
      costs[kind]+=n;
      const when=kind==="apply"?g.first:part.start;
      const progress=active?100*(t+1-part.start)/n:part.end<=t?100:0;
      return `<button class="${kind}" data-step-tick="${when}" aria-current="${active}" style="--progress:${progress}%">
        <b>${part.name}</b><span>t ${part.start}–${part.end-1} · ${n} ticks</span></button>`;
    });
    const split=Object.entries(costs).filter(([k,v])=>v).map(([k,v])=>v+" "+({teleport:"teleportation",route:"local routing",apply:"gate"}[k])).join(" + ");
    const warning=run.errors?.command_errors||run.errors?.address_errors||run.errors?.skipped;
    const exchange=exchangeFor(s,plan.events);
    const toggle=exchange?`<button data-bell-help aria-expanded="${expanded}">${expanded?"Hide Bell chains":"How teleportation works"}</button>`:"";
    return `<section class="journey" aria-label="Compiled instruction">
      <div class="journeyHead"><b>${xml(g.label)} · ${g.end-g.start} ticks</b><span>${split}</span>
        <small>${warning?"Planned timing · check noisy controls":"Select a stage to jump"}</small>${toggle}</div>
      <div class="journeySteps">${stages.join("")}</div>
      <div class="journeyDetail"><span>${xml(text)}</span><div>${buttons}</div></div>
      ${expanded&&exchange?explain(run,t,exchange,s,warning):""}</section>`;
  }

  // Show the wire assignment at a completed logical move, not individual
  // states in the middle of an entangling SWAP decomposition.
  function tape(r,t,s){
    const {step,labels,arriving}=s;
    const picked=new Set(step.slots),moving=!step.cell&&step.kind!=="apply";
    const ids=sequence(r.slots);
    // For wide user tapes, keep the active slots and a few neighbors.
    const shown=r.slots<=5?ids:ids.filter(i=>picked.has(i)||i===t%r.slots||
      step.slots.some(j=>Math.abs(j-i)===1)).sort((a,b)=>Number(picked.has(b))-Number(picked.has(a))).slice(0,5).sort((a,b)=>a-b);
    const w=Math.min(42,174/shown.length),center=271;
    let art=txt(center,18,moving?"Primary · before swap":"Primary tape · plan",ink,12,630);
    for(const [j,i] of shown.entries()){
      const x=center+(j-(shown.length-1)/2)*w,selected=picked.has(i);
      art+=txt(x,39,"s"+i,i===t%r.slots?purple:dim,11,i===t%r.slots?720:540)+
        box(x-w/2+1,48,w-3,25,4,selected?lilac:white,selected?purple:hair)+
        txt(x,61,labels[i]<r.n?"q"+labels[i]:"–",selected?purple:ink,labels[i]>99?10:11,640);
      if(i===t%r.slots)art+=path(`M${x-8} 43h16`,purple,2);
    }
    const detail=arriving.size?"Awaiting correction":moving?"Swapping highlighted slots":
      step.cell?"Remote ("+(s.route?.cell??step.cell)+")":"Operation at primary";
    return art+txt(center,94,detail,moving?purple:dim,11,550);
  }
  return {at,panel,tape};
})();
