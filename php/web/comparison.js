// Compare one actual circuit on both physical layouts. A matching source
// gate is a better navigation target than an equal tick on unequal clocks.
const comparisonView=(()=>{
  let grid,tape,name,loading;
  const paired=run=>!!run&&(run===grid||run===tape);
  const entry=run=>programView.schedule(run).gates.find(g=>g.op==="CS");
  function install(){
    const pair=recordings.match;
    if(!pair)return;
    ({grid,name}=pair);
    // Store a small menu entry until the user needs the long replay.
    tape={n:grid.n,circuit:grid.circuit};
    recordings.systems[name]=tape;
    recordings.grids[name]=grid;
    saved.grids=Object.keys(recordings.grids).indexOf(name);
    $("openMatch").hidden=false;
    $("openMatch").onclick=()=>open("grid");
  }
  async function expand(){
    const data=recordings.match.tape_gzip;
    const bytes=Uint8Array.fromBase64?Uint8Array.fromBase64(data):Uint8Array.from(atob(data),ch=>ch.charCodeAt(0));
    const stream=new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    tape=await new Response(stream).json();
    recordings.systems[name]=tape;
    delete recordings.match.tape_gzip;
  }
  function firstExchange(){
    const cs=entry(grid);
    return grid.events.find(e=>e.kind==="exchange"&&e.tick>=cs.start&&e.tick<cs.first)?.tick??cs.first;
  }
  function initial(run){
    return run===grid?firstExchange():entry(run).first;
  }
  function equivalent(run,t){
    const plan=programView.schedule(run);
    if(run===grid)return plan.gates.find(g=>g.start<=t&&t<g.end);
    // On the tape, the route to the CS spans many idle laps.
    const direct=plan.gates.find(g=>g.first===t);
    if(direct)return direct;
    if(run.comparison_steps.some(s=>s.start<=t&&t<s.end))return entry(run);
    return plan.order.findLast(g=>g.first<=t);
  }
  async function open(next,lens="device1d",target){
    pause();
    const from=r,gate=paired(from)&&equivalent(from,time);
    if(next==="system"&&!tape.tracks){
      const status=$("matchStatus");
      status.hidden=false;
      status.textContent="Opening the full tape recording…";
      try{
        loading??=expand();
        await loading;
      }catch(error){
        loading=null;
        status.textContent="Could not unpack the tape recording. "+error.message;
        $("example").selectedIndex=saved[group()];
        return;
      }
      status.hidden=true;
      if(r!==from)return;
    }
    const run=next==="grid"?grid:tape,key=next==="grid"?"grids":"systems";
    const to=gate&&programView.schedule(run).gates[gate.i];
    if(target==="bell")lastTick.set(grid,firstExchange());
    else if(target==="cs")lastTick.set(run,entry(run).first);
    else if(to)lastTick.set(run,to.first);
    saved[key]=Object.keys(recordings[key]).indexOf(name);
    selectView(next);
    if(next==="system"){
      atlas.select(lens);
      const selected=programView.schedule(run).gates.find(g=>g.first===time);
      if(selected&&lens!=="signals")switchSlot(selected.slot,time);
    }
  }
  function show(run){
    const host=$("comparison");
    if(!host)return;
    const active=paired(run);
    host.hidden=!active;
    $("openMatch").hidden=!grid||active;
    if(mode==="grid")$("gridTiming").hidden=active;
    if(!active)return;
    const a=recordings.match.tape;
    const b={setup:grid.setup_ticks,total:grid.ticks,ticks:grid.ticks,
      routing_swaps:grid.grid_routing_swaps,
      physical_swaps:grid.stats.quantum_swaps,cs:entry(grid).first};
    function row(label,data,mode,selected){
      const bar=(key,n)=>`<i class="${key}" style="width:${100*n/a.total}%"></i>`;
      return `<button type="button" data-match="${mode}" aria-current="${selected}" title="Open the requested CS at tick ${data.cs}">
        <strong>${label}</strong>
        <span class="matchBar">${bar("init",data.setup)}${bar("work",data.ticks-data.setup)}${bar("drain",data.total-data.ticks)}</span>
        <b>${fmt(data.total)}</b><b>${fmt(data.routing_swaps)}</b><span>${fmt(data.physical_swaps)}</span>
        <span>CS · t ${data.cs} ↗</span></button>`;
    }
    const saving=(100*(1-b.total/a.total)).toFixed(1);
    host.innerHTML=`<div class="matchHeading">
      <strong>Same program · ${grid.n} slots · L${grid.levels} · Seed ${grid.seed}</strong>
      <span>${saving}% fewer logical ticks on the grid</span></div>
      <div class="matchRows"><div class="matchLabels"><span>Layout</span>
        <span class="matchKey"><i class="init"></i>Setup <i class="work"></i>Program <i class="drain"></i>Drain</span>
        <span>Ticks</span><span>Routing SWAPs</span><span>Physical SWAPs</span><span>Jump to gate</span></div>
        ${row("§5 Tape",a,"system",run===tape)}
        ${row("§6 Grid",b,"grid",run===grid)}</div>
      <div class="matchNote"><span>On the tape q5 moves four places each way. On the grid q5 and q1 exchange by teleportation, placing q5 beside q0.</span>
        <button data-match="bell">See the transfer · t ${firstExchange()}</button></div>
      <details><summary>What the counts include</summary>
        <p>The tape issues ${fmt(a.ticks)} symbols including ${a.setup} for setup, then drains for ${a.total-a.ticks} ticks.
        The grid spends ${b.setup} ticks initializing and ${b.total-b.setup} on the program, including addresses, Bell measurements and corrections.
        The clocks can have different durations. The grid also needs Bell ancillas and fast classical links.</p>
        <p>Routing SWAPs move logical states into position and restore them. Physical SWAPs count individual transfers carrying a live qubit inside the compiled 1D circuits.
        Both shots use fast wires with the same probabilities per location. Gate ${grid.physical_p}, decoder ${grid.logic_p}, SWAP ${grid.swap_p}, external wire ${grid.p}.
        Noise is sampled separately. Measurements can differ.</p>
        <p>Both ideal circuits give 00 and 10 with probability ⅛ each, and 01 and 11 with probability ⅜ each (q0 then q5).
        Each replay shows one shot.</p></details>`;
    host.onclick=e=>{
      const dest=e.target.closest("[data-match]")?.dataset.match;
      if(dest)return open(dest==="bell"?"grid":dest,"device1d",dest==="bell"?"bell":"cs");
    };
  }
  return {install,show,open,paired,initial};
})();
