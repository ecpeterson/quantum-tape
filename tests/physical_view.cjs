// Offline checks of the physical inspector and extraction steps. No browser or JS packages.
const fs=require("node:fs"), assert=require("node:assert/strict"), vm=require("node:vm");
const html=fs.readFileSync(0,"utf8");
const [data,source]=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const elements=new Map();
function element(key) {
  if(!elements.has(key)) elements.set(key,{
    dataset:{},children:[],classList:{toggle(){}},replaceChildren(){},
    setAttribute(){},querySelectorAll(){return []}
  });
  return elements.get(key);
}
element("data").textContent=data;
const context=vm.createContext({assert,Option:function(text,value){this.value=value},clearTimeout,
  document:{getElementById:element,querySelector:element,querySelectorAll(){return []},addEventListener(){}}});
vm.runInContext(source,context);
vm.runInContext(`
  assert.equal(mode,"system");
  assert.equal(scope.tick,38);
  assert.equal(time,38);
  assert.equal(scope.at,1);
  assert.equal(scope.steps[scope.at].stage,"arrival");
  assert.equal(scope.steps.find(s=>s.stage==="locate").nodes[0].syndrome,1);
  assert.ok(faultTrail.active(r,38));
  assert.match($("trail").innerHTML,/affected wires/);
  assert.equal(scope.steps.length,97);
  assert.deepEqual(scope.steps[0].frame,[0,0]);
  assert.deepEqual(scope.steps[1].frame,[1,1]);
  const repairs=scope.steps.filter(s=>s.stage==="repair");
  assert.deepEqual(repairs.map(s=>s.frame),[[0,1],[0,0]]);
  assert.deepEqual(repairs.map(s=>s.reading.record),[0x32,0x4a]);
  assert.deepEqual(scope.steps.filter(s=>s.k===0&&s.stage==="measure").map(s=>s.reading.count),
                   [8,4,2,1,1,1,1]);
  seekRecovery(scope.steps.findIndex(s=>s.stage==="prepare"));
  assert.equal(scope.steps[scope.at].stage,"prepare");
  seekRecovery(scope.at+1);
  assert.equal(scope.steps[scope.at].i,1);
  assert.equal(time,38);
  switchSlot(1,58);
  seekRecovery(65);
  assert.equal(time,58);
  assert.equal(scope.tick,58);
  assert.equal(scope.at,65);
  assert.equal(scope.tick,58);
  assert.equal(follow.q,1);

  for(let ix=0;ix<Object.keys(recordings.systems).length;ix++){
    $("example").onchange({target:{selectedIndex:ix}});
    if(!r.levels){
      assert.equal(mode,"system");
      assert.equal(scope.steps.length,0);
      continue;
    }
    const track=r.tracks[0], first=track.find(e=>e.faults.length);
    const e=first??track[0];
    for(const group of new Set([0,r.lanes/7-1])){
      seek(e.tick,null,{slot:0,group});
      for(let t=0;t<scope.steps.length;t++){
        seekRecovery(t);
        assert.equal(time,e.tick);
        assert.doesNotMatch($("inspector").innerHTML,/NaN|undefined/);
        const s=scope.steps[t];
        if(s.stage==="prepare"&&s.i===0&&ix===3&&group===0&&s.k===0){
          // Z on the plus input to a level-one encoder changes it to minus.
          assert.equal(s.states[0],"-");
        }
        if(s.stage!=="locate") continue;
        const node=s.nodes[s.level], check=e.checks[s.k].find(c=>c.level===s.level+1&&c.group===node.group);
        assert.equal(node.syndrome,check?.syndrome??0);
        assert.equal(node.change,check?.correction??0);
        if(check) {
          assert.equal(node.word,check.input);
          assert.equal(node.output,check.bit);
        }
        if(ix===2&&s.k===0){
          assert.equal(node.syndrome,1);
          assert.equal(node.chains[0][0].fault,1);
          assert.equal(parity(node.word,rows[0]),0);
        }
      }
      const last=scope.steps.at(-1);
      assert.deepEqual(last.frame,localPair(e.after,group));
      if(r.levels>1){
        $("laneGroup").onchange({target:{value:0}});
        assert.equal(follow.group,0);
        assert.equal(scope.steps[scope.at].stage,"result");
      }
    }
  }
`,context);


