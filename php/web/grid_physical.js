// §§6.2–6.6. Stack the compiled groups for the selected grid clock.
// A row's x coordinate is a station *within* a group. Bell preparation,
// readout and storage are successive stages with independent local origins.
const gridPhysical=(()=>{
  let run,tick,event,world,row,g,wire,clock,p,canvas,drag,view,observer,pending;
  let focus="fit",swaps=[],repairs=[],byTick,reportHop;
  let fixed=true,layout;
  let probe,signal,address;
  const shapes=new Map(),wanted=new Map();
  const station=()=>Math.floor(clock/3),phase=()=>clock%3;
  const cursor=()=>station()+Number(phase()===2);
  const isGate=a=>a.gate!=null&&a.op!=="Out"&&a.op!=="Transfer";
  const isFanout=a=>a.op==="Broadcast";
  const bell=a=>a.op==="CX"&&a.hold;
  const short=({kind,dir})=>({bell:"B",measure:"M",fix:"F",mem:dir?"R":"D"}[kind]??"G");
  const controls=`
    <div class="gp-tools">
      <div>
        <select id="gpGroup" aria-label="Compiled grid group"></select>
        <select id="gpStage" aria-label="Gadget stage"></select>
        <button id="gpFixed" title="Keep cells and station scale in place across ticks">Fixed layout</button>
        <button id="gpFit" title="Fit all groups in this tick">All</button><button id="gpBlock">Group</button>
        <button id="gpSites">Sites</button>
        <button id="gpMinus" aria-label="Zoom out">−</button><button id="gpPlus" aria-label="Zoom in">+</button>
      </div>
      <div>
        <button id="gpPrev" aria-label="Previous physical layer">|◀</button>
        <button id="gpNext" aria-label="Next physical layer">▶|</button>
        <label>Station <input id="gpStation" min="0" step="1" type="number"> <span id="gpLast"></span></label>
        <button id="gpP0">0 · Gate</button><button id="gpP1">1 · To buffer</button>
        <button id="gpP2">2 · Advance</button>
      </div>
      <input type="range" id="gpClock" aria-label="Physical layer within group" min="0">
      <div>
        <button id="gpGate">Next gate</button>
        <button id="gpUse">Next use of wire</button>
        <button id="gpBroadcast">Next broadcast</button>
        <button id="gpBell">Bell CX</button>
        <button id="gpFault">Fault this tick</button>
        <button id="gpSwap">Next SWAP fault</button>
        <button id="gpRepair">Next repair</button>
      </div>
    </div>
    <canvas id="gpCanvas" role="img" aria-label="Compiled grid groups. Drag to pan, scroll to zoom, click to follow a wire."></canvas>
    <div class="gp-notes"><div id="gpHint"></div><button id="gpExchange" hidden></button></div>
    <section id="gpFeedback" aria-label="Intercell wiring" hidden>
      <div id="gpPath">
        <select id="gpRoute" aria-label="Correction path"></select>
        <button id="gpBack" aria-label="Previous signal step">←</button>
        <button id="gpForward">Follow bit →</button>
        <span id="gpProgress"></span>
        <output id="gpOperation" aria-live="polite"></output>
      </div>
      <div id="gpDiagram"></div>
      <div id="gpCaption"></div>
    </section>`;
  // At high levels a single group may contain 24,010 physical lanes.
  // Reuse geometry by gadget kind, caching only the site coordinates
  // needed to draw fault markers. Expand histories at wire resolution.
  function expand(r,locate){
    return r.line??=compileGridGroup(run,r.group,recordings.microscope.encoder,locate);
  }
  function shape(r){
    const {kind}=r.group;
    if(!shapes.has(kind)){
      const pins=r.regs.map(()=>new Map());
      const locate=(line,j,site,wire,i)=>{
        if(!wanted.get(site)?.has(i))return;
        const x=Math.floor(line.at),phase=Math.round(3*(line.at-x));
        pins[j].set(site+":"+i,{wire,x,phase});
      };
      const {height,width,block,pitch,parts,column,find,transports,quantumSwaps,localWidth,fastWidth}=expand(r,locate);
      shapes.set(kind,{height,width,block,pitch,parts,column,find,transports,quantumSwaps,pins,localWidth,fastWidth});
    }
    return shapes.get(kind);
  }
  function geometry(r){
    const model=shape(r);
    for(const [j,b] of r.regs.entries())for(const {swap,raw} of visitFaults(b)){
      const label=swap?swapAddress(swap):raw;
      const pin=swap?{x:swap.x,phase:swap.phase,wire:j*model.block+swap.leaf*model.pitch+swap.rail}:
        model.pins[j].get(raw.slice(b.name.length+1,-2));
      if(!pin)throw Error("No compiled grid location for "+raw);
      r.faults.push({...pin,raw:r.code+" · "+label,address:label});
    }
    r.faults.sort((a,b)=>a.x-b.x||a.phase-b.phase);
    return model;
  }
  function build(){
    const rows=[],labels={};
    let transports=0,quantumSwaps=0;
    for(const group of run.physical[tick]){
      const key=short(group);
      const code=key+(labels[key]=(labels[key]??0)+1);
      const r={code,group,regs:group.regs,faults:[]};
      r.g=geometry(r);
      rows.push(r);
      transports+=r.g.transports;
      quantumSwaps+=r.g.quantumSwaps;
    }
    const exchange=event?.kind==="fixup"?byTick.get(tick-run.slots):event;
    const feedback=exchange?.feedback?gridFeedback.circuit(run,exchange):null;
    return {run,t:tick,rows,transports,quantumSwaps,maxDX:144,expand,feedback};
  }
  // Keep execution order (and group IDs) for the inspector and navigation.
  // Only the drawing is sorted by position, with (0,0) always at the top.
  function arrange(){
    $("gridPhysical").dataset.layout=fixed?"fixed":"all";
    if(fixed){
      layout.place(world);
    }else{
      let y=0,width=0;
      const gap=Math.max(1,Math.floor(run.lanes/2));
      for(const r of world.rows){
        r.displayCode=null;
        r.y=y;
        y+=r.g.height+gap;
        width=Math.max(width,r.g.width);
      }
      Object.assign(world,{width,height:y-gap});
    }
    world.display=fixed?world.rows.slice().sort((a,b)=>a.y-b.y):world.rows;
    const next=fixed&&world.jump;
    $("gpExchange").hidden=!next;
    if(next)$("gpExchange").textContent=(next.tick<tick?"← Exchange at t ":"Next exchange · t ")+next.tick;
  }
  function widths(){
    return ["localWidth","fastWidth"].map(key=>Math.max(...world.rows.map(r=>r.g[key])));
  }
  // The same Bell half can occur first as an output and then as an
  // input. Resolve the destination by name and by order, not name alone.
  function port(r,b){
    if(r.group.kind==="bell"){
      const next=world.rows.find(t=>t.group.kind==="measure"&&t.regs.some(x=>x.home===b.home));
      return next?.code??world.rows.find(t=>t.group.dir===r.group.dir&&t.group.kind==="mem")?.code;
    }
    if(r.group.kind==="measure")return null; // The output drives the shared wires.
    if(isOverview())return null;
    return "";
  }
  function select(r){
    row=r;g=world.expand(r);
    $("gpGroup").value=world.rows.indexOf(r);
    $("gpStage").replaceChildren(...g.sections.map((s,i)=>new Option(s.name,i)));
    $("gpLast").textContent="/ "+fmt(g.width-1);
    $("gpStation").max=g.width-1;
    $("gpClock").max=3*(g.width-1);
    $("gpGate").disabled=!g.parts.some(isGate);
    $("gpFault").disabled=!world.rows.some(t=>t.faults.length);
    $("gpSwap").disabled=!swaps.length;
    $("gpRepair").disabled=!repairs.length;
    $("gpBell").disabled=!world.rows.some(t=>t.group.kind==="bell");
    $("gpBroadcast").disabled=!world.rows.some(t=>t.g.parts.some(isFanout));
  }
  // A Bell half can feed the NEXT relay. Match register homes before
  // selecting a report, and use the changed decoder output for the axis.
  function changedReport(group){
    if(!world.feedback||typeof faultTrail==="undefined"||!faultTrail.active(run,tick))return;
    for(const route of world.feedback.routes){
      if(group&&group.dir!==route.dir)continue;
      for(const s of route.reports){
        if(!faultTrail.affected(run,tick,route,s.id))continue;
        if(group?.kind==="measure"&&s.group!==group)continue;
        if(group?.kind==="bell"&&!group.regs.some(b=>s.group.regs.some(a=>a.home===b.home)))continue;
        return {route,report:s};
      }
    }
  }
  function draw(data,index,t,playing=false){
    if(!canvas)bind();
    if(data!==run){
      run=data;focus="fit";swaps=[];repairs=[];shapes.clear();wanted.clear();
      byTick=new Map(run.events.map(e=>[e.tick,e]));
      const prototypes=new Map();
      for(let k=0;k<run.ticks;k++)for(const group of run.physical[k]){
        if(!prototypes.has(group.kind))prototypes.set(group.kind,group);
        // One stop per nonempty recovery pass, even when a high-level
        // correction drives many leaves in parallel.
        group.regs.forEach((b,register)=>b.recovery?.forEach(({repair},axis)=>{
          if(repair!=="0x0")repairs.push({k,group,register,axis});
        }));
        for(const b of group.regs)for(const {swap,raw} of visitFaults(b)){
          if(swap){swaps.push({k,group,fault:swap});continue}
          const [,site,i]=raw.split(":");
          if(!wanted.has(site))wanted.set(site,new Set());
          wanted.get(site).add(Number(i));
        }
      }
      // The same cache supplies shapes for all future ticks. Gather
      // wanted fault locations first, as in a normal row expansion.
      for(const group of prototypes.values())shape({group,regs:group.regs});
      layout=gridLayout(run,shapes);
    }
    event=run.events[index];
    address=null;
    if(!event||event.kind==="address"){
      // Serial load followed by at most one slot alignment wait.
      for(let i=t;i>=Math.max(0,t-2*run.slots);i--){
        const entry=byTick.get(i);
        if(!entry)continue;
        if(entry.kind==="address")address=entry;
        break;
      }
    }
    if(!world||world.run!==run||tick!==t){tick=t;world=build();arrange()}
    const names=world.rows.map(({group,code},i)=>new Option(code+" · "+group.label,i));
    $("gpGroup").replaceChildren(...names);
    let request=pending;pending=null;
    if(!request&&event?.kind==="fixup"){
      const hit=changedReport();
      if(hit){
        const {route:r,report:s}=hit;
        request={group:r.fix,hop:s.hop,wire:1,keepFit:true,match:a=>a.op==="Tap"&&a.axis===r.op,
          probe:{dir:r.dir,axis:r.axis,hop:s.hop,step:"tap"}};
      }
    }
    if(!request&&typeof faultTrail!=="undefined"){
      const point=faultTrail.focus(run,tick);
      if(point)request={group:point.branch,wire:point.wire,keepFit:true,match:a=>a.gate===point.x};
    }
    probe=request?.probe;
    reportHop=request?.hop;
    select(world.rows.find(r=>r.group===request?.group)??world.rows[0]);
    if(focus==="manual"&&!fixed)focus="sites";
    if(request?.fault)return showSwap(request.fault);
    const part=request?.match?g.parts.find(request.match):g.parts.find(bell)??g.parts.find(isGate);
    if(request&&!request.keepFit)focus="sites";
    atPart(part,request?.wire);
    refresh(playing&&fixed&&!!view,request?.probe);
  }
  function close(){
    run=world=row=g=p=pending=drag=byTick=signal=probe=address=layout=null;
    swaps=[];repairs=[];actions=[];shapes.clear();wanted.clear();
  }
  // Keep the same operation on a wiring change. One fast fanout can
  // replace many local copies, so station numbers alone are ambiguous.
  const operation=a=>isFanout(a)||a.spread?"Fanout":a.op;
  function bookmark(){
    if(!world)return null;
    const part=g.find(station()),op=operation(part);
    const peers=g.parts.filter(a=>a.section===part.section&&operation(a)===op);
    return {tick,wire,focus,reportHop,probe,group:row.group.label,stage:g.sections[part.section].name,
      op,ordinal:peers.indexOf(part),span:part.end-part.start,offset:clock-3*part.start,
      dx:p?.dx,dy:p?.dy};
  }
  function resume(mark){
    if(!mark||!world||mark.tick!==tick)return;
    const target=world.rows.find(r=>r.group.label===mark.group);
    if(!target)return;
    select(target);
    reportHop=mark.reportHop;
    const peers=g.parts.filter(a=>g.sections[a.section].name===mark.stage&&operation(a)===mark.op);
    let part=peers[mark.ordinal]??peers[0];
    if(mark.op==="Fanout"&&part?.spread&&!uses(part,mark.wire))
      part=peers.find(a=>uses(a,mark.wire))??part;
    if(!part||mark.wire>=g.height){atPart(g.parts.find(isGate));refresh();return}
    atPart(part,mark.wire);
    if(part.end-part.start===mark.span)clock=3*part.start+mark.offset;
    focus=mark.focus;
    if(focus==="manual"){
      if(p)view={...pin(),z:mark.dx*world.width/p.w,zy:mark.dy*world.height/p.h};
      else focus="sites";
    }
    refresh(false,mark.probe);
  }
  function pin(){
    return {x:ribbonDraw.site(station(),phase()),y:row.y+g.column(cursor()).map(wire)+.5};
  }
  function place(){
    const {width,height}=world;
    if(focus==="fit")return {x:width/2,y:height/2,z:1,zy:1};
    if(focus==="block")return {x:g.width/2,y:row.y+g.height/2,z:width/g.width,zy:height/(g.height+2)};
    return {...pin(),z:width/9,zy:height/12};
  }
  function isOverview(){
    return fixed&&(focus==="fit"||focus==="manual"&&p.dy*g.block<72);
  }
  function paint(keep=false){
    if(!world||!canvas.clientWidth||!canvas.clientHeight)return;
    if(!keep&&focus!=="manual")view=place();
    p=circuitCanvas(canvas,world,view);
    const r={x:station(),phase:phase(),wire};
    const overview=isOverview();
    if(overview)layout.backdrop(p,world);
    ribbonArray.drawRows(p,{...world,rows:world.display},g,r,row,fixed?"Cell / group":"Group",port,()=>{
      if(overview)layout.destinations(p,world);
      if(world.feedback&&event.kind==="exchange")drawGridFeedback(p,world,row,probe);
    });
    const hint=(overview?"P = (0,0) · ":"")+fmt(world.rows.length)+" active groups · "+fmt(world.quantumSwaps)+" SWAPs carrying qubits · "+
      (p.dy<1.35?"Select Sites for individual bits":"Click a wire to follow it · Drag to pan");
    $("gpHint").textContent=$("gpHint").dataset.hint=hint;
    for(const [id,key] of [["gpFixed","fixed"],["gpFit","fit"],["gpBlock","block"],["gpSites","sites"]])
      $(id).setAttribute("aria-pressed",key===(fixed&&focus==="fit"?"fixed":focus));
    const bits=p.dy<1.35&&!world.feedback?"Classical routes":"Classical 1";
    const tracking=typeof faultTrail!=="undefined"&&faultTrail.tracking(run,tick);
    const legend=tracking&&faultTrail.active(run,tick)?'<span style="color:#c44a0d">━ Affected by selected fault</span>':
      tracking?"":'<span style="color:#6542ce">◎ Tracked wire</span>';
    $("legend").innerHTML=`<span>━ Quantum</span><span style="color:#007f70">┄ ${bits}</span>`+
      (p.dy<1.35&&!world.feedback?"":'<span style="color:#727e96">┄ Classical 0</span>')+
      '<span class="danger">● Fault</span>'+legend+
      '<span style="color:#d05b13">━ X</span><span style="color:#8f3cc5">━ Z</span><span style="color:#c83272">━ Y</span>';
  }
  function refresh(keep=false,requested){
    feedback(requested);
    $("gpStation").value=station();
    $("gpClock").value=clock;
    $("gpStage").value=g.find(station()).section;
    $("gpPrev").disabled=!clock;
    $("gpNext").disabled=clock===3*(g.width-1);
    $("gpUse").disabled=!nextUse()&&!continues();
    for(let j=0;j<3;j++){
      $("gpP"+j).setAttribute("aria-pressed",phase()===j);
      $("gpP"+j).disabled=station()===g.width-1&&j>0;
    }
    $("inspector").innerHTML=inspect();
    paint(keep);
    if(typeof faultTrail!=="undefined")faultTrail.status(run,tick);
  }
  function go(at,h=wire,center=false){
    pause();
    clock=Math.max(0,Math.min(3*(g.width-1),at));wire=h;
    if(center)focus="sites";
    if(!center&&p&&(focus==="sites"||focus==="manual")){
      const {x,y}=pin();
      if(x<p.x0+.15||x>p.x1-.15)view.x=x;
      if(y<p.y0+.25||y>p.y1-.25)view.y=y;
      return refresh(true);
    }
    refresh();
  }
  function atPart(part,home){
    clock=part?3*(part.gate??part.start):0;
    const c=g.column(station());
    wire=home??c.home((c.pair??c.swap).a);
  }
  function uses(a,h){
    if(!isGate(a))return false;
    if(isFanout(a))return h>=a.a&&h<=a.b+(a.count-1)*a.step&&(h-a.a)%g.pitch===0;
    const inside=(base,step)=>base!=null&&h>=base&&(h-base)%step===0&&(h-base)/step<a.count;
    return a.hold?inside(a.base,g.pitch)||inside(a.base+g.block,g.pitch):
      inside(a.a,a.step)||inside(a.b,a.step);
  }
  function nextUse(){return g.parts.find(a=>a.gate>station()&&uses(a,wire))}
  function jump(t,group,match,h){
    if(!group)return;
    const hop=t===tick||group.kind==="fix"?row.group.hop??reportHop:undefined;
    pending={group,match,wire:h,hop};
    seek(t);
  }
  function nextGroup(match){
    const i=world.rows.indexOf(row);
    for(let j=0;j<=world.rows.length;j++){
      const r=world.rows[(i+j)%world.rows.length];
      const a=r.g.parts.find(a=>match(a,r.group)&&(j||a.gate>station()));
      if(a)return jump(tick,r.group,p=>p===a||p.gate===a.gate);
    }
  }
  function selectFault(f){
    if(typeof faultTrail!=="undefined")faultTrail.selectGrid(run,tick,row.group,f.address??f.raw);
    go(3*f.x+f.phase,f.wire,true);
  }
  function nextFault(){
    const i=world.rows.indexOf(row);
    for(let j=0;j<=world.rows.length;j++){
      const r=world.rows[(i+j)%world.rows.length];
      const f=r.faults.find(f=>j||3*f.x+f.phase>clock);
      if(f){select(r);return selectFault(f)}
    }
  }
  function showSwap(s){
    const f=g.faults.find(f=>f.swap===s);
    selectFault(f);
  }
  function nextSwap(){
    const current=swaps.findIndex(s=>s.k===tick&&s.group===row.group&&
      g.faults.some(f=>f.swap===s.fault&&f.wire===wire&&3*f.x+f.phase===clock));
    const hit=current>=0?swaps[(current+1)%swaps.length]:swaps.find(s=>s.k>=tick)??swaps[0];
    if(hit){pending=hit;seek(hit.k)}
  }
  const recoveryStep=(register,axis,step)=>a=>a.recovery?.register===register&&
    a.recovery.axis===axis&&a.recovery.step===step;
  function nextRepair(){
    const current=g.find(station()).recovery;
    const i=repairs.findIndex(s=>s.k===tick&&s.group===row.group&&
      s.register===current?.register&&s.axis===current?.axis);
    const hit=i>=0?repairs[(i+1)%repairs.length]:repairs.find(s=>s.k>=tick)??repairs[0];
    if(!hit)return;
    const {k,group,register,axis}=hit;
    const mask=BigInt(group.regs[register].recovery[axis].repair);
    const first=(mask & -mask).toString(2).length-1;
    pending={group,match:recoveryStep(register,axis,"repair"),wire:register*g.block+first*g.pitch};
    seek(k);
  }
  // Read the recorded physical bits before the parity decoder. In Bell
  // readout order XX is register 0 (Z fix) and ZZ register 1 (X fix).
  function report(dir,hop,axis){
    const found=world.rows.find(({group:a})=>a.kind==="measure"&&a.dir===dir&&a.hop===hop);
    if(!found)return;
    select(found);
    go(3*g.parts.find(a=>a.op==="MZ").gate,(1-axis)*g.block,true);
  }

  let actions=[];
  function action(text,fn){
    const n=actions.push(fn)-1;
    return `<button data-gp="${n}">${xml(text)}</button>`;
  }
  const buttons=html=>html?'<div class="rb-actions">'+html+"</div>":"";
  // A relay consumes one half from each of two different links. Offer
  // both histories, even if the faulty half was the *other* CX operand.
  function incomingLinks(){
    if(row.group.kind!=="measure")return "";
    let html="";
    for(const input of row.regs){
      const source=world.rows.find(r=>r.group.kind==="bell"&&r.regs.some(b=>b.home===input.home));
      if(!source)continue;
      const f=source.faults[0];
      const i=source.regs.findIndex(b=>b.home===input.home);
      const label=f?"Input fault · "+source.code:"Input "+input.home+" · "+source.code;
      html+=action(label,()=>{
        select(source);
        if(f)selectFault(f);
        else go(3*(g.width-1),i*g.block,true);
      });
    }
    return html;
  }
  function recoveryPath(part){
    if(!part.recovery)return "";
    const {register,axis}=part.recovery,b=row.regs[register];
    const pass=b.recovery[axis],root=register*g.block;
    const j=Math.floor((wire%g.block)/g.pitch),d=root+j*g.pitch;
    const gate=step=>g.parts.find(recoveryStep(register,axis,step)).gate;
    const t=gate("repair");
    const bit=g.value(d+4,t-1/3)-5;
    const from=ribbonDraw.state[g.value(d,t-1/3)],to=ribbonDraw.state[g.value(d,t)];
    const label=axis?"Z":"X";
    const word=pass.word.length<=16?pass.word:pass.word.slice(0,8)+"…"+pass.word.slice(-6);
    return block(b.name+" · "+label+" recovery · d"+j,
      line("Ancilla word",word)+line("Repair bit",bit)+line("At repair gate",from+" → "+to)+
      buttons(action("Extract",()=>go(3*gate("extract"),d,true))+
        action(axis?"Measure X":"Measure Z",()=>go(3*gate("meter"),d+2,true))+
        action("Repair bit",()=>go(3*t,d+4,true))+
        action(label+" pulse",()=>go(3*t,d,true))));
  }
  // The station clock remains on the originating decoder while the
  // cursor crosses peripheral gates. Only the tap advances the tape.
  function feedback(requested){
    const net=world.feedback;
    signal=null;
    $("gpFeedback").hidden=!net&&!address;
    if(!net){
      probe=undefined;
      if(address){
        $("gpPath").hidden=true;
        $("gpDiagram").innerHTML=gridAddressDiagram(run,address,tick);
        $("gpCaption").textContent="Adjacent 1 and 0 taps select a row and a column. The last wire on each axis is always 0.";
      }
      return;
    }
    const {dir="primary",hop,kind}=row.group;
    const part=g.find(station());
    let axis=0,step="read";
    if(kind==="measure"){
      axis=wire<g.block?1:0;
      if(g.n>1&&part===decodedGate(g,axis))step="decoded";
    }else if(kind==="fix"){
      const gate=part.axis??(part.logical?part.op:null);
      axis=gate==="Z"?1:0;
      step=part.logical?"pulse":gate&&part.op!=="Tap"?"fan":"tap";
    }else if(event.kind==="fixup")step="tap";
    probe=requested??{dir,axis,hop:hop??reportHop??(kind==="mem"?event.path.length-2:0),step};
    const beforeMeter=kind==="measure"&&station()<g.parts.find(a=>a.op==="MZ").gate;
    if(!requested&&(kind==="bell"||beforeMeter||kind==="fix")){
      const hit=changedReport(row.group);
      if(hit&&(kind!=="fix"||hit.route.axis===axis)){
        probe.axis=hit.route.axis;
        probe.hop=hit.report.hop;
      }
    }
    signal=gridFeedback.trace(net,probe);
    // On a preparation, begin by visiting the meter it feeds. At an
    // already selected meter the next step is its decoded output.
    if(!requested&&event.kind==="exchange"&&(kind!=="measure"||beforeMeter)){
      signal.next=signal.path[0];
      signal.index=-1;
    }
    const {route:r,source:s,index,path,next,prev}=signal;
    $("gpRoute").replaceChildren(...net.routes.map((a,i)=>
      new Option((a.dir==="primary"?"Primary":"Remote")+" · "+a.basis+" → "+a.op+" = "+a.value,i)));
    $("gpRoute").value=net.routes.indexOf(r);
    $("gpPath").hidden=false;
    $("gpBack").disabled=!prev;
    $("gpBack").title=prev?"Back to "+prev.label:"Start of path";
    $("gpForward").disabled=!next;
    $("gpForward").textContent=index<0?"Bell result →":next?"Follow bit →":"At gate";
    $("gpForward").title=next?"Next · "+next.label:"End of path";
    $("gpProgress").textContent=(index+1)+" / "+path.length;
    $("gpOperation").textContent=index<0?"Follow "+s.id+" from cell ("+s.cell+") to "+r.target+" at tick "+r.due+".":gridFeedback.describe(signal);
    const pane=$("gpDiagram");
    pane.innerHTML=gridFeedback.diagram(signal,run,tick);
    // A wide tree scrolls inside the drawing on small screens. Follow
    // the selected gate without moving the page or the quantum viewport.
    if(pane.scrollWidth>pane.clientWidth){
      const gate=pane.querySelector('[aria-current="true"]')?.getBoundingClientRect();
      const frame=pane.getBoundingClientRect();
      if(gate&&(gate.left<frame.left+8||gate.right>frame.right-8))
        pane.scrollLeft+=(gate.left+gate.right-frame.left-frame.right)/2;
    }
    $("gpCaption").innerHTML=(r.reports.some(b=>b.value!==b.ideal)?
      '<span class="danger">● Changed from ideal</span> · ':"")+
      (probe.empty?"Unused input":s.id+" → "+s.bus)+" · "+
      "Columns go north and rows go east. Select a report, OR, XOR or tap.";
  }
  const decodedGate=(line,axis)=>line.parts.find(a=>line.n===1?a.op==="MZ":a.bellOutput===axis);
  function continues(){
    return signal?.next&&row.group.kind==="measure"&&wire===(1-probe.axis)*g.block&&
      station()>=decodedGate(g,probe.axis).gate;
  }
  function follow(request){
    pause();
    const {route:r,source,node}=gridFeedback.trace(world.feedback,request);
    const {axis,op}=r,hop=source.hop,key=node.key;
    // Fixup controls are ordinary on-ribbon locations. Pick the actual
    // Tap, first fanout (or first local copy), and the physical data gate.
    if(["tap","fan","pulse"].includes(key)){
      const match=a=>key==="tap"?a.op==="Tap"&&a.axis===op:
        key==="fan"?a.fanoutAxis===op:
        a.logical&&a.op===op;
      pending={group:r.fix,match,wire:key==="pulse"?0:1,hop,probe:request};
      return seek(r.due);
    }
    const out=key!=="read";
    const h=(1-axis)*g.block;
    if(request.empty&&event.kind==="exchange"){
      // An unused wire has no meter to jump to. Leave the ribbons in place.
      refresh(true,request);
      return;
    }
    if(out&&row.group===source.group&&wire===h&&station()===decodedGate(g,axis).gate){
      refresh(true,request);
      return;
    }
    pending={group:source.group,hop,wire:h,probe:request,keepFit:focus==="fit"&&out&&key!=="decoded",
      match:a=>out&&g.n>1?a.bellOutput===axis:a.op==="MZ"};
    seek(r.tick);
  }
  function feedbackClick(target){
    if(!signal)return;
    const hit=target.closest("[data-fb-report],[data-fb-node]");
    if(!hit)return;
    const {fbReport,fbNode}=hit.dataset;
    if(fbReport!=null)pickFeedback({dir:probe.dir,axis:probe.axis,hop:Number(fbReport),step:"read"});
    else if(fbNode)pickFeedback(gridFeedback.choose(world.feedback,probe,fbNode));
  }
  function pickFeedback(request){
    if(typeof faultTrail!=="undefined"&&faultTrail.tracking(run,tick)){
      const {route,source,node}=gridFeedback.trace(world.feedback,request);
      const key=node.key==="read"||node.key==="decoded"?source.id:node.key;
      if(!faultTrail.affected(run,tick,route,key))faultTrail.clear();
    }
    follow(request);
  }
  function followStep(next){
    if(next)follow({...probe,step:next.key});
  }

  function signalPath(){
    const {kind,dir}=row.group;
    if(!dir){
      if(address){
        const latch=address.tick+address.duration;
        let t=latch;
        while(t<run.ticks&&!byTick.has(t))t++;
        const e=byTick.get(t);
        const enabled=!address.invalid&&e?.kind==="exchange"&&String(e.cell)===String(address.cell);
        return block("Serial address",line("Word",address.bits)+line("Latch at tick",latch)+
          buttons((tick<latch?action("Latch · t "+latch,()=>seek(latch)):"")+
            (enabled?action("Exchange · t "+t,()=>seek(t)):"")));
      }
      return "";
    }
    const at=kind==="fix"?tick-run.slots:tick,due=at+run.slots;
    const e=byTick.get(at),reports=e["to_"+dir];
    const group=(k,hop)=>run.physical[k==="fix"?due:at].find(a=>a.kind===k&&a.dir===dir&&
      (hop==null||a.hop===hop));
    const hop=signal.source.hop,link=kind==="bell"?row.group:group("bell",hop),read=group("measure",hop);
    const receiver=group("mem"),fixup=group("fix");
    const axisButtons=["X","Z"].map((axis,j)=>{
      const bits=reports.map(m=>m[j?"xx":"zz"]);
      const fix=action("Fix "+axis+" = "+fixup.bits[j],
        ()=>jump(due,fixup,a=>a.axis===axis&&(isFanout(a)||!run.broadcast||g.n===1)));
      return line((j?"XX":"ZZ")+" · "+bits.join(" ⊕ "),buttons(fix));
    }).join("");
    const goReadout=(which)=>jump(at,read,a=>a.op==="MZ",which*g.block);
    let html=line("Route","To "+dir+" · slot "+e.slot)+
      line("Bell link "+(link.hop+1),"("+link.cell+") → ("+link.dest+")")+
      buttons(action("Link CX",()=>jump(at,link,bell))+
              action("Measure CX",()=>jump(at,read,bell))+
              action("XX = "+read.regs[0].meter.decoded,()=>goReadout(0))+
              action("ZZ = "+read.regs[1].meter.decoded,()=>goReadout(1))+
              action("Receiver · t "+at,()=>jump(at,receiver,a=>a.op==="Transfer")));
    const addressEvent=run.events.findLast(a=>a.kind==="address"&&a.tick<at);
    if(addressEvent&&String(addressEvent.cell)===String(e.cell))
      html+=buttons(action("← Address · t "+addressEvent.tick,()=>seek(addressEvent.tick)));
    html+=axisButtons;
    const expected=e[dir+"_ideal"];
    if(expected&&expected.some((b,j)=>b!==fixup.bits[j]))
      html+='<p class="danger">The reported parity changed the correction. Ideal X = '+expected[0]+", Z = "+expected[1]+".</p>";
    return block("Fixup at tick "+due,html);
  }
  function carry(){
    if(wire%g.pitch)return "";
    const j=Math.floor(wire/g.block),b=row.regs[j],leaf=wire%g.block;
    const {kind,dir}=row.group;
    if(kind==="measure"||kind==="read")return "";
    let t=tick,target;
    if(kind==="bell"){
      target=world.rows.find(r=>r.group.kind==="measure"&&r.regs.some(a=>a.home===b.home))?.group??
        world.rows.find(r=>r.group.kind==="mem"&&r.group.dir===dir)?.group;
    }else{
      // A register returns once per lap, or earlier as a CS partner.
      while(!target&&t<Math.min(tick+run.slots,run.ticks-1)){
        t++;
        target=run.physical[t].find(r=>r.regs.some(a=>a.home===b.home));
      }
    }
    if(!target)return "";
    const dest=Math.max(0,target.regs.findIndex(a=>a.home===b.home));
    const when=t===tick?"":" · t "+t;
    return action("Follow "+g.label(wire)+" → "+target.label+when,()=>jump(t,target,a=>a.op==="Transfer",dest*g.block+leaf));
  }
  function inspect(){
    actions=[];
    const k=phase(),x=station(),c=g.column(x),a=c.part,lane=c.map(wire);
    const here=g.column(cursor()).map(wire),now=g.value(wire,clock/3),before=g.value(wire,(clock-1)/3);
    const value=(now===before?"":ribbonDraw.state[before]+" → ")+ribbonDraw.state[now];
    let headingText,description,links="";
    if(k){
      headingText=k===1?"To buffer":lane===here?"Advance":"Cross into lane "+here;
      description=k===1?"The first SWAP transfers the state to the buffer.":
        "The second SWAP takes the state from lane "+lane+" to lane "+here+" at station "+(x+1)+".";
    }else if(!c.gate){
      headingText="Routing";
      description=fmt(c.swap.count)+" adjacent pairs exchange lanes on the incoming link.";
    }else{
      headingText=a.op;
      const {count,step}=c.pair;
      const index=Math.max(0,Math.min(count-1,Math.round((lane-(c.pair.a+(c.pair.b??c.pair.a))/2)/step)));
      const first=c.home(c.pair.a+index*step),last=c.pair.b==null?null:c.home(c.pair.b+index*step);
      const track=h=>action("Follow "+g.label(h),()=>go(clock,h,true));
      description=a.op==="Out"?"The outgoing wires have returned to their original order.":
        a.op==="Transfer"?"The incoming link carries the block into the gadget.":
        (uses(a,wire)?"":"Closest operation on ")+g.label(first)+(last==null?"":" → "+g.label(last))+".";
      if(isFanout(a)){
        description=g.label(first)+" broadcasts "+(g.value(first,x)-5)+" to "+(last-first)/g.pitch+
          " more flags in one station.";
        links+=track(wire===first?last:first);
      }else if(last!=null){
        links+=track(first===wire?last:first);
        if(a.bus||a.logical)description+=" The classical input is "+(g.value(first,x-1/3)-5)+".";
        if(a.logical)description+=g.value(first,x-1/3)===6?
          " The Pauli is enabled. Colors track errors relative to it.":" The Pauli is disabled.";
      }
      if(a.literal)description+=" Test "+a.literal+".";
      if(a.op==="MZ"&&row.regs[0].meter)description+=" The measurement is now a classical bit.";
    }
    const fault=row.faults.filter(f=>f.x===x&&f.phase===k);
    const faultText=fault.map(f=>xml(f.raw)).join("<br>");
    const register=Math.floor(wire/g.block),meter=row.regs[register].meter;
    if(meter&&g.n>1){
      const first=register*g.block;
      const out=row.group.kind==="measure"?decodedGate(g,1-register):g.parts.findLast(p=>p.op==="XOR"&&p.b===first);
      if(out)links+=action("Decoded bit →",()=>go(3*out.gate,first,true));
    }
    const expanded=world.rows.filter(r=>r.line);
    const checks=expanded.reduce((s,r)=>s+r.line.checks,0);
    const failure=expanded.find(r=>r.line.failures.length)?.line.failures[0];
    const label=row.code+" · "+xml(row.group.label);
    if(meter)links+=incomingLinks();
    const peripheral=signal&&(signal.node.inputs||signal.node.key==="return");
    if(signal&&row.group.dir&&signal.next&&!peripheral)
      links+=action(signal.index<0?"Bell result →":"Follow bit →",()=>followStep(signal.next));
    const intro=peripheral?
      heading(signal.route.basis+" → "+signal.route.op+" · "+signal.route.dir,signal.node.label,gridFeedback.describe(signal))+
      buttons((signal.prev?action("← Back",()=>followStep(signal.prev)):"")+action("Follow bit →",()=>followStep(signal.next))):
      heading("Tick "+tick+" · "+xml(g.sections[a.section].name),headingText,description);
    const open=failure||$("gpDiagnostics")?.open;
    const diagnostics='<details class="gpDiagnostics" id="gpDiagnostics"'+(open?' open':'')+'>'+
      '<summary>'+fmt(g.height)+' lanes × '+fmt(g.width)+' stations · Replay checks</summary>'+
      line("Transport SWAPs",fmt(g.transports))+line("Carrying qubits",fmt(g.quantumSwaps))+
      line("SWAP p",rate(run.swap_p))+
      (failure?'<p class="danger">'+xml(failure)+'</p>':'<p class="success">'+fmt(checks)+
        " checks agree in "+expanded.length+" of "+world.rows.length+" groups expanded.</p>")+'</details>';
    if(peripheral&&probe.empty)return intro+block("Unused branch",
      "<p>No Bell meter drives this input. It contributes zero.</p>");
    return intro+
      block(label,line("Wire",g.label(wire)+" · lane "+here)+line("State",value)+
        (meter?line("Readout · ideal / decoded",meter.ideal+" / "+meter.decoded)+
          line("Measured word",meter.word.length<=16?meter.word:meter.word.slice(0,8)+"…"+meter.word.slice(-6)):"")+
        (faultText?'<p class="danger">'+faultText+'</p>':"")+buttons(links+carry()))+
      recoveryPath(a)+signalPath()+diagnostics;
  }

  function zoom(f,x,y){
    if(!p)return;
    const z=Math.max(1,Math.min(world.width*world.maxDX/p.w,view.z*f));
    const zy=Math.max(1,Math.min(world.height*88/p.h,view.zy*f));
    const u=x==null?.5:(x-p.left)/p.w,v=y==null?.5:(y-p.top)/p.h;
    view={z,zy,x:p.x0+(p.x1-p.x0)*u+(.5-u)*world.width/z,
               y:p.y0+(p.y1-p.y0)*v+(.5-v)*world.height/zy};
    focus=z===1&&zy===1?"fit":"manual";
    paint();
  }
  function point(x,y,click=false){
    if(!p||y<p.top)return;
    let closest,dist=Infinity;
    for(const mark of p.gates){
      const d=(x-mark.x)**2+(y-mark.y)**2;
      if(d<=mark.r**2&&(d<dist||d===dist&&mark.fault)){closest=mark;dist=d}
    }
    const u=closest?.u??p.worldX(x),v=closest?.v??p.worldY(y);
    const r=world.rows.find(r=>v>=r.y&&v<r.y+r.g.height);
    const name=closest?.label??r?.group.label;
    $("gpHint").textContent=name??$("gpHint").dataset.hint;
    if(click&&closest?.feedback)return pickFeedback(closest.feedback);
    if(!click||!r)return;
    const f=r.faults.find(f=>f.raw===closest?.label);
    const x0=Math.min(r.g.width-1,Math.floor(u));
    const at=x<p.left?Math.min(clock,3*(r.g.width-1)):3*x0+Number(x0<r.g.width-1&&u-x0>.5);
    select(r);
    if(f)return selectFault(f);
    if(typeof faultTrail!=="undefined")faultTrail.clear();
    const col=g.column(Math.floor(at/3)+Number(at%3===2)),lane=Math.floor(v-r.y);
    const h=x<p.left&&p.dy<11?lane:col.home(lane);
    if(x<p.left&&focus==="fit")focus="block";
    go(at,h);
  }
  function bind(){
    $("gridPhysical").innerHTML=controls;
    canvas=$("gpCanvas");
    $("inspector").addEventListener("click",e=>{
      const b=e.target.closest("[data-gp]");
      if(b&&world)actions[b.dataset.gp]();
    });
    $("gpGroup").onchange=e=>{
      pause();
      select(world.rows[Number(e.target.value)]);
      atPart(g.parts.find(bell)??g.parts.find(isGate));
      if(focus==="manual")focus="sites";
      refresh();
    };
    $("gpStage").onchange=e=>{
      pause();
      const stage=g.sections[Number(e.target.value)];
      atPart(g.find(stage.start));
      focus="sites";refresh();
    };
    for(const [id,key] of [["gpFixed","fit"],["gpFit","fit"],["gpBlock","block"],["gpSites","sites"]]){
      $(id).onclick=()=>{
        if(key==="fit"){fixed=id==="gpFixed";arrange()}
        focus=key;paint();
      };
    }
    $("gpMinus").onclick=()=>zoom(.5);
    $("gpPlus").onclick=()=>zoom(2);
    $("gpExchange").onclick=()=>{
      focus="fit";
      seek(world.jump.tick);
    };
    $("gpPrev").onclick=()=>go(clock-1);
    $("gpNext").onclick=()=>go(clock+1);
    $("gpClock").oninput=e=>go(Number(e.target.value));
    $("gpStation").onchange=e=>go(3*(Number.isSafeInteger(+e.target.value)?+e.target.value:station()),wire,true);
    $("gpStation").onkeydown=e=>{
      if(e.key==="Enter"){e.preventDefault();e.target.blur()}
    };
    for(let k=0;k<3;k++)$("gpP"+k).onclick=()=>go(3*station()+k);
    $("gpGate").onclick=()=>{
      const a=g.parts.find(a=>a.gate>station()&&isGate(a))??g.parts.find(isGate);
      atPart(a,uses(a,wire)?wire:null);go(clock,wire,true);
    };
    $("gpUse").onclick=()=>{
      const part=nextUse();
      if(part)go(3*part.gate,wire,true);
      else if(continues())followStep(signal.next);
    };
    $("gpRoute").onchange=e=>{
      const {dir,axis}=world.feedback.routes[+e.target.value];
      follow({dir,axis,hop:probe.hop,step:"read"});
    };
    $("gpBack").onclick=()=>followStep(signal.prev);
    $("gpForward").onclick=()=>followStep(signal.next);
    $("gpDiagram").onclick=e=>feedbackClick(e.target);
    $("gpDiagram").onkeydown=e=>{
      if(e.key==="Enter"||e.key===" "){
        e.preventDefault();e.stopPropagation();feedbackClick(e.target);
        $("gpDiagram").querySelector('[aria-current="true"]')?.focus({preventScroll:true});
      }
    };
    $("gpBell").onclick=()=>nextGroup((a,r)=>bell(a)&&["bell","measure"].includes(r.kind));
    $("gpBroadcast").onclick=()=>nextGroup(isFanout);
    $("gpFault").onclick=nextFault;
    $("gpSwap").onclick=nextSwap;
    $("gpRepair").onclick=nextRepair;
    canvas.onwheel=e=>{e.preventDefault();zoom(Math.exp(-Math.sign(e.deltaY)*.25),e.offsetX,e.offsetY)};
    canvas.onpointerdown=e=>{
      if(!p)return;
      canvas.setPointerCapture(e.pointerId);
      drag={x:e.offsetX,y:e.offsetY,mx:(p.x0+p.x1)/2,my:(p.y0+p.y1)/2};
    };
    canvas.onpointermove=e=>{
      if(!drag)return point(e.offsetX,e.offsetY);
      const dx=e.offsetX-drag.x,dy=e.offsetY-drag.y;
      if(!drag.moved&&Math.abs(dx)+Math.abs(dy)<4)return;
      drag.moved=true;focus="manual";
      view.x=drag.mx-dx/p.dx;view.y=drag.my-dy/p.dy;paint();
    };
    canvas.onpointerup=e=>{
      if(drag&&!drag.moved)point(e.offsetX,e.offsetY,true);
      drag=null;
    };
    canvas.onpointercancel=()=>{drag=null};
    canvas.onpointerleave=()=>{$("gpHint").textContent=$("gpHint").dataset.hint};
    if(typeof ResizeObserver!=="undefined"){
      observer=new ResizeObserver(()=>paint(fixed&&!!view));
      observer.observe(canvas);
    }
  }
  return {draw,close,report,widths,bookmark,resume,step:dir=>go(clock+dir)};
})();
