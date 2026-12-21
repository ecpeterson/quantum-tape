// Physically exchange occupants instead of using the compiler's closed-form
// address arithmetic. Evaluate every gate on the resulting local states.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const path=require("node:path");
const {encoder,runs}=JSON.parse(fs.readFileSync(0,"utf8"));
const source=["extraction","fabric","line","compiled"].map(name=>
  fs.readFileSync(path.join(__dirname,"../php/web",name+".js"),"utf8")).join("\n");
const {compileVisit,fabric}=vm.runInNewContext(source+"\n({compileVisit,fabric})",
  {mod:(x,n)=>(x%n+n)%n});
const bit=(plane,i)=>Number(BigInt(plane)>>BigInt(i)&1n);
const frame=([x,z],i)=>1+bit(x,i)+2*bit(z,i);

// Removing the incoming frame and readout flips must give a word of
// the ideal CSS code, with the correct branch parity when it is known.
function idealParity(bits){
  while(bits.length>1){
    const next=[];
    for(let i=0;i<bits.length;i+=7){
      let syndrome=0,parity=0;
      for(let j=0;j<7;j++)if(bits[i+j]){syndrome^=j+1;parity^=1}
      assert.equal(syndrome,0);
      next.push(parity);
    }
    bits=next;
  }
  return bits[0];
}

function replay(line,regs){
  const {height:h,n,pitch,block}=line;
  const ids=Array.from({length:h},(_,i)=>i);
  const home=ids.slice(),at=ids.slice(),state=new Uint8Array(h);
  const faultAt=new Map(),reads=[],taps=[];
  for(const [j,r] of regs.entries()){
    const input=r.owner.inputs[r.name]??[0,0];
    for(let i=0;i<n;i++)state[j*block+pitch*i]=frame(input,i);
    if(r.path==="meter")reads.push(r.event);
    else reads.push(...r.event?.injections??[]);
    if((r.open||r.exit)&&r.name!=="edge"){
      const pulse=r.owner.switches.find(s=>s.line===fabric.line(r.path)&&
        s.source===r.owner.issue-Number(r.path==="CS.b"));
      taps.push(Number(!!pulse?.active));
    }
  }
  for(const r of regs)reads.push(...r.event?.recovery??[]);
  for(const f of line.faults){
    const t=3*f.x+f.phase;
    if(!faultAt.has(t))faultAt.set(t,[]);
    faultAt.get(t).push(f);
  }
  const q=i=>{assert.ok(state[i]>=1&&state[i]<=4);return state[i]-1};
  const b=i=>{assert.ok(state[i]===5||state[i]===6);return state[i]-5};
  const swap=(a,i,j)=>{const v=a[i];a[i]=a[j];a[j]=v};
  function cx(i,j){
    const x=q(i)&1,z=q(j)&2;
    state[i]=1+(q(i)^z);
    state[j]=1+(q(j)^x);
  }
  // Apply each sampled event at its *physical* layer. The second
  // output stays in this array until the next iteration permutes it
  // into its destination lane, just before that station's gates.
  function faults(x,phase){
    const t=3*x+phase,events=faultAt.get(t);
    if(!events)return;
    for(const f of events){
      const u=at[f.wire];
      const [name,site,index,pauli]=f.raw.split(":");
      assert.equal(name,regs[Math.floor(f.wire/block)].name);
      if(f.swap){
        assert.equal(f.x,f.swap.x);
        assert.equal(f.phase,f.swap.phase);
        assert.equal(f.wire%block,pitch*f.swap.leaf+f.swap.rail);
        assert.equal(site,"swap."+x+"."+phase+"."+(f.swap.rail?"a":"d"));
        assert.equal(q(u)+1,line.value(f.wire,(t-1)/3));
      }else if(site==="move1"||site==="move2"){
        assert.equal(line.find(x).op,"Transfer");
        assert.equal(f.phase,Number(site.at(-1)));
        assert.equal(f.wire%block,pitch*Number(index));
      }else assert.equal(f.phase,0);
      state[u]=state[u]>=5?5+(b(u)^1):1+(q(u)^"IXZY".indexOf(pauli));
    }
    for(const {wire} of events)assert.equal(line.value(wire,t/3),state[at[wire]]);
  }
  const routed=line.faults.some(f=>f.swap);
  let read,exchanges=0,gates=0;
  for(let x=0;x<line.width;x++){
    const c=line.column(x),p=c.part,{op}=p;
    const {a,b:other,step,count}=c.swap??c.pair;
    assert.ok(c.gate===!!c.pair&&c.gate!==!!c.swap);
    assert.ok(count>=1&&step>0);
    assert.ok(a>=0&&a+(count-1)*step<h);
    if(other!=null){
      assert.ok(other>=0&&other+(count-1)*step<h);
      if(p.bus){
        assert.ok(line.broadcast&&["XOR","AND","Copy","X","Z","S","S†","Broadcast"].includes(op));
        assert.equal(p.end,p.start+1);
        assert.equal(p.size,0);
      }else assert.equal(Math.abs(a-other),1);
      assert.ok(count===1||step>=(p.flag!=null?3:2));
    }
    if(c.swap){
      for(let j=0;j<count;j++){
        const u=a+j*step,v=other+j*step;
        swap(home,u,v);swap(state,u,v);
        at[home[u]]=u;at[home[v]]=v;
        assert.equal(c.home(u),home[u]);assert.equal(c.home(v),home[v]);
        assert.equal(c.map(home[u]),u);assert.equal(c.map(home[v]),v);
      }
      exchanges+=count;
      faults(x,1);faults(x,2);
      continue;
    }
    if(op!=="Out"&&op!=="Transfer")gates+=count;
    const ideal=[];
    if(op==="MZ"||op==="MX"){
      read=reads.shift();
      assert.ok(read);
    }
    for(let j=0;j<count;j++){
      const u=a+j*step,v=other==null?null:other+j*step;
      assert.equal(home[u],c.home(u));
      assert.equal(c.map(home[u]),u);
      if(v!=null){
        assert.equal(home[v],c.home(v));
        assert.equal(c.map(home[v]),v);
      }
      switch(op){
        case "PREP": state[u]=1;break;
        case "Ready": case "Transfer": break;
        case "Tap": state[u]=5+taps.shift();break;
        case "Clear": state[u]=5;break;
        case "Drop":
          if(regs[Math.floor(home[u]/block)].path==="meter"&&j===0)
            assert.equal(b(u),read.decoded);
          state[u]=0;break;
        case "Out": if(home[u]%pitch)state[u]=0;break;
        case "H": state[u]=[1,3,2,4][q(u)];break;
        case "CX": cx(u,v);break;
        case "If CX":{
          // The local classical latch must physically border this pair.
          const flag=Math.max(u,v)+1;
          assert.equal(home[flag],p.flag+j*pitch);
          if(b(flag))cx(u,v);
          break;
        }
        case "Copy": state[v]=5+b(u);break;
        case "Broadcast":{
          assert.ok(p.bus);
          assert.equal(v-u,step-pitch);
          assert.ok(step>pitch);
          const value=b(u);
          for(let target=u+pitch;target<=v;target+=pitch){
            // Every tap takes the same source bit in this station.
            assert.equal(home[target],target);
            state[target]=5+value;
            assert.equal(state[target],line.value(target,x));
          }
          break;
        }
        case "AND":{
          const pattern=p.literal.split(" = ")[1];
          const yes=pattern.length===1?b(u)===Number(pattern)&&b(v)===1:
            2*b(u)+b(v)===parseInt(pattern,2);
          state[v]=5+Number(yes);break;
        }
        case "XOR": state[v]=5+(b(u)^b(v));break;
        case "MX": case "MZ":{
          if(read.coupled)assert.equal(state[u],frame(read.coupled,j));
          const raw=bit(read.word,j)^bit(read.flips??0,j);
          ideal.push(raw^((q(u)>>Number(op==="MX"))&1));
          state[u]=5+raw;break;
        }
        case "X": case "Z":
          assert.equal(b(u),bit(read.repair,j));
          state[v]=1+(q(v)^(b(u)<<Number(op==="Z")));break;
        case "S": case "S†":
          assert.equal(b(u),read.decoded);
          if(b(u)&&(q(v)&1))state[v]=1+(q(v)^2);
          break;
        default: assert.fail(op);
      }
    }
    if(ideal.length){
      const parity=idealParity(ideal);
      if(read.ideal!=null)assert.equal(parity,read.ideal);
    }
    faults(x,0);
    for(let j=0;j<count;j++){
      const u=a+j*step,v=other==null?null:other+j*step;
      assert.equal(state[u],line.value(home[u],x));
      if(v!=null)assert.equal(state[v],line.value(home[v],x));
      if(ideal.length)assert.equal(b(u),bit(read.word,j));
      // read.after includes any later waiting faults projected to the
      // repair output. The true physical state catches up by the next use.
      if(!routed&&(op==="X"||op==="Z"))assert.equal(state[v],frame(read.after,j));
    }
    faults(x,1);faults(x,2);
  }
  assert.equal(reads.length,0);assert.equal(taps.length,0);
  assert.deepEqual(home,ids);
  assert.equal(exchanges,line.exchanges);
  assert.equal(gates,line.gates);
  for(const [i,r] of regs.entries())for(let j=0;j<n;j++)
    assert.equal(state[i*block+j*pitch],r.exit?0:frame(r.event.after,j));
}

// Count occupied quantum links independently of the Python compiler.
// Fresh registers can be absent while a neighboring block is prepared.
function liveSwaps(line){
  let total=0;
  for(const history of line.history){
    let start=null;
    for(let j=0;j<history.length;j+=2){
      const x=Math.max(0,history[j]),v=history[j+1];
      if(v>=1&&v<=4)start??=x;
      else if(start!=null){total+=2*(x-start);start=null}
    }
    if(start!=null)total+=2*(line.width-1-start);
  }
  return total;
}

// At levels 3 and 4 a complete dense replay would involve billions of
// sites. Check each batch's boundaries and midpoint against the preceding
// physical permutation. Include both ends of each parallel array.
function sampleLarge(line){
  for(const p of line.parts)for(const x of [p.start,(p.start+p.end)>>1,p.end-1]){
    const c=line.column(x),prev=x?line.column(x-1):null;
    const {a,b,count,step}=c.swap??c.pair;
    for(const j of [0,count-1]){
      const u=a+j*step,v=b==null?u:b+j*step;
      assert.ok(Math.min(u,v)>=0&&Math.max(u,v)<line.height);
      if(p.bus)assert.ok(line.broadcast&&[5,6].includes(line.value(u,x-1/3)));
      else assert.ok(Math.abs(u-v)<=1);
      assert.equal(c.map(c.home(u)),u);assert.equal(c.map(c.home(v)),v);
      if(prev){
        assert.equal(c.home(u),prev.home(c.swap?v:u));
        assert.equal(c.home(v),prev.home(c.swap?u:v));
      }
    }
  }
}

for(const run of runs){
  const layout=fabric.layout(run);
  let entry;
  for(const [t,name,width,opportunities,localWidth] of run.cases){
    const line=compileVisit(run,t,name,encoder);
    assert.equal(line.failures.length,0,line.failures.join("\n"));
    assert.equal(line.sites,2*line.width*line.height);
    assert.equal(line.transports,2*(line.width-1)*line.height);
    assert.equal(line.broadcast,run.broadcast);
    assert.equal(line.width,run.broadcast?line.fastWidth:line.localWidth);
    if(localWidth!=null){
      assert.equal(line.localWidth,localWidth);
      assert.ok(line.fastWidth<=line.localWidth);
      if(run.levels){
        assert.ok(line.fastWidth<line.localWidth);
        assert.ok(line.parts.some(p=>p.bus&&p.op==="X"));
      }
      if(run.levels>=2)assert.ok(line.parts.some(p=>p.op==="Broadcast"));
    }
    const rows=fabric.tick(layout,t);
    const regs=Array.from(line.names,key=>rows.find(row=>row.live&&row.name===key));
    const faults=regs.flatMap(r=>r.owner.faults.filter(f=>f.startsWith(r.name+":")));
    assert.deepEqual(Array.from(line.faults,f=>f.swap?.raw??f.raw).sort(),faults.sort());
    if(width!=null){
      assert.equal(line.width,width);
      assert.equal(liveSwaps(line),opportunities);
      const swaps=regs.flatMap(r=>(r.owner.swaps??[]).filter(s=>s.raw.startsWith(r.name+":")));
      const seen=line.faults.filter(f=>f.swap);
      assert.equal(seen.length,swaps.length);
      assert.equal(new Set(seen.map(f=>f.raw)).size,swaps.length);
      if(run.swap_p===1)assert.equal(swaps.length,opportunities);
    }
    // In consecutive visits the command selects opposite CS arms. The
    // fixed exchanges must implement both choices with identical wiring.
    if(t===56||t===57){
      assert.deepEqual(regs[0].owner.switches.map(s=>s.active),[t===56,t===57]);
      if(t===56)entry=line.parts;
      else assert.deepEqual(line.parts,entry);
    }
    if(run.levels<=2)replay(line,regs);
    else sampleLarge(line);
  }
}
