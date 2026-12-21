// Replay actual §6 trajectories. The browser's gate-by-gate checks cover
// intermediate frames. Verify the retimed physical outputs independently.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const path=require("node:path");
const {encoder,runs}=JSON.parse(fs.readFileSync(0,"utf8"));
const src=["extraction","line","compiled"].map(name=>
  fs.readFileSync(path.join(__dirname,"../php/web",name+".js"),"utf8")).join("\n");
const {compileGridGroup}=vm.runInNewContext(src+"\n({compileGridGroup})");
const bit=(word,j)=>Number(BigInt(word)>>BigInt(j)&1n);
const frame=([x,z],j)=>1+bit(x,j)+2*bit(z,j);

function replay(run){
  let links=0,swaps=0,marks=0,moves=0,recoveries=0,injections=0;
  const geometry=new Map();
  for(const [tick,row] of run.physical.entries())for(const group of row){
    const {kind,regs}=group;
    const faults=regs.flatMap(b=>b.faults);
    const hit=regs.flatMap(b=>b.swaps);
    marks+=faults.length;
    swaps+=hit.length;
    moves+=2*regs.length;
    for(const b of regs){
      recoveries+=Number(!!b.recovery);
      injections+=b.injections?.length??0;
    }
    // At higher levels keep every hit, every nontrivial input frame,
    // and at least one instance of each fixed schedule.
    if(run.levels>1&&geometry.has(kind)&&!faults.length&&
       regs.every(b=>b.input.every(mask=>!BigInt(mask)))){
      links+=geometry.get(kind);
      continue;
    }
    const g=compileGridGroup(run,group,encoder);
    const where="L"+run.levels+" tick "+tick+" "+group.label;
    assert.equal(g.failures.length,0,where+" · "+g.failures.join(", "));
    assert.ok(g.checks>0,where);
    if(geometry.has(kind))assert.equal(g.quantumSwaps,geometry.get(kind),where);
    geometry.set(kind,g.quantumSwaps);
    links+=g.quantumSwaps;
    // A SWAP carries both a physical address and a projected gate address.
    // Preserve multiplicities even if two faults cancel at the same site.
    assert.deepEqual(Array.from(g.faults,f=>f.swap?.raw??f.raw).sort(),faults.sort(),where);
    const marked=g.faults.filter(f=>f.swap);
    assert.equal(marked.length,hit.length,where);
    for(const f of marked){
      assert.ok(hit.includes(f.swap),where);
      assert.equal(f.x,f.swap.x);
      assert.equal(f.phase,f.swap.phase);
      assert.equal(f.wire%g.block,g.pitch*f.swap.leaf+f.swap.rail);
    }
    for(const [k,reg] of regs.entries()){
      const base=k*g.block;
      if(reg.meter){
        const x=g.parts.find(p=>p.op==="MZ").gate;
        for(let j=0;j<g.n;j++){
          const wire=base+j*g.pitch;
          assert.equal(g.value(wire,x-1/3),frame(reg.meter.coupled,j),where);
          assert.equal(g.value(wire,x),5+bit(reg.meter.word,j),where);
        }
        assert.equal(g.value(base,g.width-1),5+reg.meter.decoded,where);
      }else{
        for(let j=0;j<g.n;j++)
          assert.equal(g.value(base+j*g.pitch,g.width-1),frame(reg.after,j),where);
      }
    }
  }
  const s=run.stats;
  assert.equal(links,s.quantum_swaps);
  assert.equal(links,run.swap_counts[run.levels]);
  assert.equal(swaps,s.swap_faults);
  assert.equal(marks,s.quantum_faults+s.logic_faults);
  assert.equal(marks+s.classical_faults,s.physical_faults);
  assert.equal(moves,s.moves);
  assert.equal(recoveries,s.recoveries);
  assert.equal(injections,s.injections);
}
for(const run of runs)replay(run);
