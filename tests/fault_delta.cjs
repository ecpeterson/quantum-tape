// The alternate history must agree with an independently simulated shot
// without the selected fault, including every physical read and repair.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const path=require("node:path");
const {encoder,cases,selected,ring,reference,meter}=JSON.parse(fs.readFileSync(0,"utf8"));
const src=["extraction","fabric","line","compiled","ribbon_draw","fault_delta"].map(name=>
  fs.readFileSync(path.join(__dirname,"../php/web",name+".js"),"utf8")).join("\n");
const {compileVisit,compileGridGroup,faultDelta}=vm.runInNewContext(
  src+"\n({compileVisit,compileGridGroup,faultDelta})",{mod:(x,n)=>(x%n+n)%n});

function compare(line,clean,change){
  assert.deepEqual(line.replay(change).history,clean.history);
  const d=faultDelta.trace(line,change);
  assert.ok(d.count>0&&d.count<=line.height);
  assert.equal(new Set(d.segments.map(s=>s.wire)).size,d.count);
  for(const span of d.segments){
    assert.ok(span.from<=span.to);
    assert.notEqual(line.value(span.wire,span.from),clean.value(span.wire,span.from));
  }
  // Rendering uses the same bounds at both scales and has no continuation
  // past the last gate after a successful repair.
  for(const dx of [1,15]){
    const coords=[];
    const p={dx,dy:dx,scale:dx,x0:0,x1:line.width,X:x=>x,Y:y=>y,rows:()=>true,cols:()=>true,
      stroke:(x,y,u,v)=>coords.push(x,u)};
    faultDelta.draw(p,line,d);
    assert.ok(coords.every(x=>x>=0&&x<=d.end/3+1));
  }
  return d;
}

for(const shot of cases){
  const compile=group=>compileGridGroup(shot,group,encoder);
  for(const [raw,affected,clean] of shot.pairs){
    const line=compile(affected);
    const d=compare(line,compile(clean),{raw});
    const hit=line.faults.find(f=>f.raw===raw);
    assert.equal(Math.min(...d.segments.map(s=>s.from)),hit.x+hit.phase/3);
    if(raw.includes("z.correct")){
      assert.equal(d.outputs.q5[0],1n);
    }else if(raw.includes("x.measure")){
      assert.equal(d.outputs.q9[0],1n);
    }else if(raw.includes("x.logic")&&shot.levels===2){
      assert.equal(d.outputs.q17[0],127n);
    }else{
      assert.equal(Object.keys(d.outputs).length,0);
      const pulse=line.parts.find(p=>p.recovery?.step==="repair"&&p.recovery.axis===1);
      assert.ok(d.end<=3*pulse.gate);
      if(raw.includes("x.prepare")){
        assert.equal(d.end,3*pulse.gate);
        assert.ok(d.segments.some(s=>s.bit)&&d.segments.some(s=>!s.bit));
      }
    }
  }
  const fix=compile(shot.fix);
  const axes=faultDelta.trace(fix,{bits:[1,1]}),mask=(1n<<BigInt(shot.lanes))-1n;
  assert.equal(axes.outputs.q3[0],mask);
  assert.equal(axes.outputs.q3[1],mask);
  for(const a of fix.parts.filter(a=>a.logical)){
    assert.equal(axes.links.filter(l=>l.x===a.gate).length,shot.lanes);
  }
  const quiet=faultDelta.trace(fix);
  assert.equal(quiet.count,0);
  assert.equal(quiet.end,-1);
  if(shot.levels===1&&shot.broadcast){
    const raw="i1b:swap.727.2.d:0:X";
    const bell=compare(compile(shot.bell),compile(shot.cleanBell),{raw});
    assert.equal(bell.outputs.i1b[0],127n);
    assert.equal(Math.min(...bell.segments.map(s=>s.from)),727+2/3);
    const meter=compare(compile(shot.measure),compile(shot.cleanMeasure),
      {inputs:{"m.i1b":bell.outputs.i1b}});
    assert.equal(meter.decoded["m.i2a"],1);
    assert.equal(meter.decoded["m.i1b"],undefined);
    const fixup=faultDelta.trace(fix,{bits:[meter.decoded["m.i2a"],0]});
    assert.equal(fixup.outputs.q3[0],127n);
    assert.equal(fixup.outputs.q3[1],0n);
    const local=faultDelta.trace(compile(shot.memory),{inputs:{q13:[1n,1n]}});
    assert.equal(Object.keys(local.outputs).length,0);
    // Two identical faults cancel. Removing *one* must leave the other.
    const twice=shot.pairs[0][1],dup=twice.regs[0].faults;
    dup.push(dup[0]);
    assert.ok(faultDelta.trace(compile(twice),{raw:dup[0]}).count>0);
  }
}
for(const pick of selected){
  const [t,reg]=pick.split(":");
  const line=compileVisit(ring,+t,reg,encoder);
  const raw=pick.slice(t.length+1);
  const d=compare(line,compileVisit(reg==="meter"?meter:reference,+t,reg,encoder),{raw});
  if(reg==="T0")assert.equal(d.branches[0].register,"T0");
  if(reg==="meter")assert.equal(Object.keys(d.decoded).length,0);
}
