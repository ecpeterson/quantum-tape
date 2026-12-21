// Exercise selection, correction and delayed feedback via the viewer API.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const path=require("node:path");
const {encoder,run,bare}=JSON.parse(fs.readFileSync(0,"utf8"));
const src=["extraction","line","compiled","fault_delta","grid_feedback","fault_trail"].map(name=>
  fs.readFileSync(path.join(__dirname,"../php/web",name+".js"),"utf8")).join("\n");
const el={};
const {faultDelta,faultTrail}=vm.runInNewContext(src+"\n({faultDelta,faultTrail})",{
  recordings:{microscope:{encoder}},$:()=>el,xml:String,fmt:String
});
// Inspect exactly which wire differences reach each row of the drawing.
faultDelta.draw=(p,line,delta)=>{p.delta=delta};
const group=(r,t,name)=>r.physical[t].find(g=>g.regs.some(b=>b.name===name));
function select(r,t,raw){
  const g=group(r,t,raw.split(":")[0]);
  assert.ok(g);
  faultTrail.selectGrid(r,t,g,raw);
  assert.ok(faultTrail.active(r,t));
}
function row(r,t,name){
  const p={},g=group(r,t,name);
  assert.ok(g);
  faultTrail.drawRow(p,null,r,t,{group:g});
  return p.delta;
}
const hit=(r,t,dir,axis,id)=>faultTrail.affected(r,t,{dir,axis},id);

// A residual error waits for the same slot, then ends at its next repair.
select(run,265,"q13:z.correct:0:X");
assert.equal(row(run,265,"q13").outputs.q13[0],1n);
assert.ok(faultTrail.active(run,268));
assert.equal(Object.keys(row(run,269,"q13").outputs).length,0);
assert.ok(!faultTrail.active(run,270));
faultTrail.status(run,265);
assert.match(el.innerHTML,/q13<\/span>/); // The cached carrier survives a backward seek.
faultTrail.status(run,270);
assert.ok(el.hidden);

select(run,357,"q1:t.logic:35:X");
assert.equal(row(run,357,"q1").branches[0].register,"q1");

// o3b bypasses the Bell meters and becomes the remote receiver's data.
select(run,475,"o3b:cx:2:Y");
assert.equal(row(run,475,"o3b").outputs.o3b[0],4n);
assert.equal(row(run,475,"m.o3a"),undefined);
assert.equal(row(run,475,"q3"),undefined);
const received=row(run,475,"q35");
assert.ok(received.segments.some(s=>s.from<0&&!s.bit));
assert.equal(Object.keys(received.outputs).length,0);
assert.ok(!faultTrail.active(run,476));

// A faulty SWAP on a different far half reaches M3 and the primary
// X control four ticks later. The measurement consumes the changed bit.
select(run,495,"i1b:swap.727.2.d:0:X");
assert.equal(row(run,495,"m.i1b").decoded["m.i2a"],1);
for(const t of [495,499]){
  for(const id of ["M3","R2","R1.1","R2.0","final","return","tap","fan","pulse"]){
    assert.ok(hit(run,t,"primary",0,id),id);
    assert.ok(!hit(run,t,"primary",1,id));
    assert.ok(!hit(run,t,"remote",0,id));
  }
}
assert.ok(faultTrail.active(run,498));
assert.equal(row(run,499,"q3").outputs.q3[0],127n);
assert.equal(row(run,499,"q35"),undefined);
assert.equal(row(run,503,"r.q3").decoded["r.q3"],1);
assert.equal(row(run,503,"q3"),undefined);
assert.ok(!faultTrail.active(run,504));

select(run,511,"m.o2b:logic:35:X");
assert.ok(hit(run,511,"remote",1,"M8"));
assert.ok(!hit(run,511,"remote",0,"M8"));
assert.equal(row(run,515,"q35").outputs.q35[1],127n);
assert.equal(row(run,515,"q3"),undefined);

// M2 and M3 feed different wired ORs, then cancel at the common XOR.
select(bare,495,"i1a:h:0:X");
for(const id of ["M2","M3","C1","R2","C2.0","R2.0"])assert.ok(hit(bare,495,"primary",0,id),id);
for(const id of ["final","return","tap","pulse"])assert.ok(!hit(bare,495,"primary",0,id),id);
assert.ok(!faultTrail.active(bare,496));
assert.equal(row(bare,499,"q3"),undefined);
