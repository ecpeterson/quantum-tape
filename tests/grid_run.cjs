// Exercise both recorded comparisons and the exported §6 form in its real worker.
const fs=require("node:fs"),assert=require("node:assert/strict"),vm=require("node:vm");
const html=fs.readFileSync(0,"utf8");
const [data,source]=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const elements=new Map();
function el(id){
  if(!elements.has(id))elements.set(id,{classList:{toggle(){}},setAttribute(){},replaceChildren(){},
    addEventListener(name,fn){this[name]=fn},
    dataset:{},children:[],value:"",querySelectorAll:()=>[]});
  return elements.get(id);
}
el("data").textContent=data;
const embedded=html.match(/id="pythonRuntime" data-offline="(true|false)">([^<]+)<\/div>/);
el("pythonRuntime").textContent=embedded[2];
el("pythonRuntime").dataset.offline=embedded[1];
const env=vm.createContext({...require("./browser_engine.cjs"),assert,clearTimeout,console,
  crypto:require("node:crypto").webcrypto,
  Option:function(){},document:{getElementById:el,querySelectorAll:()=>[],addEventListener(){}}});
vm.runInContext(source,env);
vm.runInContext("("+verify.toString()+")()",env).catch(e=>{console.error(e);process.exitCode=1});

async function verify(){
  const submit=()=>$("gridForm").onsubmit({preventDefault(){}});
  function verifyReports(){
    for(const event of r.events){
      if(event.kind!=="exchange")continue;
      const {routes}=gridFeedback.circuit(r,event);
      assert.equal(routes.length,4);
      for(const route of routes){
        assert.equal(route.value,event[route.dir+"_fix"][route.axis]);
        assert.equal(route.columns.length,1+Math.ceil(Math.log2(r.side)));
        assert.equal(route.reports.length,event.path.length-1);
        assert.equal(route.due,event.tick+r.slots);
      }
    }
  }
  try{
    assert.equal(mode,"grid");
    assert.equal($("gridForm").hidden,false);
    assert.match($("gridProgram").textContent,/CS 0 35/);
    assert.match($("gridComparison").innerHTML,/Grid uses 29,040 fewer/);
    verifyReports();
    $("example").onchange({target:{selectedIndex:1}});
    assert.match($("gridProgram").textContent,/CS 34 35/);
    assert.match($("gridComparison").innerHTML,/Tape uses 216 fewer/);
    $("example").onchange({target:{selectedIndex:0}});
    $("gridSide").value="2";
    $("gridSide").onchange();
    assert.equal($("gridSlots").placeholder,"Auto · 9");
    if(!browserEngine.offline)return;
    const prior=r;
    $("gridSeed").value="7";
    const running=submit();
    $("gridCancel").onclick();
    await running;
    assert.equal(r,prior);
    assert.match($("gridStatus").textContent,/cancelled/);
    $("gridSlots").value="4";
    await submit();
    assert.equal(r,prior);
    assert.match($("gridStatus").textContent,/9 to 64/);
    $("gridSide").value="3";
    await submit();
    assert.equal(JSON.stringify(r),JSON.stringify(prior));
    assert.equal(Object.keys(recordings.grids).length,3);
    recordings.systems={source:{n:2,circuit:["H 0","T 0","M 0"]}};
    selectView("grid",true);
    $("gridSource").value="encoded";
    $("gridSide").value="4";
    $("gridSlots").value="";
    await submit();
    assert.equal(r.n,2,$("gridStatus").textContent);
    assert.equal(r.side,4);
    assert.equal(r.slots,4);
    assert.equal(r.circuit.join(),"H 0,T 0,M 0");
    assert.equal(Object.keys(recordings.grids).length,3);

    // Follow an erroneous measurement from a parity input to its receiver.
    $("example").onchange({target:{selectedIndex:0}});
    $("gridSeed").value="7";
    assert.ok(gridRun.physical(),$("gridStatus").textContent);
    assert.equal(r.stats.quantum_swaps,170928072);
    assert.equal(r.stats.swap_faults,13);
    assert.equal(r.stats.report_changes,3);
    assert.equal(time,239);
    assert.match($("details").innerHTML,/4,176.*1,284/s);
    const action=label=>{
      const gp=$("inspector").innerHTML.match(new RegExp('data-gp="([0-9]+)">'+label))[1];
      $("inspector").click({target:{closest:()=>({dataset:{gp}})}});
    };
    assert.match($("gpDiagram").innerHTML,/ZZ reports · t 239/);
    action("← Address · t 232");
    assert.match($("gpDiagram").innerHTML,/Loading address.*Broadcast at t236/s);
    action("Latch · t 236");
    assert.match($("gpDiagram").innerHTML,/Latched at t236/);
    action("Exchange · t 239");
    assert.equal(time,239);
    $("gpRepair").onclick();
    assert.equal(time,265);
    assert.match($("inspector").innerHTML,/q13 r1 → q13 d1.*qubit · Z → qubit · clean frame/);
    action("Extract");
    assert.match($("inspector").innerHTML,/q13 a1 → q13 d1/);
    action("Measure X");
    assert.match($("inspector").innerHTML,/qubit · Z → bit 1.*0x2f/);
    action("Repair bit");
    assert.match($("inspector").innerHTML,/q13 r1 · lane 9.*bit 1/);
    action("Z pulse");
    $("gridChanged").onclick();
    assert.equal(time,511);
    assert.match($("inspector").innerHTML,/m.i2a d0/);
    assert.match($("inspector").innerHTML,/ideal \/ decoded.*0 \/ 1/);
    action("Input fault · B2");
    assert.match($("inspector").innerHTML,/i1b:swap\.727\.2\.d:0:X/);
    action("Follow i1b d0");
    action("Measure CX");
    assert.match($("inspector").innerHTML,/m.i1b d0 → m.i2a d0/);
    action("ZZ = 1");
    assert.match($("inspector").innerHTML,/0x61/);
    action("Decoded bit");
    assert.match($("inspector").innerHTML,/select &amp; correct/);
    assert.match($("gpOperation").textContent,/M3 reports 1 on R2 instead of 0/);
    $("gpUse").onclick();
    assert.match($("gpOperation").textContent,/R2 wired OR.*1 ∨ 0 ∨ 0 = 1.*ideal 0/);
    for(const [tick,expected] of [[511,/East XOR 1.*1 ⊕ 0 \(pad\) = 1/],
      [511,/East XOR 2.*1 ⊕ 1 = 0/],[511,/Final XOR.*0 ⊕ 0 = 0.*ideal 1/],
      [511,/Slot 3 returns at tick 515/],[515,/F1.*reads 0/],[515,/copy 0/],[515,/X gate on q3 d0 is disabled/]]){
      assert.ok(!$("gpForward").disabled);
      $("gpForward").onclick();
      assert.match($("gpOperation").textContent,expected);
      assert.ok(gridRun.physical());
      assert.equal(time,tick);
    }
    assert.ok($("gpForward").disabled);
    assert.match($("inspector").innerHTML,/q3 f0 → q3 d0.*Pauli is disabled/);
    $("gpBack").onclick();
    assert.equal(time,515);
    assert.match($("inspector").innerHTML,/broadcasts 0/);
    $("gridSeed").value="";
    $("gridLayout").value="local";
    await $("gridLayout").onchange();
    assert.equal(r.broadcast,false,$("gridStatus").textContent);
    assert.equal(r.seed,7);
    assert.equal(time,515);
    assert.match($("inspector").innerHTML,/Correct · primary/);
    assert.ok(r.stats.quantum_swaps>170928072);
    assert.match($("details").innerHTML,/aria-current="true">\s*Local/);
    $("gpSwap").onclick();
    assert.match($("inspector").innerHTML,/:swap\./);
    $("gridLevel").value="2";
    $("gridAuto").onclick();
    $("gridSeed").value="9";
    await submit();
    assert.equal(r.lanes,49,$("gridStatus").textContent);
    assert.ok(r.stats.swap_faults>0);
    assert.ok(r.swap_p<1e-8);
  }finally{browserEngine.cancel()}
}
