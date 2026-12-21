// §§4.3, 5.2–5.3. Lower one live gadget and its interacting registers
// from a sampled visit. All nonlocal dependencies, including classical
// fanout and the return of a repair bit to data, use the line compiler.
// The gate schedule depends on geometry. Only values depend on the shot.
function visitGroup(used,chosen){
  const row=used.find(b=>b.live&&b.name===chosen);
  if(!row)throw Error("No live register "+chosen);
  const joint=b=>b.gate&&b.path.startsWith("CS.");
  const switched=used.some(b=>b.s===row.s&&(b.open||b.exit)&&b.name!=="edge");
  // At a double switch place the memory between the two CS paths.
  // The joint gate spans adjacent visits (ADV on the second arm).
  const order={"CS.a":0,mem:1,"CS.b":2};
  return joint(row)?used.filter(joint).sort((a,b)=>order[a.path]-order[b.path]):
    switched?used.filter(b=>b.s===row.s).sort((a,b)=>(order[a.path]??2)-(order[b.path]??2)):[row];
}
function compileVisit(run,t,chosen,encoder,traceSites=null){
  const regs=visitGroup(fabric.tick(fabric.layout(run),t),chosen);
  return compileBlocks(run,regs,encoder,traceSites);
}

// §§6.1–6.5. The grid provides a group of one or two adjacent blocks
// directly. Reuse the §5 line compiler, including physical fault addresses.
function compileGridGroup(run,group,encoder,traceSites=null){
  const regs=group.regs.map(event=>({
    name:event.name,path:group.kind,gate:true,event,
    owner:{faults:event.faults??[],swaps:event.swaps}
  }));
  return compileBlocks(run,regs,encoder,traceSites,group);
}

function compileBlocks(run,regs,encoder,traceSites,group=null,change=null){
  const kind=group?.kind;
  const partner=kind==="CS"||regs.some(b=>b.gate&&b.path.startsWith("CS."));
  const n=run.lanes,L=run.levels;
  const line=new CompiledLine(regs.map(b=>b.name),n,run.broadcast??!!group);
  // A selected fault compares this exact shot to a second evaluation
  // with one output toggled. Keep the sampled randomness, including all
  // other faults. Only the selected groups need a second evaluation.
  if(!change)line.replay=options=>compileBlocks(run,regs,encoder,null,group,{...options,reference:line});
  let omit=change?.raw;
  const P=line.pitch,block=line.block,base=b=>regs.indexOf(b)*block;
  const title=b=>b.name+" · ";
  const at=(name)=>line.stage(name);
  const batch=(...args)=>line.batch(...args);
  const all=(op,a,act)=>batch(op,a,null,n,P,act);
  const pair=(op,a,b,act)=>batch(op,a,b,n,P,act);
  const Q=(i,x)=>line.put(i,x+1),B=(i,x)=>line.put(i,x+5);
  const q=i=>line.q(i),bit=i=>line.bit(i);
  const mask=(v,i)=>Number((v>>BigInt(i))&1n);
  const basis=(x,z,i)=>mask(x,i)+2*mask(z,i);
  const frame=(b,offset,want,where)=>{
    if(!want||change)return;
    const [x,z]=want.map(BigInt);
    for(let j=0;j<n;j++){
      if(q(base(b)+j*P+offset)!==basis(x,z,j)){
        line.check(false,title(b)+where+" · lane "+j);return;
      }
    }
    line.check(true);
  };
  function h(i){Q(i,(q(i)>>1)|((q(i)&1)<<1))}
  function cx(i,j){
    const a=q(i),b=q(j);
    Q(i,a^(b&2));Q(j,b^(a&1));
  }

  // Preserve duplicate events at one output. Marks retain the original
  // §3 address, including faults on a companion's otherwise idle wires.
  const faults=new Map();
  const fresh=b=>group?kind==="bell"||kind==="prepare":
    b.open||(b.s===0&&b.owner.issue<run.width);
  for(const b of regs){
    // A fresh block has no live qubits until its own PREP layer.
    if(!fresh(b)){
      const input=group?b.event.input:b.owner.inputs?.[b.name];
      const [dx,dz]=change?.inputs?.[b.name]??[0,0];
      const x=BigInt(input?.[0]??0)^BigInt(dx),z=BigInt(input?.[1]??0)^BigInt(dz);
      for(let i=0;i<n;i++)Q(base(b)+P*i,basis(x,z,i));
    }
    for(const {raw,swap} of visitFaults(b.owner)){
      if(!raw.startsWith(b.name+":"))continue;
      if(omit&&(swap?swapAddress(swap):raw)===omit){omit=null;continue}
      const key=raw.slice(0,-2);
      if(!faults.has(key))faults.set(key,[]);
      faults.get(key).push({raw,swap});
    }
  }
  if(omit)throw Error("No fault at "+omit+" in this group");
  function noise(b,site){
    if(!traceSites&&!faults.size)return ()=>{};
    const prefix=b.name+":"+site+":";
    return (i,j)=>{
      if(traceSites)traceSites(line,regs.indexOf(b),site,i,j);
      const key=prefix+j,list=faults.get(key);
      if(!list)return;
      for(const {raw,swap} of list){
        line.mark(raw,i,swap);
        if(line.state[i]>=5)B(i,bit(i)^1);
        else Q(i,q(i)^"IXZY".indexOf(raw.at(-1)));
      }
      faults.delete(key);
    };
  }

  // Each higher-level child begins on its first leaf. Distinct groups
  // of seven at a given level are scheduled in parallel.
  function prepare(b,offset,site,input){
    const a=base(b)+offset,inject=noise(b,site+".encode");
    all("PREP",a,(i,_,j)=>{Q(i,0);inject(i,j)});
    line.parts.at(-1).input=input;
    const outputs=encoder.reduce((s,g)=>s+g.length-1,0);
    let start=n;
    for(let stride=n/7;stride>=1;stride/=7){
      const count=n/(7*stride),step=P*stride*7;
      let k=start;
      for(const [op,u,v] of encoder){
        batch(op,a+u*P*stride,v==null?null:a+v*P*stride,count,step,(i,j,g)=>{
          if(op==="H")h(i);else cx(i,j);
          inject(i,k+g*outputs);
          if(j!=null)inject(j,k+g*outputs+1);
        });
        k+=v==null?1:2;
      }
      start+=count*outputs;
    }
    const end=noise(b,site);
    all("Ready",a,(i,_,j)=>end(i,j));
  }

  function reader(b,prefix,record,k){
    const observed=BigInt(record.word);
    const raw=observed^BigInt(record.flips??0),flip=noise(b,prefix+"measure");
    // Condition on the sampled quantum outcome. For extraction, undo
    // the original frame then use the routed ancilla's actual frame.
    const coupled=record.coupled?BigInt(record.coupled[k]):null;
    let match=true;
    const sample=(i,_,j)=>{
      // A meter or magic-state record may omit the incoming mask.
      // For a counterfactual, use the original pre-measurement frame
      // to remove the measured error before applying the changed one.
      const adjust=change?(((change.reference.value(i,line.at-1/3)-1)^q(i))>>k)&1:
        coupled==null?0:mask(coupled,j)^((q(i)>>k)&1);
      B(i,mask(raw,j)^adjust);
      flip(i,j);
      if(bit(i)!==mask(observed,j))match=false;
    };
    return {sample,check:()=>line.check(match,title(b)+prefix+"measurement")};
  }
  function measure(b,offset,prefix,record,k=0){
    const read=reader(b,prefix,record,k);
    all(k?"MX":"MZ",base(b)+offset,read.sample);
    read.check();
  }

  // The measured word lives on rail a. Syndrome accumulators s0,s3,s6
  // are distinct from the selector s1 and the saved bit s2. Use the
  // actual noisy corrected XOR to derive the pulse sent back to data.
  function decode(b,offset,prefix,record,repair){
    const root=base(b),word=root+offset,flip=noise(b,prefix+"logic");
    if(repair)all("Clear",root+4,i=>B(i,0));
    let first=0;
    for(let width=1,lev=1;lev<=L;lev++,width*=7){
      const step=P*width,count=n/(7*width),span=7*step;
      const a=i=>word+step*i,s=i=>root+3+step*i;
      const logic=(op,u,v,fn,index=null)=>{
        batch(op,u,v,count,span,(x,y,j)=>{
          B(y,fn(bit(x),bit(y)));
          if(index!=null)flip(y,(first+j)*36+index);
        });
      };
      const copy=(x,y)=>logic("Copy",x,y,u=>u);
      const xor=(x,y,index)=>logic("XOR",x,y,(u,v)=>u^v,index);
      at(title(b)+(prefix.toUpperCase().replace(".","")||"Read")+" · L"+lev+" checks");
      for(const [j,indices] of rows.entries()){
        const target=s(j*3);
        copy(a(indices[0]),target);
        for(let l=1;l<4;l++)xor(a(indices[l]),target,j*3+l-1);
      }
      at(title(b)+"L"+lev+" · select & correct");
      for(let i=0;i<7;i++){
        const pattern=i+1;
        copy(s(0),s(1));
        const lit=(value,index)=>value^1^((pattern>>index)&1);
        logic("AND",s(3),s(1),(u,v)=>lit(v,0)&lit(u,1),9+2*i);
        line.parts.at(-1).literal="s₁s₀ = "+bin3(pattern).slice(1);
        logic("AND",s(6),s(1),(u,v)=>v&lit(u,2),10+2*i);
        line.parts.at(-1).literal="s₂ = "+(pattern>>2);
        if(repair)copy(a(i),s(2));
        xor(s(1),a(i),23+i);
        if(repair){
          xor(a(i),s(2));
          copy(s(2),root+1+i*step);
        }
      }
      for(let i=1;i<7;i++)xor(a(i),a(0),29+i);
      if(repair){
        at(title(b)+"L"+lev+" · return pulses");
        line.spread(root+1,width,n/width);
        pair("XOR",root+1,root+4,(u,v)=>B(v,bit(u)^bit(v)));
      }
      first+=count;
    }
    if(repair){
      const expected=BigInt(record.repair);
      let ok=true;
      for(let i=0;i<n;i++)if(bit(root+i*P+4)!==mask(expected,i))ok=false;
      line.check(ok,title(b)+prefix+"repair mask");
    }else line.check(bit(word)===record.decoded,title(b)+prefix+"decoded parity");
    return bit(word);
  }

  function recover(b,k){
    const root=base(b),a=root+2,pass=b.event.recovery[k];
    const prefix=k?"z.":"x.",plane=k?"Z":"X";
    const mark=step=>{line.parts.at(-1).recovery={register:regs.indexOf(b),axis:k,step}};
    at(title(b)+plane+" · encode ancilla");
    prepare(b,2,prefix+"prepare",k?"0":"+");
    frame(b,2,pass.prepared,prefix+"prepared");
    at(title(b)+plane+" · extract");
    const dataFault=noise(b,prefix+"extract"),ancFault=noise(b,prefix+"ancilla");
    pair("CX",k?a:root,k?root:a,(u,v,j)=>{
      cx(u,v);
      dataFault(k?v:u,j);ancFault(k?u:v,j);
    });
    mark("extract");
    frame(b,0,pass.data,prefix+"data");
    frame(b,2,pass.coupled,prefix+"ancilla");
    measure(b,2,prefix,pass,k);
    mark("meter");
    decode(b,2,prefix,pass,true);
    at(title(b)+plane+" · apply repair");
    const correct=noise(b,prefix+"correct");
    pair(plane,root+4,root,(u,v,j)=>{
      Q(v,q(v)^(bit(u)<<k));correct(v,j);
    });
    mark("repair");
    frame(b,0,pass.after,prefix+"after");
  }

  // Steane |1⟩ codewords have weight 3 mod 4. Every concatenation
  // level thus reverses the phase sign of a transversal S.
  const phaseGate=dagger=>Number(dagger)===L%2?"S":"S†";
  function inject(b,dagger,prefix){
    const root=base(b),a=root+2,record=b.event.injections[Number(dagger)];
    at(title(b)+(dagger?"T†":"T")+" · magic state");
    prepare(b,2,prefix+"magic",dagger?"T†":"T");
    const data=noise(b,prefix+"couple"),anc=noise(b,prefix+"ancilla");
    pair("CX",root,a,(u,v,j)=>{cx(u,v);data(u,j);anc(v,j)});
    measure(b,2,prefix,record);
    decode(b,2,prefix,record,false);
    at(title(b)+"Phase feedback");
    batch("Copy",a,root+1,1,P,(u,v)=>B(v,bit(u)));
    line.spread(root+1,n,1);
    const out=noise(b,prefix+"gate");
    pair(phaseGate(dagger),root+1,root,(u,v,j)=>{
      if(bit(u)&&q(v)&1)Q(v,q(v)^2);
      out(v,j);
    });
  }
  function coupled(b,c,site,op="CX",flag=null){
    const one=noise(b,site),two=noise(c,site);
    line.paired(op,base(b)<base(c),(x,y,j)=>{
      if(flag==null||bit(flag+j*P))cx(x,y);
      one(x,j);two(y,j);
    });
    if(flag!=null)line.parts.at(-1).flag=flag;
  }

  function hadamard(b,site){
    at(title(b)+"Hadamard");
    const gate=noise(b,site);
    all("H",base(b),(i,_,j)=>{h(i);gate(i,j)});
  }

  function readGrid(){
    // Simultaneous Z measurements end both quantum lifetimes. The two
    // words remain as classical bits while the decoders run in order.
    at(kind==="measure"?"Bell measurements":"Readout");
    const reads=regs.map(b=>{
      frame(b,0,b.event.meter.coupled,"meter input");
      return reader(b,"",b.event.meter,0);
    });
    batch("MZ",0,null,n*regs.length,P,(i,_,j)=>reads[Math.floor(j/n)].sample(i,null,j%n));
    for(const read of reads)read.check();
    for(const [i,b] of regs.entries()){
      decode(b,0,"",b.event.meter,false);
      if(kind==="measure"&&L)line.parts.at(-1).bellOutput=1-i;
    }
  }

  function fixGrid(b){
    const root=base(b);
    for(const [k,axis] of ["X","Z"].entries()){
      at(title(b)+"Pauli "+axis+" · correction bit");
      const delta=Number(change?.bits?.[k]??0);
      batch("Tap",root+1,null,1,P,i=>B(i,Number(group.bits[k])^delta));
      line.parts.at(-1).axis=axis;
      const first=line.parts.length;
      line.spread(root+1,n,1);
      if(n>1)line.parts[first].fanoutAxis=axis;
      line.parts.at(-1).axis=axis;
      const gate=noise(b,"fix."+axis.toLowerCase());
      // These are intentional logical Paulis. They commute through a
      // relative error frame up to phase. Disabled gates still have noise.
      // A different intentional Pauli changes the logical frame by a
      // transversal X or Z. The baseline still tracks only physical errors.
      pair(axis,root+1,root,(_,v,j)=>{
        if(delta)Q(v,q(v)^(1<<k));
        gate(v,j);
      });
      line.parts.at(-1).logical=true;
    }
  }
  function exchangeBlocks(mem,b){
    const left=Math.min(base(mem),base(b)),meter=b.path==="meter";
    const site=meter?"mr":(b.open?"enter.":"exit.")+b.path;
    const pulse=b.owner.switches.find(s=>s.line===fabric.line(b.path)&&
      s.source===b.owner.issue-Number(b.path==="CS.b"));
    at(title(b)+"Switch control");
    batch("Tap",left+1,null,1,P,i=>B(i,Number(!!pulse?.active)));
    // Store only geometry here. The same arm can carry different
    // instructions on different visits to this cached switch.
    line.parts.at(-1).arm=regs.indexOf(b);
    line.spread(left+1,n,1);
    if(line.broadcast&&n>1)line.parts.at(-1).pulse=pulse;
    at(title(b)+"Interleave");
    line.shuffle(left);
    // Each local classical latch (left flag) is alongside the two
    // adjacent data sites. It enables three consecutive local CNOTs.
    coupled(mem,b,site+".1","If CX",left+1);
    coupled(b,mem,site+".2","If CX",left+1);
    coupled(mem,b,site,"If CX",left+1);
    at(title(b)+"Separate");
    line.shuffle(left,true);
  }

  for(const b of regs){
    const meter=b.path==="meter";
    if(fresh(b)){
      at(title(b)+"Prepare");
      prepare(b,0,"prepare",meter||kind==="prepare"?"1":"0");
    }
  }
  // The two original move locations are both layers of this link.
  // CompiledLine restores any projected SWAPs to their actual links.
  at("Incoming blocks");
  batch("Transfer",0,null,1,P,()=>{});
  line.gates--;
  for(const index of [1,2]){
    line.at=line.width-1+index/3;
    for(const b of regs){
      if(group||(b.path!=="meter"&&b.name!=="edge")){
        const hit=noise(b,"move"+index);
        for(let j=0;j<n;j++)hit(base(b)+P*j,j);
      }
    }
  }
  const mem=regs.find(b=>b.path==="mem");
  for(const b of regs){
    if(mem&&(b.open||b.exit))exchangeBlocks(mem,b);
  }
  if(partner){
    const [a,b]=regs;
    inject(a,false,"t.");inject(b,false,"t.");
    const jointCX=site=>{
      at("CS · "+site.toUpperCase()+" · interleave");
      line.shuffle(0);coupled(a,b,site);line.shuffle(0,true);
    };
    jointCX("cx1");
    inject(b,true,"tdg.");
    jointCX("cx2");
  }
  if(kind==="bell"||kind==="measure"){
    const [a,b]=regs;
    if(kind==="bell")hadamard(a,"h");
    at("Bell pair · interleave");
    line.shuffle(0);
    coupled(a,b,"cx");
    at("Bell pair · separate");
    line.shuffle(0,true);
    if(kind==="measure")hadamard(a,"h");
  }
  const consumed=kind==="measure"||kind==="read";
  if(consumed)readGrid();
  if(kind==="fix")fixGrid(regs[0]);
  if(kind==="S"){
    const gate=noise(regs[0],"gate");
    at(title(regs[0])+"Transversal phase");
    all(phaseGate(false),0,(i,_,j)=>{
      if(q(i)&1)Q(i,q(i)^2);
      gate(i,j);
    });
  }
  for(const b of regs){
    if(b.gate&&b.path==="meter"){
      at("Meter · readout");
      measure(b,0,"",b.event);
      decode(b,0,"",b.event,false);
    }
    if(b.gate&&b.path==="T")inject(b,false,"");
    if(b.gate&&b.path==="H")hadamard(b,"gate");
    if(b.exit){
      at(title(b)+"Discard");
      all("Drop",base(b),i=>line.put(i,0));
    }
  }
  for(const b of regs){
    if(b.exit||consumed)continue;
    frame(b,0,b.event.before,"before recovery");
    if(L&&kind!=="bell"){recover(b,0);recover(b,1)}
    frame(b,0,b.event.after,"output");
  }
  at("Output");
  batch("Out",0,null,line.height,1,i=>{if(i%P)line.put(i,0)});
  line.gates-=line.height; // output boundary
  for(const key of faults.keys())line.check(false,"Unused fault "+key);
  return line.finish();
}

