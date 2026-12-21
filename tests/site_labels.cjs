// Run with node tests/site_labels.cjs. Generate the same physical records
// that the browser receives without loading a browser or a DOM library.
const assert=require("node:assert/strict");
const {execFileSync}=require("node:child_process");
const fs=require("node:fs"), path=require("node:path"), vm=require("node:vm");
const root=path.resolve(__dirname,"..");
const source=["extraction","sites"].map(name=>
  fs.readFileSync(path.join(root,"php","web",name+".js"),"utf8")).join("\n");
const fixture=JSON.parse(execFileSync(process.argv[2]??"python3",["-c",`
import json
from php.s4_3_gadgets import Gadgets
from php.s4_3_microscope import microscope

def trace(levels, sites):
    faults = ["0:q1:" + site for site in sites]
    g = Gadgets(["q1"], levels=levels, trace=True, faults=faults)
    g.recover(0, trace=True)
    g.loc.finish()
    scheduled = ["q1:" + site for site in sites]
    assert sorted(g.loc.log[0,"q1"]) == sorted(scheduled)
    return dict(register="q1", op="I", before=["0x0", "0x0"],
                recovery=g.last_recovery, faults=scheduled)

one = trace(1, ["x.prepare.encode:0:Z", "x.prepare.encode:17:X", "x.prepare.encode:37:Y",
                "x.prepare:2:Z", "x.ancilla:6:Y", "x.extract:4:Z", "z.measure:6:X",
                "z.ancilla:2:X", "z.extract:1:Y", "x.correct:3:Z", "z.correct:5:X",
                "x.logic:4:X", "z.logic:9:X", "x.logic:26:X", "z.logic:35:X"])
two = trace(2, ["x.prepare.encode:59:X", "z.prepare.encode:93:Y", "z.measure:9:X",
                "x.logic:80:X", "z.logic:252:X", "x.logic:273:X", "z.logic:287:X"])
print(json.dumps(dict(microscope=microscope(), one=one, two=two)))
`],{cwd:root,encoding:"utf8"}));
const context=vm.createContext({recordings:fixture,sequence:n=>Array.from({length:n},(_,i)=>i)});
vm.runInContext(source,context);
const {describeSite,faultStep,extraction}=context;
const one={levels:1,lanes:7}, two={levels:2,lanes:49};
function check(run,e,location,expected){
  const info=describeSite(run,e,location);
  const {steps}=extraction(fixture.microscope,run,e,info.group);
  const s=steps[faultStep(info,steps)];
  assert.ok(s,location);
  for(const [field,value] of Object.entries(expected)){
    assert.equal(s[field],value,location+" · "+field);
  }
  assert.equal(info.direct,expected.stage!=="arrival");
  assert.ok(info.detail && info.title && !/NaN|undefined/.test(info.title+info.detail));
  if(info.direct){
    assert.equal(s.group,info.group);
    if(s.stage==="measure") assert.ok((s.reading.flips>>s.i)&1);
    if(s.stage==="xor") assert.equal(s.xor.fault,1);
    if(s.stage==="locate") assert.ok((BigInt(s.nodes[s.level].noise)>>BigInt(info.index%36))&1n);
  }
  return info;
}
const cases1=[
  ["prepare",0,0],["prepare",0,7],["prepare",0,17],["prepare",0,21],
  ["couple",0,6],["couple",0,4],["measure",1,6],["couple",1,2],["couple",1,1],
  ["repair",0],["repair",1],["xor",0,1,1],
  ["locate",1,undefined,undefined,0],["locate",0,undefined,undefined,0],["locate",1,undefined,undefined,0]
];
const labels=fixture.one.faults.map((location,i)=>{
  const [stage,k,j,row,level]=cases1[i];
  return check(one,fixture.one,location,{stage,k,i:j,row,level});
});
assert.equal(labels[1].title,"X on ancilla 4");
assert.equal(labels[1].detail,"X check · encoder CNOT 6 → 4");
assert.equal(labels[2].lane,0);
assert.equal(labels[5].detail,"X check · CNOT d4 → a4");
assert.equal(labels[8].detail,"Z check · CNOT a1 → d1");
assert.equal(labels[6].kind,"measurement");
assert.equal(labels[11].title,"XOR output flipped");
assert.match(labels[12].title,/AND/);
assert.match(labels[13].title,/Correction/);
assert.match(labels[14].title,/Parity/);

// A delayed SWAP points at the same compact encoder step while carrying
// its own physical station, layer and home lane in the display.
const transferred=describeSite(one,fixture.one,fixture.one.faults[1],
  {x:93,phase:2,leaf:4,rail:2});
assert.equal(transferred.title,"SWAP · X on a4");
assert.match(transferred.detail,/93.*94.*x\.prepare\.encode:17:X/);
assert.deepEqual(transferred.where,labels[1].where);

// A level-two CNOT 42 → 28 precedes the local encoder for lanes 28–34.
const outer=check(two,fixture.two,fixture.two.faults[0],{stage:"prepare",i:0,k:0,group:4});
assert.equal(outer.lane,28);
assert.match(outer.detail,/L2.*42 → 28/);
check(two,fixture.two,fixture.two.faults[1],{stage:"prepare",i:5,k:1,group:0});
check(two,fixture.two,fixture.two.faults[2],{stage:"measure",i:2,k:1,group:1});
check(two,fixture.two,fixture.two.faults[3],{stage:"xor",i:2,k:0,row:2,group:2});
for(const location of fixture.two.faults.slice(4)) check(two,fixture.two,location,{stage:"locate",level:1});

// Transport, unrelated registers, opaque control changes and magic gates
// all land at the physical input after any special pre-fault frame.
const pre={...fixture.one,op:"H",faults:["q1:gate:2:X"]};
const input={stage:"arrival",preFault:undefined};
for(const location of ["q1:gate:2:X","T1:x.logic:3:X","q1:move1:2:Z","H1:move2:5:Y",
  "T1:magic.encode:17:Y","meter:logic:2:X","q1:enter.CS.a.2:1:Y",
  "q1:exit.T:2:X","meter:measure:3:X","CS.b1:tdg.measure:1:X","CS.a1:cx1:4:Z",
  "Control T → H","H switch off","pins:route.H.2:4:X"]){
  check(one,pre,location,input);
}
assert.equal(faultStep(describeSite(one,pre,"q1:gate:2:X"),[]),0);
// Walk the complete four-level address space independently in forward
// circuit order. Every CNOT has a separate output location on both wires.
const big={levels:4,lanes:2401};
let cursor=big.lanes;
for(let level=4;level>=1;level--){
  const stride=7**(level-1);
  for(let start=0;start<big.lanes;start+=7*stride){
    fixture.microscope.encoder.forEach((gate,j)=>{
      for(const output of gate.slice(1)){
        const d=describeSite(big,pre,"q1:x.prepare.encode:"+(cursor++)+":Z");
        assert.equal(d.lane,start+stride*output);
        assert.equal(d.group,Math.floor(d.lane/7));
        assert.equal(d.where.i,level===1?j+1:0);
      }
    });
  }
}
assert.equal(cursor,18001);
cursor=0;
for(let level=0;level<4;level++){
  const span=7**level;
  for(let group=0;group<343;group+=span){
    for(let gate=0;gate<36;gate++){
      const d=describeSite(big,pre,"q1:z.logic:"+(cursor++)+":X");
      assert.ok(d.group>=group && d.group<group+span);
      assert.equal(d.where.k,1);
      assert.equal(d.where.stage,level===0 && gate<9?"xor":"locate");
      assert.equal(d.where.level??0,level);
    }
  }
}
assert.equal(cursor,14400);
console.log("Site labels and physical jumps passed");
