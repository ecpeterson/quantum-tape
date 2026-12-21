// Compare two local replays conditioned on the same measurement samples.
// Each segment names a home wire. Its physical lane depends on the SWAP
// schedule. A classical scratch value dies on its last read, even if the
// simulator keeps the stale value in the register until the next write.
const faultDelta=(()=>{
  function trace(line,options={}){
    const other=line.replay(options);
    const outputs={},decoded={},segments=[],links=[],branches=[];
    const changed=new Set(),active=new Map();
    const pitch=line.pitch,block=line.block;
    function start(wire,from,bit){
      const span={wire,from,to:from,bit};
      changed.add(wire);
      segments.push(span);
      return span;
    }
    // The quantum histories contain every frame transition, with
    // transport noise restored to the actual buffer or advance layer.
    // Merge all changes at the *same* layer before testing equality.
    for(let i=0;i<line.height;i++){
      const a=line.history[i],b=other.history[i];
      let j=0,k=0,v=0,w=0,span;
      while(j<a.length||k<b.length){
        const t=Math.min(a[j]??Infinity,b[k]??Infinity);
        while(a[j]===t){v=a[j+1];j+=2}
        while(b[k]===t){w=b[k+1];k+=2}
        if(v>0&&v<5&&v!==w){
          span??=start(i,t,false);
        }else if(span){
          span.to=t;
          span=null;
        }
        if(v>=5&&v!==w)changed.add(i);
      }
      if(span)span.to=line.width;
    }
    function read(i,x){
      const span=active.get(i);
      if(span)span.to=x;
      return !!span;
    }
    function write(i,x,combine=false){
      if(!changed.has(i))return false;
      if(line.value(i,x)===other.value(i,x)){
        active.delete(i);
        return false;
      }
      if(!combine||!active.has(i))active.set(i,start(i,x,true));
      return true;
    }
    function link(x,from,to,bit=true){links.push({x,from,to,bit})}
    function pauli(i,x){
      return changed.has(i)?(line.value(i,x-1/3)-1)^(other.value(i,x-1/3)-1):0;
    }
    // Reconstruct dependencies only where a value actually changed.
    // A disabled CX is idle. Paired operands are interleaved physically,
    // but the gate logic always addresses their original home wires.
    for(const part of line.parts){
      const {gate:x,op,count,step}=part;
      if(x==null||op==="Out"||op==="Transfer"||op==="Ready"||op==="H")continue;
      let phase=false;
      for(let j=0;j<count;j++){
        if(part.hold){
          const a=part.base+j*pitch,b=a+block;
          const from=part.first?a:b,to=part.first?b:a;
          if(part.flag!=null&&line.value(part.flag+j*pitch,x)===5)continue;
          if(pauli(from,x)&1)link(x,from,to,false);
          if(pauli(to,x)&2)link(x,to,from,false);
          continue;
        }
        const a=part.a+j*step,b=part.b==null?null:part.b+j*step;
        if(op==="CX"){
          if(pauli(a,x)&1)link(x,a,b,false);
          if(pauli(b,x)&2)link(x,b,a,false);
        }else if(op==="MZ"||op==="MX"||op==="Tap"||op==="Clear"){
          write(a,x);
        }else if(op==="Broadcast"){
          if(read(a,x))link(x,a,b);
          for(let i=a+pitch;i<=b;i+=pitch)write(i,x);
        }else if(op==="Copy"){
          if(read(a,x))link(x,a,b);
          write(b,x);
        }else if(op==="XOR"||op==="AND"){
          const source=read(a,x);
          read(b,x);
          const result=write(b,x,true);
          if(source&&(op==="XOR"||result))link(x,a,b);
        }else if(b!=null&&read(a,x)){
          link(x,a,b);
          if(op==="S"||op==="S†")phase=true;
        }
      }
      // A flipped magic-state feedforward bit changes a logical phase
      // branch. This change is not in general representable as a Pauli.
      if(phase)branches.push({register:line.names[Math.floor(part.b/block)],axis:op});
    }
    for(const [j,name] of line.names.entries()){
      const base=j*block;
      if(line.state[base]>=5){
        // Destructive meters expose only the decoded output bit.
        if(read(base,line.width))decoded[name]=1;
        continue;
      }
      let x=0n,z=0n;
      for(let k=0;k<line.n;k++){
        const i=base+k*pitch;
        const delta=(line.state[i]-1)^(other.state[i]-1);
        if(delta&1)x|=1n<<BigInt(k);
        if(delta&2)z|=1n<<BigInt(k);
      }
      if(x||z)outputs[name]=[x,z];
    }
    const end=segments.reduce((t,s)=>Math.max(t,Math.round(3*Math.min(line.width-1,s.to))),-1);
    return {outputs,decoded,branches,segments,links,end,count:changed.size};
  }

  function draw(p,line,delta){
    if(!delta)return;
    const detail=p.dx>=3.2&&p.dy>=3.5;
    // With thousands of parallel pulses, inspecting every batch for
    // every changed leaf would be quadratic. Below lane resolution only
    // the travelling operand and whole-block shuffles have visible
    // displacements. Index those breakpoints once for this viewport.
    let moves;
    if(!detail&&delta.count>100){
      moves=new Map();
      const add=(i,part)=>{
        if(!moves.has(i))moves.set(i,[]);
        moves.get(i).push(part);
      };
      for(const part of line.parts){
        if(!p.cols(part.start,part.end))continue;
        if(part.zip||part.hold){
          for(let i=0;i<2*line.block;i++)add(part.base+i,part);
        }else if(part.size*p.dy>=.65){
          for(let j=0;j<part.count;j++)add(part.a+j*part.step,part);
        }
      }
    }
    const empty=[];
    const seen=moves&&p.dy<1.35?new Set():null;
    const halo=detail?Math.max(3,Math.min(8,p.scale*.56)):4.2;
    function stroke(x,y,u,v,bit){
      if(!p.rows(Math.min(y,v),Math.max(y,v)))return;
      const a=p.X(x),b=p.Y(y),c=p.X(u),d=p.Y(v);
      if(seen){
        const key=[a,b,c,d].map(Math.round).join(",");
        if(seen.has(key))return;
        seen.add(key);
      }
      p.stroke(a,b,c,d,detail?"#ffb52971":"#ffcb5ee0",halo);
      p.stroke(a,b,c,d,detail?"#be4c0aaf":"#c44a0d",detail?1.35:1.7,bit);
    }
    const first=Math.max(0,Math.floor(p.x0)-1),limit=Math.min(line.width-1,Math.ceil(p.x1)+1);
    const columns=new Map();
    function lane(i,x){
      if(!columns.has(x))columns.set(x,line.column(x));
      return columns.get(x).map(i)+.5;
    }
    for(const s of delta.segments){
      const {wire,from,to,bit}=s;
      if(to<p.x0-1||from>p.x1+1||first>limit)continue;
      if(!detail){
        // A non-travelling operand is displaced by at most one lane.
        // Keep those breakpoints wherever the individual lane is visible.
        const full=!moves||p.dy>=1.35&&p.rows(wire-1,wire+2);
        ribbonDraw.track(p,line,wire,s,(x,y,u,v)=>stroke(x,y,u,v,bit),
          full?line.parts:moves.get(wire)??empty);
        continue;
      }
      const start=Math.max(first,Math.floor(from)),end=Math.min(limit,Math.floor(to));
      if(start>end)continue;
      // Follow both physical hops through every visible station.
      // The output of phase 2 is at the next station's gate site.
      let y=lane(wire,start);
      if(!p.rows(y-(end-start+1),y+(end-start+1)))continue;
      if(from<0&&start===0)stroke(0,y,ribbonDraw.site(0,0),y,bit);
      for(let x=start;x<=end;x++){
        const gate=ribbonDraw.site(x,0),buf=ribbonDraw.site(x,1);
        if(to<=x)break;
        if(x===line.width-1){
          stroke(gate,y,line.width,y,bit);
          break;
        }
        const next=lane(wire,x+1);
        if(from<=x)stroke(gate,y,buf,y,bit);
        if(from<=x+1/3)stroke(buf,y,ribbonDraw.site(x,2),next,bit);
        y=next;
      }
    }
    for(const {x,from,to,bit} of delta.links){
      if(!p.cols(x,x))continue;
      const at=ribbonDraw.site(x,0);
      stroke(at,lane(from,x),at,lane(to,x),bit);
    }
  }
  return {trace,draw};
})();
