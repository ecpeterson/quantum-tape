// Wire-level expansion of the §4.3 gadgets. Quantum rails and basis-state
// controls use different drawing primitives. Values of classical nets come
// only from the recorded trajectory or its deterministic Boolean circuit.
const wiring=(()=>{
  let trees=new WeakMap(),treeTick;
  const blue="#426da7",anc="#818cc7",muted="#c6ccd9",focus="#6a42cd";
  const classical=v=>v==null?"#c6ccd9":v?"#00806c":"#8993a9";
  const bit=(word,i)=>word==null?null:bitAt(word,i);
  const ports=(p,x,y,u,v,b)=>{
    if(Math.abs(y-v)<.001)return p.c(x,y,u,v,b);
    p.c(x,y,u-.32,y,b);
    p.c(u-.32,y,u-.32,v,b);
    p.c(u-.32,v,u,v,b);
  };
  function tree(pass,n){
    if(!pass)return [];
    if(!trees.has(pass))trees.set(pass,decodeTree(pass,n));
    return trees.get(pass);
  }
  // At coarse scales only the root decoder is visible. Fold clean
  // children through the 128-entry table, preserving any noisy nodes.
  const clean=sequence(128).map(word=>decodeTree({word},7)[0][0]);
  const roots=new WeakMap();
  function root(pass,n){
    if(roots.has(pass))return roots.get(pass);
    let mask=BigInt(pass.word),logic=BigInt(pass.logic??0);
    for(let size=n;size>7;size/=7){
      let next=0n;
      for(let i=0;i<size/7;i++){
        const word=Number(mask&127n);
        const node=(logic&0xfffffffffn)?decodeTree({word,logic},7)[0][0]:clean[word];
        next|=BigInt(node.output)<<BigInt(i);
        mask>>=7n;
        logic>>=36n;
      }
      mask=next;
    }
    const node=logic?decodeTree({word:mask,logic},7)[0][0]:clean[Number(mask)];
    roots.set(pass,node);
    return node;
  }
  function encoder(p,g,row,x,ancilla,kind){
    const gates=recordings.microscope.encoder;
    const c=row.live?(ancilla?anc:blue):muted;
    const y=row.y+(ancilla ? .69 :.28);
    if(!p.cols(x,x+g.L*fabric.pitch))return;
    p.each(y,g.n,1,(i,w)=>p.qgate(x,w,i?"0":kind,c,`Prepare ${i?"0":kind} · lane ${i}`));
    for(let l=g.L;l>=1;l--){
      const stride=7**(l-1),span=7*stride;
      const start=x+fabric.pitch*(g.L-l)+1;
      if(!p.cols(start,start+20)) continue;
      p.each(y,g.n/span,span,(group,base)=>{
        if(p.dy*span<3){
          p.band(start,base,21,span*.78,ancilla?"#acb5df":"#819bc7");
          return;
        }
        for(const [j,[op,a,b]] of gates.entries()){
          const col=start+j;
          if(!p.cols(col,col))continue;
          const desc=`${kind} encoder · L${l} · group ${group} · gate ${j+1}`;
          const i=group*span+a*stride;
          if(op==="H")p.qgate(col,base+a*stride,"H",c,desc+` · H ${i}`);
          else p.cx(col,base+a*stride,base+b*stride,c,desc+` · CNOT ${i} → ${group*span+b*stride}`);
        }
      });
    }
  }

  // 9 check XORs, 14 literal ANDs, 7 correction XORs and 6 parity XORs.
  // The last XOR of each row goes to the next level's first child rail.
  function node(p,x,y,stride,n,level,group,recovery){
    const at=i=>y+stride*i, word=i=>n?(n.word>>i)&1:null;
    const name=`L${level} · group ${group} · `;
    const gates=[];
    function gate(col,row,symbol,value,desc){
      gates.push([x+col,at(row),symbol,value,name+desc]);
    }
    function link(i,j,u,v,b){
      if(!p.detail)return p.c(x+i,at(j),x+u,at(v),b);
      // Keep the unaltered measurement copy, syndrome and repair
      // returns on distinct tracks when they share a horizontal span.
      if(i===0){
        const tap=x+u-.5+j*.048;
        p.c(x,at(j),x+.12,at(j)-.2,b);
        p.c(x+.12,at(j)-.2,tap,at(j)-.2,b);
        p.c(tap,at(j)-.2,tap,at(v),b);
        p.c(tap,at(v),x+u,at(v),b);
      }else if(i===3){
        const tap=x+3.65+j*.26,dy=j===3?.09:-.09;
        p.c(x+3,at(j),tap,at(j),b);
        p.c(tap,at(j),tap,at(v)+dy,b);
        p.c(tap,at(v)+dy,x+u-.2,at(v)+dy,b);
        p.c(x+u-.2,at(v)+dy,x+u,at(v),b);
      }else ports(p,x+i,at(j),x+u,at(v),b);
    }
    const check=j=>n?(n.syndrome>>j)&1:null;
    for(const [j,lanes] of rows.entries()){
      const dest=j*3;
      let src=lanes[0],v=word(src);
      for(let i=0;i<3;i++){
        const z=lanes[i+1],k=i+1;
        link(k-1,src,k,dest,v);
        link(0,z,k,dest,word(z));
        v=n?.chains[j][i].value??null;
        gate(k,dest,"⊕",v,`s${j} XOR ${k}`);
        src=dest;
      }
    }
    for(let i=0;i<7;i++){
      const eq=bin3(i+1),first=n?.first[i]??null,select=n?.selected[i]??null;
      const change=n?(n.change>>i)&1:null,corrected=n?word(i)^change:null;
      link(3,0,6,i,check(0));
      link(3,3,6,i,check(1));
      link(6,i,8,i,first);
      link(3,6,8,i,check(2));
      link(8,i,10,i,select);
      link(0,i,10,i,word(i));
      gate(6,i,"∧",first,`s₁s₀ = ${eq.slice(1)}`);
      gate(8,i,"∧",select,`match ${eq}`);
      gate(10,i,"⊕",corrected,`corrected bit ${i} · change ${change??"—"}`);
      if(recovery){
        const b=at(i)+.21;
        // Effective flip after the noisy XOR. It fans out to every
        // descendant leaf of this child; the fan-outs combine by XOR.
        p.c(x+10,at(i),x+10,b,change);
        p.c(x+10,b,recovery-(level-1)*.14,b,change);
        const xp=recovery-(level-1)*.14;
        p.c(xp,b,xp,b+stride-1,change);
      }
      if(!i)continue;
      link(i===1?10:10+i,i-1,11+i,i,n?.parities[i-1]??null);
      link(10,i,11+i,i,corrected);
      gate(11+i,i,"⊕",n?.parities[i]??null,`output parity XOR ${i}`);
    }
    ports(p,x+17,at(6),x+19,y,n?.output??null);
    for(const args of gates)p.logic(...args);
  }

  function decode(p,g,row,pass,d,repair,offset=.69){
    const y=row.y+offset;
    if(!p.cols(d,repair||d+fabric.depth*g.L))return;
    const nodes=tree(pass,g.n);
    for(let l=0;l<g.L;l++){
      const x=d+l*fabric.depth,stride=7**l,span=7*stride;
      // Keep the long classical returns visible even if their source is off screen.
      if(!p.cols(x,repair||x+fabric.depth))continue;
      p.each(y,g.n/span,span,(group,base)=>{
        if(span*p.dy<3){
          p.band(x,base,18,span*.78,"#71b4aa");
          return;
        }
        node(p,x,base,stride,nodes[l]?.[group],l+1,group,repair);
      });
    }
  }

  function pass(p,g,row,plan,record,type,bitsOnly=false){
    if(!p.cols(plan.x,plan.out+1))return;
    const recovery=type==="X"||type==="Z",meter=type==="MR";
    const c=row.live?anc:muted, k=type==="Z";
    const state=recovery?(k?"0":"+"):type;
    const last=plan.out-1;
    const input=row.y+(meter ? .28 :.69);
    p.each(input,g.n,1,(i,y)=>{
      const data=row.y+i+.28;
      if(!meter&&!bitsOnly){
        p.q(plan.x,y,plan.m,y,c);
        p.cx(plan.cx,k?y:data,k?data:y,c,`${type} · pair ${i} · ${k?"ancilla → data":"data → ancilla"}`);
      }
      const measured=bit(record?.word,i);
      p.c(plan.m,y,plan.d,y,measured);
      p.logic(plan.m,y,k?"MX":"MZ",measured,`${type} · measure lane ${i} in ${k?"X":"Z"}`);
      if(meter)return;
      const on=recovery?bit(record?.repair,i):record?.decoded??null;
      if(recovery)p.logic(last,y+.21,"Σ",on,`L1–L${g.L} net repair · lane ${i}`);
      p.c(last,recovery?y+.21:y,plan.out,y,on);
      p.c(plan.out,y,plan.out,data,on);
      const action=recovery?type:((type==="T†")!==Boolean(g.L%2)?"S†":"S");
      p.qgate(plan.out,data,action,on?classical(1):muted,`${action} on lane ${i} · enable ${on??"—"}`);
    });
    if(!meter&&!bitsOnly)encoder(p,g,row,plan.x,true,state);
    if(g.L)decode(p,g,row,record,plan.d,recovery?last:null,meter ? .28 :.69);
    if(!recovery){
      const x=plan.d+g.L*fabric.depth;
      const b=record?.decoded??null;
      p.c(x,input,last,input,b);
      if(!meter)p.c(last,input,last,input+g.n-1,b);
      else p.logic(last,input,"OUT",b,"Meter · encoded readout input");
    }
  }

  // The folded decoder combines several scratch wires into one symbol.
  // Evaluate its exact same drawing twice. The sequence of edges depends
  // only on the geometry, so compare their bits in draw order.
  function changedBits(p,record,other,draw,stroke){
    const values=[];
    const skip=()=>{};
    const surface={...p,logic:skip,qgate:skip,band:skip,c:(x,y,u,v,b)=>values.push(b)};
    draw(surface,record);
    let i=0;
    surface.c=(x,y,u,v,b)=>{if(values[i++]!==b)stroke(x,y,u,v,true)};
    draw(surface,other);
  }
  function changedPass(p,g,row,plan,type,record,other,stroke){
    changedBits(p,record,other,(s,bits)=>pass(s,g,row,plan,bits,type,true),stroke);
  }

  function paintRow(p,g,row,target){
    const {path,owner,event,gate,exit,open}=row, base=row.y+.28;
    const spare=event!==owner, selected=event&&event===target;
    const c=!row.live?muted:selected?focus:spare?"#9dadd0":blue;
    const start=open||row.s===0?g.init:5;
    const stop=path==="meter"?g.magic.m:row.name==="edge"?g.cx2:
      exit?g.op-1:g.output;
    const cold=row.s===0&&(!owner||owner.issue<g.run.width);
    p.each(base,g.n,1,(i,y)=>{
      p.q(cold?g.init:start,y,stop,y,c);
      if(row.s===0&&!cold)p.q(5,y,start,y,c);
      if(path!=="meter"&&row.name!=="edge"){
        for(let j=0;j<2;j++){
          const x=g.move+j;
          p.qgate(x,y,"×",c,`SWAP ${j+1} · travelling output ${i}`);
        }
      }
      if(gate&&path==="H")p.qgate(g.op,y,"H",c,`Transversal H · lane ${i}`);
      if(exit&&path!=="meter")p.qgate(stop,y,"⌀",c,"Discard auxiliary wire");
    });
    if(open||cold)encoder(p,g,row,g.init,false,path==="meter"?"1":"0");
    if(gate&&path==="meter")pass(p,g,row,g.magic,event,"MR");
    if(gate&&["T","CS.a","CS.b"].includes(path)){
      pass(p,g,row,g.magic,event?.injections?.[0],"T");
      if(path==="CS.b")pass(p,g,row,g.dagger,event?.injections?.[1],"T†");
    }
    if(!exit&&g.L){
      pass(p,g,row,g.X,event?.recovery?.[0],"X");
      pass(p,g,row,g.Z,event?.recovery?.[1],"Z");
    }
  }

  // A delay at station s carries the instruction issued at t−s.
  // CS.b samples the next delayed copy of the same pulse.
  function switches(p,g,used,t){
    for(const [j,[name,delays]] of Object.entries(g.run.routing??{}).entries()){
      const col=1+j;
      for(let d=0;d<delays.length;d++){
        const top=g.stations[d].top,val=bitString(delays[d],t-d);
        const y=d?top-.25:.5,next=g.stations[d].end-.25;
        p.c(col,y,col,next,val);
        const tap=p.logic(col,y,"D",val,`${name} delay ${d} · issue ${t-d}`);
        if(tap&&val!=null&&g.run.protection){
          tap.sample={stage:`route.${name}.${d}`,t:t-d,wire:0,visit:t};
        }
      }
    }
    for(const row of used){
      if((!row.open&&!row.exit)||row.name==="edge")continue;
      const main=used[g.stations[row.s].rows[0].idx],name=fabric.line(row.path);
      const d=row.s+Number(row.path==="CS.b");
      const pulse=row.owner?.switches.find(b=>b.line===name&&b.source===t-d);
      const value=pulse?Number(pulse.active):row.live?0:null;
      const col=g.sw+(row.path==="CS.b"?3:0);
      const ctrl=main.y-.23+Number(row.path==="CS.b")*.19;
      const bus=1+Object.keys(g.run.routing??{}).indexOf(name);
      if(d!==row.s)p.c(bus,g.stations[d].top-.25,bus+.2,ctrl,value);
      p.c(d===row.s?bus:bus+.2,ctrl,col+2,ctrl,value);
      for(let j=0;j<3;j++){
        const x=col+j;
        p.c(x,ctrl,x,row.y+g.n-.72,value);
        p.logic(x,ctrl,name,value,`${row.exit&&!row.open?"Exit":"Entry"} ${row.path} · switch ${j+1}`);
        const color=value?focus:"#b8bfd2";
        // Slightly stagger the transversal pairs within each switch.
        pairs(p,g,x,main.y+.28,row.y+.28,(i,a)=>{
          const b=row.y+i+.28;
          const u=x+(i%7-3)*.1;
          p.cx(u,j===1?b:a,j===1?a:b,color,`${name} · Toffoli ${j+1} · lane ${i} · control ${value??"—"}`);
        });
      }
    }
  }
  function bitString(w,t){return w?.[t]==null?null:Number(w[t])}
  function pairs(p,g,x,start,end,fn){
    if(!p.cols(x-.3,x+.3))return;
    // Keep a connection if either endpoint or the span between them
    // is visible. A close-up often shows only the target register.
    const stride=Math.max(1,Math.floor(.5/p.dy));
    const from=Math.max(0,Math.floor((p.y0-1-Math.max(start,end))/stride))*stride;
    const to=Math.min(g.n,Math.ceil(p.y1+1-Math.min(start,end)));
    for(let i=from;i<to;i+=stride)fn(i,start+i);
  }

  // Right margin = input ports at the next tick. A lane never changes its
  // index here. The only row permutations are switches inside the clock.
  function transfer(g,b,i,a,z,draw){
    const end=g.width-.6;
    if(b.s===g.run.width-1){
      const turn=end-2.3+1.9*i/g.n;
      draw(g.output,a+i,turn,a+i);
      draw(turn,a+i,turn,z+i);
      draw(turn,z+i,end,z+i);
    }else{
      draw(g.output,a+i,end-3,z+i);
      draw(end-3,z+i,end,z+i);
    }
  }
  function transfers(p,g,used,target){
    if(!p.cols(g.output,g.width))return;
    const end=g.width-.6;
    for(const b of used){
      if(b.exit)continue;
      const dest=used[b.next],a=b.y+.28,z=dest.y+.28;
      if(!p.rows(Math.min(a,z),Math.max(a,z)+g.n))continue;
      const color=!b.live?muted:b.event===target?focus:blue;
      const stride=Math.max(1,Math.floor(1/p.dy));
      for(let i=0;i<g.n;i+=stride){
        if(!p.rows(Math.min(a,z)+i,Math.max(a,z)+i))continue;
        transfer(g,b,i,a,z,(x,y,u,v)=>p.q(x,y,u,v,color));
        if(p.dy>13){
          p.qgate(end,z+i,"›",color,`Next tick · station ${dest.s} · ${dest.path} lane ${i}`);
        }
      }
    }
  }

  function draw(p,g,used,t,target=scope.target){
    // A long run should never retain expanded decoder trees for old ticks.
    if(treeTick!==t){trees=new WeakMap();treeTick=t}
    for(const row of used){
      if(!p.rows(row.y,row.y+g.n+1))continue;
      p.band(0,row.y-.11,g.width,g.n+.35,!row.live?"#f4f5f8":row.event===target?"#eeeaff":
        row.s%2?"#fafbff":"#ffffff");
      if(row.event===target&&g.L>1)p.band(5,row.y+7*follow.group,g.width-5,7,"#dfd7ff");
      if(!g.L||p.dy>=.52)paintRow(p,g,row,target);
      else density(p,g,row,target);
    }
    switches(p,g,used,t);
    transfers(p,g,used,target);
    const a=used.find(b=>b.path==="CS.a"&&b.gate),b=used.find(b=>b.path==="CS.b"&&b.gate);
    for(const x of [g.cx1,g.cx2]){
      const c=a.live&&b.live?blue:muted;
      pairs(p,g,x,b.y+.28,a.y+.28,(i,y)=>{
        const z=a.y+.28+i;
        const u=x+(i%7-3)*.1;
        p.cx(u,z,y,c,`CS · CNOT ${x===g.cx1?1:2} · lane ${i}`);
      });
    }
    for(const row of used){
      if(!p.rows(row.y,row.y+g.n+1))continue;
      const next=!row.exit?` → ${(row.s+1)%g.run.width}`:"";
      const role=row.path==="mem"?row.name:"q"+row.q;
      const label=`${row.s}  ${row.path}`,active=row.event===target;
      if(g.L&&p.dy>=34){
        // A magnified register can extend thousands of lanes off screen.
        // Keep both the station and the absolute leaf index in view.
        p.each(row.y,g.n,1,(i,y)=>p.row(y,.35,label,(row.live?role+" · ":"")+"lane "+i,active));
      }else p.row(row.y,g.n,label,row.live?role+next:"—",active);
    }
  }
  // A level-4 tick has over a million primitive operations. Below a
  // pixel per lane show the occupied regions until a leaf is resolvable.
  function density(p,g,row,target){
    const y=row.y,h=g.n;
    const base=row.live?(row.event===target?"#9882e5":"#adbedc"):"#d4dae5";
    p.band(5,y+h*.15,(row.exit?g.op:g.output)-5,h*.6,base);
    const segment=(plan,record,meter=false)=>{
      if(!p.cols(plan.x,plan.out))return;
      const stride=g.n/7;
      if(!meter){
        p.band(plan.x,y,plan.m-plan.x,h,base);
        // The outermost seven children still have distinct positions.
        for(const [j,[op,a,b]] of recordings.microscope.encoder.entries()){
          const x=plan.x+j+1,u=y+a*stride+.69;
          if(op==="H")p.qgate(x,u,"H",blue,"Outer H");
          else p.cx(x,u,y+b*stride+.69,anc,"Outer CNOT");
        }
      }
      const start=plan.d+(g.L-1)*fabric.depth;
      p.band(plan.d,y,start-plan.d,h,record?"#cbe5e1":"#dde3eb");
      if(p.cols(start,plan.out)){
        const data=record?root(record,g.n):null;
        node(p,start,y+.69,stride,data,g.L,0,null);
      }
      if(record?.repair&&BigInt(record.repair))p.band(plan.out-.6,y,1.2,h,"#007361");
    };
    if(row.gate&&["CS.a","CS.b","T"].includes(row.path)){
      segment(g.magic,row.event?.injections?.[0]);
      if(row.path==="CS.b")segment(g.dagger,row.event?.injections?.[1]);
    }
    if(row.path==="meter")segment(g.magic,row.event,true);
    if(!row.exit){segment(g.X,row.event?.recovery[0]);segment(g.Z,row.event?.recovery[1]);}
  }
  return {draw,changedBits,changedPass,transfer,tree,root,classical,blue,focus,bitString,decode};
})();
