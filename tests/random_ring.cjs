// Run the actual gallery scripts. A single virtual timer advances one tick at a time.
const fs=require("node:fs"), assert=require("node:assert/strict"), vm=require("node:vm");
const html=fs.readFileSync(0,"utf8");
const [data,source]=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const elements=new Map();
function element(key){
  if(!elements.has(key)) elements.set(key,{
    dataset:{},children:[],classList:{toggle(){}},replaceChildren(){},
    setAttribute(){},querySelectorAll(){return []}
  });
  return elements.get(key);
}
element("data").textContent=data;
element("speed").value="1×";
assert.doesNotMatch(html,/id="(?:rbPlay|microPlay|autoFault|gridLogical|plot)"/);
let pending=null;
const context=vm.createContext({
  assert,Option:function(text,value){this.value=value},matchMedia:()=>({matches:false}),
  document:{getElementById:element,querySelector:element,querySelectorAll(){return []},addEventListener(){}},
  setTimeout(fn,ms){
    assert.equal(pending,null);
    assert.equal(ms,310);
    return pending=fn;
  },
  clearTimeout(fn){if(pending===fn)pending=null},
  pulse(){assert.ok(pending);const fn=pending;pending=null;fn()}
});
vm.runInContext(source,context);
vm.runInContext("("+verify.toString()+")()",context);

function verify(){
  function checkView(){
    assert.ok($("program").innerHTML.length&&$("inspector").innerHTML.length);
    assert.doesNotMatch($("program").innerHTML+$("inspector").innerHTML,/NaN|undefined|Infinity/);
  }

  // Compare each pass with the Python recording at the boundaries where
  // data, ancilla, measured words and decoder decisions were saved.
  function checkRecovery(e){
    for(let i=0;i<scope.steps.length;i++){
      seekRecovery(i);
      assert.equal(time,e.tick);
      assert.equal(scope.at,i);
      checkView();
      const s=scope.steps[i],p=e.recovery[s.k];
      if(s.stage==="arrival"&&!s.preFault) assert.deepEqual(s.frame,e.before.map(Number));
      if(s.stage==="prepare"&&s.i===21) assert.deepEqual(s.anc,p.prepared.map(Number));
      if(s.stage==="couple"&&s.i===6){
        assert.deepEqual(s.frame,p.data.map(Number));
        assert.deepEqual(s.anc,p.coupled.map(Number));
      }
      if(s.stage==="measure"&&s.i===6){
        assert.equal(s.reading.record,Number(p.word));
        assert.equal(s.reading.actual,Number(p.word)^Number(p.flips??0));
      }
      if(s.stage==="locate"){
        const check=e.checks[s.k][0];
        assert.equal(s.nodes[0].syndrome,check.syndrome);
        assert.equal(s.nodes[0].change,check.correction);
      }
      if(s.stage==="repair") assert.deepEqual(s.frame,p.after.map(Number));
    }
    assert.equal(scope.steps.at(-1).stage,"result");
    assert.deepEqual(scope.steps.at(-1).frame,e.after.map(Number));
  }

  function checkHit({q,e,raw}){
    assert.equal(time,e.tick);
    assert.equal(follow.q,q);
    assert.equal(scope.visit,e);
    assert.equal(scope.hit.raw,raw);
    const register=raw.split(":")[0], target=e.parallel?.[register]??e;
    assert.equal(scope.target,target);
    assert.equal(scope.peer,target!==e);
    assert.equal(scope.at,scope.hitAt);
    const s=scope.steps[scope.at];
    for(const [key,value] of Object.entries(scope.hit.info.where)) assert.equal(s[key],value,raw);
    assert.ok($("inspector").innerHTML.includes(raw));
    checkView();
  }

  assert.equal(mode,"system");
  assert.deepEqual(Object.values(recordings.systems).map(s=>s.seed),[7,8,9]);
  // At t22 the prepared Z-check ancilla has a Y. Its X propagates to
  // lane 0 and its Z induces a spurious repair, both cleared at t23.
  assert.equal(time,22);
  assert.equal(scope.hit.raw,"q12:z.prepare:0:Y");
  assert.deepEqual(scope.steps[scope.at-1].anc,[0,0]);
  assert.deepEqual(scope.steps[scope.at].anc,[1,1]);
  seekRecovery(scope.at+1);
  assert.deepEqual(scope.steps[scope.at].frame,[1,0]);
  assert.deepEqual(scope.steps.at(-1).frame,[1,1]);
  $("next").onclick();
  assert.equal(time,23);
  assert.equal(follow.q,12);
  assert.deepEqual(scope.steps[0].frame,[1,1]);
  assert.deepEqual(scope.steps.filter(s=>s.stage==="repair").map(s=>s.frame),[[0,1],[0,0]]);
  // The carry button follows a damaged payload even when another slot
  // receives a fault on the next clock tick.
  assert.match($("trail").innerHTML,/No difference survives/);
  seek(24);
  assert.equal($("trail").hidden,true);
  assert.equal(faultTrail.active(r,24),false);
  seek(22);
  assert.match($("trail").innerHTML,/Continues in q12/);
  chooseFault(follow.byTick.get(68)[0]);
  assert.equal(follow.q,1);
  assert.match($("inspector").innerHTML,/data-carry/);
  $("inspector").onclick({target:{closest:()=>({dataset:{carry:""}})}});
  assert.equal(time,69);
  assert.equal(follow.q,1);
  assert.equal(scope.at,0);
  assert.deepEqual(scope.steps[0].frame,[0,16]);
  assert.deepEqual(scope.steps.at(-1).frame,[0,0]);
  switchSlot(0,21);
  $("next").onclick();
  assert.equal(follow.q,0);
  assert.ok(!scope.hit);
  chooseFault(follow.faults[0]);
  assert.equal(follow.q,12);

  for(let ix=0;ix<3;ix++){
    $("example").onchange({target:{selectedIndex:ix}});
    const hits=r.tracks.flatMap((track,q)=>track.flatMap(e=>
      e.faults.filter(raw=>raw.includes(":")).map(raw=>({e,q,raw}))))
      .sort((a,b)=>a.e.tick-b.e.tick||a.q-b.q);
    assert.equal(hits.length,r.stats.quantum_faults+r.stats.logic_faults);
    assert.equal(follow.faults.length,hits.length);
    chooseFault(follow.faults[0]);
    for(const [id,hit] of hits.entries()){
      checkHit(hit);
      checkRecovery(scope.target);
      if(scope.peer){
        chooseRegister(hit.e.register);
        assert.equal(scope.target,hit.e);
      }
      $("sequence").onclick({target:{closest:()=>({dataset:{hit:String(id)}})}});
      checkHit(hit);
      $("fault").onclick();
    }
    checkHit(hits[0]); // wraps, including two distinct faults at t85 in seed 8
    // Play uninterrupted across every event, including faults and repairs.
    seek(0);
    $("play").onclick();
    for(let tick=0;tick<r.elapsed;tick++){
      checkView();
      assert.equal(time,tick);
      assert.equal(running,tick<end);
      assert.equal(scope.visit,r.tracks[follow.q][time-follow.q]);
      if(running)pulse();
    }
    assert.equal(time,r.elapsed-1);
  }
}
