// A single projected gate output can collect several faults, even the
// same Pauli twice. Match each SWAP to one occurrence and keep any
// ordinary faults at that output. The visit stores projected events first.
function* visitFaults(visit){
  const swaps=visit.swaps??[],bySite=new Map();
  for(let i=swaps.length-1;i>=0;i--){
    const s=swaps[i];
    if(!bySite.has(s.raw))bySite.set(s.raw,[]);
    bySite.get(s.raw).push(s);
  }
  for(const raw of visit.faults)yield {raw,swap:bySite.get(raw)?.pop()};
}

// Physical labels serve as stable targets for clicking and tracing a
// particular hit. The old circuit address remains available at swap.raw.
function swapAddress(swap){
  const {raw,x,phase,leaf,rail}=swap;
  return [raw.split(":")[0],"swap."+x+"."+phase+"."+(rail?"a":"d"),leaf,raw.at(-1)].join(":");
}

// §§4.2, 4.4, 6.1. Represent a routed line by disjoint gate batches.
// Each long-range quantum gate walks one input to its neighbor and
// restores the order. The optional classical wires convey bits directly.
// A "home" is a wire's fixed address between batches.
class CompiledLine {
  constructor(names,n,broadcast=false){
    this.names=names;
    this.n=n;
    this.broadcast=broadcast;
    this.savedStations=0;
    this.pitch=5; // data, flag, ancilla/readout, scratch, repair
    this.block=n*this.pitch;
    this.height=this.block*names.length;
    this.width=0;
    this.gates=0;
    this.exchanges=0;
    this.live=0;
    this.quantumSwaps=0;
    this.parts=[];
    this.sections=[];
    this.faults=[];
    this.history=Array.from({length:this.height},()=>[]);
    this.state=new Uint8Array(this.height);
    this.checks=0;
    this.failures=[];
    this.zipBase=null;
    this.at=-1;
  }
  label(i){
    const cell=Math.floor(i/this.pitch);
    return this.names[Math.floor(i/this.block)]+" "+["d","f","a","s","r"][i%this.pitch]+cell%this.n;
  }
  // 0 = unused, 1..4 = quantum I,X,Z,Y frame, 5..6 = classical 0,1.
  put(i,v){
    const old=this.state[i];
    if(old===v)return;
    // A wire live from station a through b (exclusive) uses 2(b-a)
    // transfers. An incoming wire is live at station 0.
    const change=Number(v>0&&v<5)-Number(old>0&&old<5);
    if(change){
      this.live+=change;
      this.quantumSwaps-=2*Math.max(0,this.at)*change;
    }
    this.state[i]=v;
    // Keep multiple changes at one gate (ideal operation followed by noise)
    // in order. Earlier samples use the value at the preceding station.
    this.history[i].push(this.at,v);
  }
  value(i,x){
    const changes=this.history[i];
    let a=0,b=changes.length/2;
    while(a<b){
      const j=(a+b)>>1;
      if(changes[2*j]<=x)a=j+1;
      else b=j;
    }
    return a?changes[2*a-1]:0;
  }
  q(i){return this.state[i]-1}
  bit(i){return this.state[i]-5}
  check(ok,where){
    this.checks++;
    if(!ok)this.failures.push(where);
  }
  mark(raw,wire,swap){
    if(!swap){
      const x=Math.floor(this.at);
      this.faults.push({raw,wire,x,phase:Math.round(3*(this.at-x))});
      return;
    }
    const {x,phase,leaf,rail}=swap;
    const actual=x+phase/3;
    this.check(wire%this.block===leaf*this.pitch+rail,"SWAP wire at "+swapAddress(swap));
    this.faults.push({raw:swapAddress(swap),wire,x,phase,swap});
    const delta="IXZY".indexOf(raw.at(-1));
    this.retimings??=new Map();
    if(!this.retimings.has(wire))this.retimings.set(wire,[]);
    this.retimings.get(wire).push({t:this.at,delta},{t:actual,delta});
  }
  // Python commutes a transport error along an uninterrupted wire to
  // a gate output. Keep that convention during replay and frame checks,
  // then undo it for display. Between the two dates the displayed frame
  // differs by that Pauli. A single sweep also handles overlapping waits,
  // cancellations and input faults that precede the first move layer.
  retime(){
    for(const [wire,events] of this.retimings){
      const history=this.history[wire];
      for(let j=0;j<history.length;j+=2)events.push({t:history[j],v:history[j+1]});
      events.sort((a,b)=>a.t-b.t);
      history.length=0;
      let code=0,mask=0,previous=0;
      for(let j=0;j<events.length;j++){
        const {t,v,delta}=events[j];
        if(v==null)mask^=delta;
        else code=v;
        if(events[j+1]?.t===t)continue;
        if(mask)this.check(code>=1&&code<=4,"SWAP on inactive wire "+this.label(wire));
        const current=mask?1+((code-1)^mask):code;
        if(current!==previous)history.push(t,current);
        previous=current;
      }
    }
    this.retimings=null;
    this.faults.sort((a,b)=>a.x-b.x||a.phase-b.phase);
  }
  stage(name){
    this.sections.push({name,start:this.width});
  }
  add(part,length){
    part.start=this.width;
    part.end=this.width+=length;
    part.section=this.sections.length-1;
    const stage=this.sections[part.section];
    stage.end=part.end;
    this.parts.push(part);
    return part;
  }
  // a,b are home addresses of the first pair, every other pair is
  // translated by step. Fast wires change the cost of signalling only.
  // Charge a station for the receiving gate, even on a long bus.
  batch(op,a,b,count,step,act){
    // A transversal S has one quantum operand. The two-operand S is
    // controlled by a classical bit from magic-state injection.
    const signal=b!=null&&["Copy","XOR","AND","X","Z","S","S†","Broadcast"].includes(op);
    const bus=this.broadcast&&signal;
    const walk=b==null?0:Math.max(0,Math.abs(b-a)-1);
    const size=bus?0:walk;
    if(this.zipBase!=null||count<1||a<0||Math.max(a,b??a)+(count-1)*step>=this.height||
       (b!=null&&(a===b||b<0||(count>1&&Math.abs(a-b)>=step))))
      throw Error("Invalid local batch "+[op,a,b,count,step]);
    const gate=this.width+size;
    if(signal&&op!=="Broadcast")this.savedStations+=2*walk;
    this.add({op,a,b,count,step,gate,size,bus},2*size+1);
    this.at=gate;
    this.exchanges+=2*size*count;
    this.gates+=count;
    for(let j=0;j<count;j++){
      const input=a+j*step;
      if(bus&&this.state[input]<5)throw Error("Fast wire needs a classical source");
      act(input,b==null?null:b+j*step,j);
    }
  }
  // Disjoint groups each have one sender and length-1 receivers. The
  // local design uses a serial chain of copies, each one pitch apart.
  spread(start,length,count){
    if(length<=1)return;
    const P=this.pitch,step=length*P;
    if(this.broadcast){
      this.savedStations+=(length-1)*(2*P-1)-1;
      this.batch("Broadcast",start,start+step-P,count,step,(u,last)=>{
        for(let v=u+P;v<=last;v+=P)this.put(v,this.state[u]);
      });
    }else{
      // Each Copy already accounts for its own walk. The fast design
      // also replaces the length-1 receiving stations by just one.
      this.savedStations+=length-2;
      for(let i=1;i<length;i++){
        this.batch("Copy",start+(i-1)*P,start+i*P,count,step,(u,v)=>this.put(v,this.state[u]));
        this.parts.at(-1).spread=true; // same logical stage as Broadcast
      }
    }
  }
  // A triangular nearest-neighbor shuffle interleaves two contiguous
  // blocks. After r layers the middle 2r wires alternate B and A.
  shuffle(base,undo=false){
    const m=this.block;
    if(base<0||base+2*m>this.height||base%m||
       this.zipBase!==(undo?base:null))throw Error("Invalid block permutation");
    this.add({op:"XCHG",base,undo,zip:true},m-1);
    this.exchanges+=m*(m-1)/2;
    this.zipBase=undo?null:base;
  }
  paired(op,first,act){
    const base=this.zipBase;
    if(base===null)throw Error("Blocks must be interleaved");
    const gate=this.width;
    this.add({op,base,hold:true,gate,first,count:this.n,step:2*this.pitch},1);
    this.gates+=this.n;
    this.at=gate;
    for(let j=0;j<this.n;j++){
      const a=base+this.pitch*j,b=a+this.block;
      act(first?a:b,first?b:a,j);
    }
  }
  finish(){
    if(this.zipBase!=null)throw Error("Unclosed block permutation");
    if(this.retimings)this.retime();
    this.sites=2*this.height*this.width;
    this.localWidth=this.width+(this.broadcast?this.savedStations:0);
    this.fastWidth=this.localWidth-this.savedStations;
    this.transports=2*this.height*(this.width-1);
    this.quantumSwaps+=2*this.live*(this.width-1);
    return this;
  }
  find(x){
    let l=0,r=this.parts.length;
    while(l<r){
      const j=(l+r)>>1;
      if(this.parts[j].end<=x)l=j+1;
      else r=j;
    }
    return this.parts[l];
  }
  // Incoming permutation into station x, with gates acting AFTER it.
  // map(i) gives the physical lane of home i, home(i) its inverse.
  column(x){
    const part=this.find(x),m=this.block;
    const c={x,part,gate:part.gate===x,swap:null};
    if(part.zip||part.hold){
      const {base,undo}=part;
      const d=x-part.start+1, r=part.hold?m-1:undo?m-1-d:d;
      const mid=base+m,left=mid-r,right=mid+r;
      if(part.zip){
        const k=undo?r+1:r;
        c.swap={a:mid-k,b:mid-k+1,count:k,step:2};
      }else{
        c.pair={a:base+Number(!part.first),b:base+Number(part.first),count:part.count,step:part.step};
      }
      c.map=i=>i<left||i>=right?i:i<mid?left+1+2*(i-left):left+2*(i-mid);
      c.home=i=>i<left||i>=right?i:((i-left)%2?left:mid)+Math.floor((i-left)/2);
      return c;
    }
    const {a,b,size,count,step,gate}=part;
    const dir=Math.sign((b??a)-a);
    const distance=size-Math.max(0,Math.abs(x-gate)-Number(x<gate));
    const moved=a+dir*distance;
    if(!c.gate)c.swap={a:moved-dir*(x<gate?1:-1),b:moved,count,step};
    else c.pair={a:moved,b,count,step};
    const lo=Math.min(a,moved);
    function permute(i,reverse){
      if(!distance)return i;
      const j=Math.floor((i-lo)/step);
      if(j<0||j>=count||i>lo+j*step+distance)return i;
      const begin=(reverse?moved:a)+j*step,end=(reverse?a:moved)+j*step;
      return i===begin?end:i+(reverse?dir:-dir);
    }
    c.map=i=>permute(i,false);
    c.home=i=>permute(i,true);
    return c;
  }
}

