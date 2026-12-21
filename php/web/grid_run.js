// §6.6.1, Compilation A. Compare two schedules of the same source program.
// The encoded replay includes every cell clock, including idle rotations.
const gridRun=(()=>{
  let busy=false,last=null;
  let eventIndex=new Map();
  const form=`
    <form id="gridForm">
      <label>Input <select id="gridSource"></select></label>
      <label>Array <select id="gridSide">
        ${[2,3,4,5,6].map(n=>`<option value="${n}">${n} × ${n}</option>`).join("")}
      </select></label>
      <label title="A cell needs room for one serial address. Leave blank for the smallest suitable tape.">
        Slots per cell <input id="gridSlots" type="number" step="1" min="2" max="64">
      </label>
      <label>Seed <input id="gridSeed" type="number" step="1" min="0" max="4294967295" placeholder="Random"></label>
      <button type="submit" id="gridSubmit">▶ Run grid</button>
      <button type="button" id="gridCancel" hidden>Cancel</button>
      <div class="gridNoise">
        <label>Steane levels <select id="gridLevel">
          ${[0,1,2,3,4].map(k=>`<option value="${k}">${k} · ${k?fmt(7**k)+" lanes":"Bare"}</option>`).join("")}
        </select></label>
        <label title="Wiring inside a cell. Row and column broadcasts stay ideal.">Classical links
          <select id="gridLayout"><option value="broadcast">Fast wires</option><option value="local">Local relays</option></select>
        </label>
        ${["Gate","SWAP","Decoder","Wire"].map((label,i)=>`<label>${label} p
          <input id="grid${label}" type="number" min="0" max="1" step="any" ${i===1?'placeholder="Auto ≈12"':'required'}></label>`).join("")}
        <button id="gridAuto" type="button">Auto SWAP p</button>
      </div>
    </form>
    <details id="gridTiming">
      <summary id="gridTimingLabel"></summary>
      <div id="gridProgram"></div>
      <div id="gridComparison"></div>
    </details>
    <output id="gridStatus" aria-live="polite"></output>`;
  const fields=["gridGate","gridSWAP","gridDecoder","gridWire","gridLayout","gridAuto"];

  function comparison(run){
    const {ticks,tape_ticks:tape,setup_ticks:setup,tape_setup:lap}=run;
    if(!tape)return `§6 grid · ${fmt(ticks)} logical ticks. Tape schedule unavailable for this recording.`;
    function row(name,total,init){
      return `<div class="gridTime"><span>${name}</span>
        <span class="elapsed"><i style="width:${100*total/Math.max(ticks,tape)}%"></i></span>
        <b>${fmt(total)}</b><small>${fmt(init)} setup</small></div>`;
    }
    const shorter=tape>ticks?"Grid":"Tape";
    const summary=tape===ticks?"Equal logical tick counts":
      `${shorter} uses ${fmt(Math.abs(tape-ticks))} fewer logical ticks`;
    const routes=run.grid_routing_swaps==null?"":`<p>Logical routing SWAPs · ${fmt(run.tape_routing_swaps)} on the tape,
      ${fmt(run.grid_routing_swaps)} on the grid. With drain the tape takes ${fmt(tape+run.tape_drain)} ticks.</p>`;
    return `<div>${row("§5 tape",tape,lap)}${row("§6 grid",ticks,setup)}</div>
      <div><strong>${summary}</strong>${routes}
        <p>Both include setup and idles. The tape counts issued symbols, excluding pipeline drain.
        The grid includes addressing, transfer and correction. Tick durations may differ.</p></div>`;
  }

  function status(msg,error=false){
    $("gridStatus").textContent=msg;
    $("gridStatus").classList.toggle("danger",error);
  }
  function lock(value){
    busy=value;
    $("gridSubmit").hidden=value;
    $("gridCancel").hidden=!value;
    for(const id of ["gridSource","gridSide","gridSlots","gridSeed","gridLevel","example",...fields])$(id).disabled=value;

  }
  function cancel(){
    if(busy)browserEngine.cancel();
  }
  function encoded(){
    return Object.values(recordings.systems)[saved.systems];
  }
  function source(){
    return $("gridSource").value==="encoded"?encoded():r;
  }
  const minimum=(side,n)=>Math.max(2*Math.ceil(Math.log2(side)),Math.ceil(n/(side*side)));
  const physical=()=>mode==="grid"&&!!r?.physical;
  const index=t=>eventIndex.get(t)??-1;
  function hint(){
    const side=Number($("gridSide").value),n=source().n;
    const slots=minimum(side,n);
    $("gridSlots").placeholder="Auto · "+slots;
    const fits=n<=(Number($("gridSlots").value)||slots);
    const placement=fits?" All qubits fit in the primary cell.":"";
    const note="Blank SWAP p targets ≈12 faults. Classical links affect local gadgets only.";
    const L=Number($("gridLevel").value),count=r.swap_counts?.[L];
    const matched=source()===r&&r.side===side&&r.slots===(Number($("gridSlots").value)||slots)
      && r.broadcast===($("gridLayout").value==="broadcast") && count;
    const estimate=matched&&$("gridSWAP").value!==""?
      ` Estimated ${fmt(+($("gridSWAP").value*count).toPrecision(3))} SWAP faults on the current schedule.`:"";
    const high=matched&&count*Number($("gridSWAP").value)>150000;
    status(`${note}${estimate} Minimum ${slots} slots per cell.${placement}`+
      (high?" Use Auto SWAP p to reduce the number of recorded faults.":"")+
      (browserEngine.offline?"":" First run downloads the Python runtime."),high);
  }
  function summary(run){
    const st=run.stats;
    return `${run.broadcast?"Fast wires":"Local relays"} · L${run.levels} · ${fmt(st.quantum_swaps)} live quantum SWAPs · ${fmt(st.swap_faults)} SWAP fault${st.swap_faults===1?"":"s"} · ${fmt(st.recoveries)} recoveries · ${st.report_changes} changed Bell bit${st.report_changes===1?"":"s"} · Readout ${run.output||"—"}`;
  }
  function setup(run){
    gridPhysical.close();
    $("gridPhysical").hidden=true;
    $("gridPanel").hidden=$("gridViews").hidden=!run;
    if(!run)return;
    eventIndex=new Map(run.events.map((e,i)=>[e.tick,i]));
    $("gridPanel").innerHTML=form;
    const gates=run.circuit??[];
    $("gridProgram").textContent=`${run.n} qubits · `+
      (gates.slice(0,12).join("   ·   ")||"Initialize")+
      (gates.length>12?`   ·   ${fmt(gates.length-12)} more`:"");
    $("gridComparison").innerHTML=comparison(run);
    $("gridTimingLabel").textContent="Program and timing · "+fmt(run.ticks)+" grid ticks"+
      (run.tape_ticks?" · "+fmt(run.tape_ticks)+" tape ticks":"");
    $("gridForm").hidden=!run.circuit||!$("pythonRuntime")?.textContent;
    $("gridChanged").hidden=!run.stats?.fixup_changes;
    $("gridChanged").onclick=changed;
    $("gridStats").textContent=summary(run);
    if($("gridForm").hidden)return;
    const other=encoded();
    const options=[new Option("Current · "+run.n+" qubits","current")];
    if(other?.circuit)options.push(new Option("Ring program · "+other.n+" qubits","encoded"));
    $("gridSource").replaceChildren(...options);
    $("gridSource").value="current";
    $("gridSeed").value="";
    $("gridSide").value=run.side;
    $("gridSlots").value=run.slots===minimum(run.side,run.n)?"":run.slots;
    $("gridLevel").value=String(run.levels);
    $("gridLayout").value=run.broadcast===false?"local":"broadcast";
    $("gridGate").value=run.physical_p??.00002;
    $("gridSWAP").value=run.swap_p??"";
    $("gridDecoder").value=run.logic_p??.0000002;
    $("gridWire").value=run.p??.012;
    for(const id of ["gridLevel","gridSource","gridSide"])$(id).onchange=hint;
    $("gridSlots").oninput=$("gridSWAP").oninput=hint;
    $("gridAuto").onclick=()=>{$("gridSWAP").value="";hint()};
    $("gridLayout").onchange=()=>submit(null,true);
    $("gridForm").onsubmit=submit;
    $("gridCancel").onclick=cancel;
    hint();
  }
  function initial(run){
    $("gridPhysical").hidden=false;
    $("gridTiming").open=false;
    delete $("details").dataset.widths;
    $("details").textContent=run.side+" × "+run.side+" cells · "+run.slots+" slots each";
    const st=run.stats;
    $("note").textContent=fmt(st.quantum_faults)+" quantum faults · "+fmt(st.logic_faults)+
      " decoder and measurement faults · "+fmt(st.classical_faults)+" protected pin circuit faults · "+
      run.errors.wire_flips+" wire flips · "+run.errors.command_errors+" changed commands";
    end=run.ticks-1;
    const i=Math.min(run.events.length-1,Math.max(run.setup,run.events.findIndex((e,j)=>j>=run.setup&&e.kind==="exchange")));
    return run.events[i]?.tick??0;
  }
  function changed(){
    const t=time;
    const changes=r.events.filter(e=>e.kind==="exchange"&&["primary","remote"].some(dir=>
      e[dir+"_fix"].some((b,k)=>b!==e[dir+"_ideal"][k])));
    const e=changes.find(e=>e.tick>t)??changes[0];
    if(!e)return;
    faultTrail.clear();
    const groups=r.physical[e.tick].filter(g=>g.kind==="measure");
    for(const dir of ["primary","remote"]){
      const axis=e[dir+"_fix"].findIndex((b,k)=>b!==e[dir+"_ideal"][k]);
      if(axis<0)continue;
      const group=groups.find(g=>g.dir===dir&&g.regs[1-axis].meter.ideal!==g.regs[1-axis].meter.decoded);
      seek(e.tick);
      if(group)gridPhysical.report(dir,group.hop,axis);
      status(`Tick ${e.tick} · ${dir} ${axis?"Z":"X"} correction changed from ${e[dir+"_ideal"][axis]} to ${e[dir+"_fix"][axis]}. Applied at tick ${e.tick+r.slots}.`);
      break;
    }
  }
  async function submit(event,switching=false){
    event?.preventDefault();
    if(busy||mode!=="grid")return;
    const previous=r,t=time;
    const mark=switching&&physical()?gridPhysical.bookmark():null;
    if(switching&&$("gridForm").reportValidity?.()===false){
      $("gridLayout").value=r.broadcast===false?"local":"broadcast";
      return;
    }
    pause();
    lock(true);
    try{
      const input=source();
      const options={device:"grid",circuit:[`QUBITS ${input.n}`,...input.circuit].join("\n"),
        side:Number($("gridSide").value),
        slots:$("gridSlots").value===""?null:Number($("gridSlots").value),
        seed:$("gridSeed").value===""?(switching?r.seed:crypto.getRandomValues(new Uint32Array(1))[0]):Number($("gridSeed").value)};
      Object.assign(options,{levels:Number($("gridLevel").value),
        broadcast:$("gridLayout").value==="broadcast",physical_p:Number($("gridGate").value),
        swap_p:$("gridSWAP").value===""?"auto":Number($("gridSWAP").value),
        logic_p:Number($("gridDecoder").value),p:Number($("gridWire").value)});
      const keepSeed=$("gridSeed").value!=="";
      status("Compiling physical ribbons and sampling faults…");
      const result=await browserEngine.run(options,status);
      if(mode!=="grid"||previous!==r)return;
      const programs=recordings.grids;
      if(last)delete programs[last];
      last=`Live · ${result.side} × ${result.side} · ${"L"+result.levels} · Seed ${result.seed}`;
      programs[last]=result;
      saved.grids=Object.keys(programs).indexOf(last);
      selectView("grid",true);
      if(keepSeed)$("gridSeed").value=result.seed;
      if(switching&&input===previous&&result.physical){
        seek(Math.min(t,end));
        if(mark)gridPhysical.resume(mark);
      }
      status(`Seed ${result.seed} · Physical noise sampled on the compiled grid.`);
    }catch(e){
      if(mode!=="grid"||previous!==r)return;
      if(switching)$("gridLayout").value=r.broadcast===false?"local":"broadcast";
      if(e.name==="AbortError")status("Run cancelled. The previous trace is unchanged.");
      else status(e.message||String(e),true);
    }finally{lock(false)}
  }
  return {setup,cancel,physical,index,initial};
})();
