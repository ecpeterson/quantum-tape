// A browser run uses the same Python compiler, gates and seeded noise
// model as the CLI. Keep the latest live result of each wiring choice.
const live = (()=>{
  let busy=false;
  const last={};
  function setup(run){
    $("simulate").hidden=!run;
    if(!run) return;
    $("simLevel").value=run.levels;
    $("simLayout").value=run.broadcast?"broadcast":"local";
    $("simGate").value=run.physical_p;
    $("simSwap").value=run.swap_p??"";
    $("simLogic").value=run.logic_p;
    $("simWire").value=run.p;
    if($("simSeed").value!=="")$("simSeed").value=run.seed;
    const level=()=>Number($("simLevel").value);
    const layout=()=>run.layouts?.[$("simLayout").value];
    const volume=()=>(layout()?.swaps??run.swap_counts)?.[level()];
    function estimate(){
      const count=volume(),p=$("simSwap").value,expected=count*Number(p);
      const plan=layout(),L=level();
      let reduction="";
      $("simDepth").innerHTML="";
      if(plan){
        const memory=plan.memory[L],local=run.layouts.local;
        const fewer=100*(1-count/local.swaps[L]);
        $("simDepth").innerHTML=(fewer>0?
          `Memory · ${fmt(local.memory[L])} → <b>${fmt(memory)} stations per visit</b>`:
          `Memory · ${fmt(memory)} stations per visit`);
        if(fewer>0)reduction=` (${fewer.toFixed(1)}% fewer per shot)`;
      }
      $("simMatch").hidden=!count;
      $("simBudget").classList.toggle("danger",expected>150000);
      $("simBudget").textContent=!count?"":p===""?"Incoming moves only at Gate p. Set SWAP p to include all 1D links.":
        `${fmt(count)} live quantum SWAPs${reduction} · ${expected>0&&expected<.001?"<0.001":fmt(Number(expected.toPrecision(3)))} expected SWAP faults`;
    }
    $("simMatch").onclick=()=>{
      $("simSwap").value=Number((12/volume()).toPrecision(2));
      estimate();
    };
    $("simSwap").oninput=$("simLevel").onchange=estimate;
    $("simLayout").onchange=async()=>{
      estimate();
      await simulate(true);
      // On failed validation, a rejected shot or cancellation the old
      // recording stays on screen. Leave edited rates intact for retry.
      if(mode==="system"&&r===run){
        $("simLayout").value=run.broadcast?"broadcast":"local";
        estimate();
      }
    };
    estimate();
    if(!busy) message(browserEngine.offline?"Runs locally in this tab.":"First run downloads the pinned Python runtime. Circuit data stays in this tab.");
  }
  function message(msg,error=false){
    $("simStatus").textContent=msg;
    $("simStatus").classList.toggle("danger",error);
  }
  function lock(value){
    busy=value;
    $("simRun").hidden=value;
    $("simCancel").hidden=!value;
    for(const id of ["simGate","simSwap","simMatch","simWire","simLogic","simSeed","simLevel","simLayout","example"]) $(id).disabled=value;
  }
  function install(result){
    const programs=recordings.systems;
    let name=Object.keys(programs).find(key=>programs[key]===result);
    if(!name){
      const key=result.broadcast?"Fast wires":"Local relays";
      if(last[key])delete programs[last[key]];
      name=`Live · ${key} · L${result.levels} · Seed ${result.seed}`;
      last[key]=name;
      programs[name]=result;
    }
    saved.systems=Object.keys(programs).indexOf(name);
    selectView("system",true);
  }
  function program(run){
    return [`QUBITS ${run.n}`,...run.circuit].join("\n");
  }
  // Physical SWAP addresses belong to just one layout. Reuse a complete
  // matching recording or resample the entire circuit with the same seed.
  function recorded(options){
    const keys=["seed","levels","physical_p","swap_p","logic_p","p","broadcast"];
    return Object.values(recordings.systems).find(run=>
      keys.every(k=>run[k]===options[k])&&program(run)===options.circuit&&
      JSON.stringify(run.forced_faults??[])===JSON.stringify(options.faults));
  }
  async function simulate(switching){
    if(busy||mode!=="system")return;
    if(switching&&$("simulate").reportValidity?.()===false)return;
    const previous=r;
    const wiring=$("simLayout").value==="broadcast"?"Fast wires":"Local relays";
    let result;
    pause();
    lock(true);
    try{
      const seed=$("simSeed").value!==""?Number($("simSeed").value):
        switching?r.seed:crypto.getRandomValues(new Uint32Array(1))[0];
      const options={circuit:program(r),seed,
        broadcast:$("simLayout").value==="broadcast",
        levels:Number($("simLevel").value),physical_p:Number($("simGate").value),
        swap_p:$("simSwap").value===""?null:Number($("simSwap").value),
        logic_p:Number($("simLogic").value),p:Number($("simWire").value)};
      if(switching)options.faults=r.forced_faults??[];
      const progress=text=>message(switching?`Switching to ${wiring} · ${text}`:text);
      progress("Starting simulation…");
      result=(switching&&recorded(options))||await browserEngine.run(options,progress);
    }catch(err){
      if(mode!=="system"||previous!==r)return;
      if(err.name==="AbortError") message("Run cancelled. The previous trace is unchanged.");
      else message(err.message||String(err),true);
      return;
    }finally{lock(false)}
    if(mode!=="system"||previous!==r)return;
    const position=switching&&atlas.bookmark();
    install(result);
    if(position)atlas.resume(position);
    const swaps=result.swap_p==null?"":`${fmt(result.stats.swap_faults)} SWAP faults · `;
    message(`${wiring} · Seed ${result.seed} · ${swaps}${fmt(result.stats.recoveries)} recoveries · Readout ${result.output||"—"}`);
  }
  function submit(event){
    event.preventDefault();
    return simulate(false);
  }
  function cancel(){
    if(busy) browserEngine.cancel();
  }
  return {setup,submit,cancel,install};
})();

