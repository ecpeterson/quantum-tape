// Follow one counterfactual through the *recorded* schedule. Only a group
// with changed inputs, or the selected fault, needs a second local replay.
// Keep masks between visits, never whole line histories or amplitudes.
const faultTrail=(()=>{
  let state;
  const tracking=(run,t)=>state?.run===run&&t>=state.tick;
  function clear(){state=null}
  function start(run,tick,raw,hit,group){
    state={run,tick,raw,hit,group,next:tick,cache:new Map(),weight:0,data:new Map(),pending:new Map()};
  }
  function selectRing(run,t,hit){start(run,t,hit.raw,hit)}
  function selectGrid(run,t,group,raw){start(run,t,raw,null,group)}
  const ringHit=(run,t)=>tracking(run,t)&&t===state.tick?state.hit:null;

  function record(frame,line,options){
    const delta=faultDelta.trace(line,options);
    delta.pulse=delta.links.findLast(l=>l.bit&&l.to%line.pitch===0&&line.find(l.x).recovery?.step==="repair");
    frame.weight+=delta.links.length+delta.segments.length;
    frame.count+=delta.count;
    frame.branch||=delta.branches.length>0;
    if(delta.end>=0)frame.last=Math.floor(delta.end/3);
    return delta;
  }

  function ring(frame,source){
    const {run,hit,data}=state,grid=fabric.layout(run),used=fabric.tick(grid,frame.t);
    const inputs=Object.fromEntries(data),names=new Set(data.keys());
    data.clear();
    if(source)names.add(hit.info.register);
    for(const row of used){
      if(!row.live||!names.has(row.name)||frame.rows.has(row.name))continue;
      frame.preferred??=row;
      const regs=visitGroup(used,row.name);
      const {locate,stages,meters}=projection(grid,regs,source?hit.info:null);
      const line=compileBlocks(run,regs,recordings.microscope.encoder,locate);
      const delta=record(frame,line,{inputs,raw:source?hit.raw:null});
      for(const name of line.names)frame.rows.set(name,delta);
      for(const s of delta.segments){
        const m=meters.get(s.from);
        if(m&&s.bit)m.word|=1n<<BigInt(Math.floor((s.wire%line.block)/line.pitch));
      }
      const {block,pitch,width}=line;
      frame.groups.push({regs,delta,block,pitch,width,stages,meters,source:source?hit:null});
      for(const [name,mask] of Object.entries(delta.outputs))data.set(name,mask);
      if(Object.keys(delta.decoded).length)frame.readout=true;
    }
  }

  const key=(route,id)=>route.dir+":"+route.axis+":"+id;
  function feedback(frame,changed){
    const {run,pending}=state;
    const exchange=run.events.find(e=>e.tick===frame.t&&e.feedback);
    const bits={},effects=frame.effects;
    for(const route of gridFeedback.circuit(run,exchange).routes){
      const flipped=new Set();
      for(const report of route.reports){
        if(changed.has(report.group.regs[1-route.axis].name)){
          effects.add(key(route,report.id));
          flipped.add(report);
        }
      }
      if(!flipped.size)continue;
      // Use the other drivers' sampled values on a wired OR. At the
      // parity gates two flipped operands cancel. Copies take the root.
      let value;
      for(const node of route.nodes.values()){
        if(node.inputs)value=node.inputs.reduce((v,input)=>{
          const b=input.value^Number(flipped.has(input));
          return node.d===0?v|b:v^b;
        },0);
        if(value!==node.value){
          effects.add(key(route,node.key));
          flipped.add(node);
        }
      }
      if(value!==route.value)(bits[route.dir]??=[0,0])[route.axis]=1;
    }
    if(Object.keys(bits).length)pending.set(frame.t+run.slots,{bits,effects});
  }

  function grid(frame,source){
    const {run,group,raw,data,pending}=state;
    const groups=run.physical[frame.t]??[],ends={},changed=new Set();
    const returning=pending.get(frame.t);
    if(returning){
      pending.delete(frame.t);
      frame.effects=returning.effects;
    }
    for(const g of groups){
      if(g.kind==="bell")ends[g.dir]=g.regs[1].home;
      const inputs={};
      for(const b of g.regs){
        // The last unused Bell half becomes the receiver's stored slot.
        const from=g.kind==="mem"&&g.dir?ends[g.dir]:b.home;
        if(data.has(from)){
          inputs[b.name]=data.get(from);
          data.delete(from);
        }
      }
      const bits=g.kind==="fix"?returning?.bits[g.dir]:null;
      const selected=source&&group===g;
      if(!selected&&!bits&&!Object.keys(inputs).length)continue;
      const line=compileGridGroup(run,g,recordings.microscope.encoder);
      const delta=record(frame,line,{raw:selected?raw:null,inputs,bits});
      frame.rows.set(g,delta);
      for(const b of g.regs){
        if(delta.outputs[b.name])data.set(b.home,delta.outputs[b.name]);
        if(!delta.decoded[b.name])continue;
        if(g.kind==="measure")changed.add(b.name);
        else frame.readout=true;
      }
    }
    if(changed.size)feedback(frame,changed);
  }

  function get(run,t){
    if(!tracking(run,t))return;
    if(t<state.next&&!state.cache.has(t)){
      const {tick,raw,hit,group}=state;
      start(run,tick,raw,hit,group);
    }
    while(!state.finished&&state.next<=t){
      const i=state.next++,frame={t:i,count:0,weight:1,groups:[],rows:new Map(),effects:new Set()};
      (state.group?grid:ring)(frame,i===state.tick);
      frame.due=state.pending.keys().next().value;
      frame.outputs=[...state.data.keys()];
      frame.live=frame.outputs.length+state.pending.size;
      if(!frame.live)state.finished=true;
      state.cache.set(i,frame);
      // A surviving logical difference can span a long computation.
      // Replay old ticks on demand instead of caching every branch.
      state.weight+=frame.weight;
      while(state.weight>100000&&state.cache.size>1){
        const oldest=state.cache.values().next().value;
        state.weight-=oldest.weight;
        state.cache.delete(oldest.t);
      }
    }
    return state.cache.get(t);
  }
  const active=(run,t)=>!!get(run,t);
  const preferred=(run,t)=>get(run,t)?.preferred;
  const affected=(run,t,route,id)=>!!get(run,t)?.effects.has(key(route,id));
  // At high zoom, keep a downstream repair in view across a tick change.
  // A manual gate selection or a request to follow a specific port wins.
  function focus(run,t,row){
    const frame=get(run,t);
    if(!frame||t===state.tick)return;
    const branch=row??frame.rows.keys().next().value;
    const delta=frame.rows.get(branch);
    if(!delta)return;
    const pulse=delta.pulse;
    if(pulse)return {branch,x:pulse.x,wire:pulse.to};
    const data=delta.segments.find(s=>s.from<0&&!s.bit);
    if(data)return {branch,x:0,wire:data.wire};
  }
  function carries(run,t,row,b){
    return !!get(run,t)?.rows.get(row.group??b.name)?.outputs[b.name];
  }
  function drawRow(p,line,run,t,row){
    const delta=get(run,t)?.rows.get(row.group??row.regs[0].name);
    if(delta)faultDelta.draw(p,line,delta);
  }
  function status(run,t){
    const el=$("trail");
    const frame=typeof atlas!=="undefined"&&atlas.signals()?null:get(run,t);
    el.hidden=!frame;
    if(!frame){el.textContent="";return}
    const parts=["t "+state.tick+" · "+state.raw];
    if(frame.count)parts.push(fmt(frame.count)+(frame.count===1?" affected wire":" affected wires"));
    if(frame.effects.size)parts.push(frame.effects.size+" feedback signals");
    if(frame.branch)parts.push("Phase choice changed · only Pauli differences continue");
    if(frame.readout)parts.push("Readout changed");
    if(frame.due!=null)parts.push("Correction at tick "+frame.due);
    else if(frame.live)parts.push((t+1===(run.elapsed??run.ticks)?"Residual at end · ":"Continues in ")+frame.outputs.join(", "));
    else if(!frame.branch&&!frame.readout)parts.push("No difference survives"+(frame.last==null?"":" past station "+fmt(frame.last)));
    el.innerHTML='<span>'+parts.map(xml).join("  ·  ")+'</span><button type="button">Clear trace</button>';
    el.querySelector?.("button")?.addEventListener("click",()=>{clear();seek(t)});
  }

  // The folded drawing shares columns between operations which are
  // serialized in 1D. Match them using the compiler's §3 output sites.
  // Each transversal batch has the same column for every lane.
  function projection(g,regs,hit){
    const stages=new Map(),meters=new Map();
    function locate(line,j,site,wire,index){
      const t=line.at;
      if(stages.has(t)||site.endsWith("logic"))return;
      const row=regs[j];
      stages.set(t,fabric.sitePoint(g,row,{site,index}).x);
      if(site.endsWith("measure")){
        const prefix=site.slice(0,-7);
        const type=row.path==="meter"?"MR":({"x.":"X","z.":"Z","tdg.":"T†"}[prefix]??"T");
        const plan=g[type]??(type==="T†"?g.dagger:g.magic);
        const record=type==="MR"?row.event:plan===g.X||plan===g.Z?
          row.event.recovery[Number(plan===g.Z)]:row.event.injections[Number(plan===g.dagger)];
        const flip=hit?.register===row.name&&hit.site===prefix+"logic"?1n<<BigInt(hit.index):0n;
        meters.set(t,{row,type,plan,record,flip,word:0n});
      }
    }
    return {locate,stages,meters};
  }

  function alternative({record,flip,word},n){
    const other={word:BigInt(record.word)^word,logic:BigInt(record.logic??0)^flip,repair:0n};
    const layers=wiring.tree(other,n);
    other.decoded=layers.at(-1)?.[0].output??Number(other.word);
    for(const [depth,level] of layers.entries()){
      const stride=7**depth,ones=(1n<<BigInt(stride))-1n;
      for(const {group,change} of level)for(let i=0;i<7;i++){
        if(change>>i&1)other.repair^=ones<<BigInt((7*group+i)*stride);
      }
    }
    return other;
  }

  function drawDevice(p,g,used,t){
    const frame=get(g.run,t);
    if(!frame)return;
    function stroke(x,y,u,v,bit=false){
      p.wire(x,y,u,v,"#ffb52991",4.8);
      p.wire(x,y,u,v,"#c44a0d",1.9,bit);
    }
    for(const {regs,delta,block,pitch,width,stages,meters,source} of frame.groups){
      const row=h=>regs[Math.floor(h/block)];
      const leaf=h=>Math.floor((h%block)/pitch);
      const lane=h=>row(h).y+leaf(h)+(h%pitch ? .69 : .28);
      const x=(time,h)=>{
        const b=row(h);
        if(time<0)return 5;
        const pos=stages.get(time);
        if(pos!=null)return pos;
        if(source?.swap&&time===source.swap.x+source.swap.phase/3)
          return fabric.sitePoint(g,b,source.info).x;
        return b.name==="edge"?g.cx2:b.exit?g.op-1:g.output;
      };
      for(const s of delta.segments){
        const h=s.wire;
        if(s.bit)continue;
        stroke(x(s.from,h),lane(h),x(s.to,h),lane(h));
        const b=row(h),mask=delta.outputs[b.name];
        if(!b.exit&&mask&&s.to===width){
          wiring.transfer(g,b,leaf(h),b.y+.28,used[b.next].y+.28,stroke);
        }
      }
      for(const s of delta.links){
        if(s.bit)continue;
        let u=x(s.x,s.from);
        if(row(s.from)!==row(s.to))u+=(leaf(s.from)%7-3)*.1;
        stroke(u,lane(s.from),u,lane(s.to));
      }
      for(const m of meters.values()){
        if(!(m.word||m.flip)||!p.rows(m.row.y,m.row.y+g.n)||!p.cols(m.plan.m,m.plan.out))continue;
        m.other??=alternative(m,g.n);
        wiring.changedPass(p,g,m.row,m.plan,m.type,m.record,m.other,stroke);
      }
    }
  }
  return {tracking,active,affected,clear,selectRing,selectGrid,ringHit,preferred,focus,carries,drawRow,drawDevice,status};
})();
