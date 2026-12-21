// Rebuild sampled §6 groups in isolation. Check physical frames, addresses
// and station timing without expanding all 1D SWAPs at the higher levels.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const path=require("node:path");
const encoder=JSON.parse(fs.readFileSync(0,"utf8"));
const src=["extraction","line","compiled"].map(name=>
  fs.readFileSync(path.join(__dirname,"../php/web",name+".js"),"utf8")).join("\n");
const {compileGridGroup}=vm.runInNewContext(src+"\n({compileGridGroup})");

function replay(kind,regs,bits){
  const g=compileGridGroup({lanes:1,levels:0},{kind,regs,bits},encoder);
  assert.equal(g.failures.length,0,g.failures.join("\n"));
  return g;
}
// A fault on the first arm during interleaving propagates through the
// transversal CX. Its display date stays at its actual SWAP.
const raw="a:h:0:X",swap={raw,x:8,phase:2,leaf:0,rail:0};
const bell=replay("bell",[{name:"a",faults:[raw],swaps:[swap],after:[1,0]},
                          {name:"b",after:[1,0]}]);
assert.equal(bell.value(0,8+1/3),1);
assert.equal(bell.value(0,8+2/3),2);
assert.equal(bell.value(5,10),2);
assert.equal(bell.faults[0].x,8);
const m=replay("measure",[
  {name:"a",input:[1,0],meter:{coupled:[1,1],word:1,decoded:1}},
  {name:"b",input:[0,1],faults:["b:measure:0:X"],meter:{coupled:[1,1],word:0,flips:1,decoded:0}}
]);
assert.equal(m.value(0,11),6);
assert.equal(m.value(5,11),5);
assert.equal(m.live,0);
replay("S",[{name:"d",input:[1,0],after:[1,1]}]);
// Logical X leaves the relative frame unchanged. The disabled Z is noisy.
const fix=replay("fix",[{name:"d",input:[1,0],faults:["d:fix.z:0:Z"],after:[1,1]}],[1,0]);
assert.equal(fix.value(1,2),6);
assert.equal(fix.value(1,4),5);
assert.equal(fix.faults.length,1);

const blank={word:0,repair:0,decoded:0,coupled:[0,0]};
const kinds=["mem","prepare","H","S","T","CS","bell","measure","read","fix"];
for(const broadcast of [false,true])for(let levels=0;levels<=4;levels++)for(const kind of kinds){
  const n=7**levels,blocks=["CS","bell","measure"].includes(kind)?2:1;
  const regs=Array.from({length:blocks},(_,i)=>({name:"r"+i,before:[0,0],after:[0,0],
    meter:blank,recovery:[blank,blank],injections:[blank,blank]}));
  const checks=[];
  const line=compileGridGroup({levels,lanes:n,broadcast},{kind,regs,bits:[1,0]},encoder,
    (g,b,site,wire,index)=>{
      if(site.endsWith("logic"))return;
      const leaf=Math.floor(wire%g.block/g.pitch),rail=wire%g.pitch;
      if(leaf!==0&&leaf!==n-1&&leaf!==n/7)return;
      const x=Math.floor(g.at),p=Math.max(1,Math.round(3*(g.at-x)));
      checks.push([x,p,b,leaf,rail,site.endsWith("measure")?null:site,index]);
    });
  assert.equal(line.failures.length,0,line.failures.join("\n"));
  if(kind==="S")assert.ok(line.parts.some(p=>p.op===(levels%2?"S†":"S")&&p.b===null));
  if(kind==="CS"){
    const pulses=line.parts.filter(p=>p.op==="S"||p.op==="S†").map(p=>p.op);
    assert.equal(pulses.join(),levels%2?"S†,S†,S":"S,S,S†");
  }
  if(kind==="fix"){
    for(const p of line.parts.filter(p=>p.logical)){
      for(let j=0;j<n;j++)assert.equal(line.value(p.a+j*p.step,p.gate),p.op==="X"?6:5);
    }
  }
  console.log(JSON.stringify({levels,kind,broadcast,width:line.width,count:line.quantumSwaps,
    local:line.localWidth,fast:line.fastWidth,checks}));
}
