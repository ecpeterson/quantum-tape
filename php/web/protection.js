// §5.1. Unpack one protected Boolean output at a time. A column contains
// consecutive source ticks, and each plane is one lane or decoder gate.
// The Python simulator propagates flips relative to an ideal basis word.
function* bitFaults(run){
  for(const {stage,tick,size,planes} of run.protection??[]){
    for(const [plane,mask] of planes){
      const event=i=>({stage,t:tick+i%size,wire:Math.floor(i/size),plane});
      if(Array.isArray(mask)){
        for(const i of mask)yield event(i);
      }else{
        let bits=BigInt(mask);
        while(bits){
          const low=bits&-bits;
          yield event(low.toString(2).length-1);
          bits^=low;
        }
      }
    }
  }
}

function protectedBit(run,sample){
  const {stage,wire,t}=sample,n=run.lanes,L=run.levels;
  const route=stage.startsWith("route.");
  const [,name,delay]=stage.split(".");
  const source=route?run.routing[name][+delay]:run.signals[stage][wire];
  const actual=Number(source[t]);
  const batch=run.protection.find(b=>b.stage===stage&&t>=b.tick&&t<b.tick+b.size);
  let flips=0n,logic=0n,change=0;
  const events=[];
  if(batch){
    const pos=batch.size*wire+t-batch.tick;
    for(const [lane,mask] of batch.planes){
      if(!(Array.isArray(mask)?mask.includes(pos):bitAt(mask,pos)))continue;
      events.push(lane);
      if(lane<n)flips|=1n<<BigInt(lane);
      else logic|=1n<<BigInt(lane-n);
    }
    const record=run.classical.find(b=>b.stage===stage&&b.tick===batch.tick);
    change=bitAt(record.changes,pos);
  }
  // Logical complementation flips all leaves. For the diagram choose
  // the all-zero or all-one representative. The protected output is
  // independent of this choice of representative in the Steane coset.
  const before=actual^change;
  const word=flips^(before?(1n<<BigInt(n))-1n:0n);
  const pass={word,logic};
  const result=L?wiring.root(pass,n).output:Number(word);
  const d=6,out=d+L*fabric.depth+2;
  const site=i=>i<n?{x:3,y:i+.5}:fabric.logicPoint({n},d,-.19,i-n);
  const plane=sample.plane??events[0],pin=site(plane??0);
  let other;
  if(events.includes(plane)){
    other={...pass};
    if(plane<n)other.word^=1n<<BigInt(plane);
    else other.logic^=1n<<BigInt(plane-n);
    other.result=L?wiring.root(other,n).output:Number(other.word);
  }
  return {n,L,d,out,pass,other,plane,events,pin,site,stage,wire,t,actual,before,result,
    width:out+2,height:Math.max(7,n),label:stage+"["+wire+"]"};
}

function drawProtectedBit(p,g){
  const {n,L,d,out,pass,events,site,before,result}=g;
  const headers=[[0,d,"Basis lanes"]];
  for(let i=0;i<L;i++)headers.push([d+fabric.depth*i,d+fabric.depth*(i+1),"Steane decoder · L"+(i+1)]);
  headers.push([out-2,out+2,"Output"]);
  const stride=Math.max(1,Math.floor(.5/p.dy));
  p.c(1,.5,1,n-.5,before);
  p.each(.5,Math.ceil(n/stride),stride,(j,y)=>{
    const i=j*stride,v=bitAt(pass.word,i);
    p.c(1,y,3,y,before);
    p.logic(3,y,"=",v,"Basis lane "+i);
    p.c(3,y,d,y,v);
    if(i%7===0||p.dy>=14)p.row(i,.75,"Lane "+i,"");
  });
  if(L)wiring.decode(p,g,{y:0},pass,d,null,.5);
  p.c(out-2,.5,out,.5,result);
  p.logic(out,.5,"OUT",result,"Protected bit");
  if(g.other){
    function affected(x,y,u,v){
      p.wire(x,y,u,v,"#ffb52991",4.8);
      p.wire(x,y,u,v,"#c44a0d",1.9,true);
    }
    if(g.plane<n)affected(3,g.pin.y,d,g.pin.y);
    if(L)wiring.changedBits(p,pass,g.other,(s,bits)=>wiring.decode(s,g,{y:0},bits,d,null,.5),affected);
    if(result!==g.other.result)affected(out-2,.5,out,.5);
  }
  for(const lane of events){
    const {x,y}=site(lane);
    p.alert(x,y,lane<n?"Bit flip · lane "+lane:"Decoder flip · gate "+(lane-n));
  }

  p.finish("Bit "+g.wire,headers);
  return `${g.label} · source tick ${g.t} · ${g.n} lanes · ${events.length} net flip${events.length===1?"":"s"} · ${before} → ${result}`;
}

function protectionInspector(g,inspected){
  const count=g.events.filter(i=>i<g.n).length;
  const changed=g.actual!==g.before;
  const label=changed?"Output changed":g.events.length?"Output preserved":"Clean block";
  return heading("§5.1 · Source tick "+g.t,g.label,
    "One Boolean output enters a fresh basis block. The diagram uses all zeros or all ones for the ideal word, then applies the recorded flips.")+
    block(label,line("Before protection",g.before)+line("Lane flips",count)+
      line("Decoder flips",g.events.length-count)+line("After protection",g.actual))+
    (g.other?block("Selected fault",'<p>Amber follows the changed decoder wires. '+
      (g.result===g.other.result?"The flip is contained inside this block.":"The flip reaches the protected output.")+"</p>"):"")+
    block("Probe","<p>"+xml(inspected||"Click any decoder gate for its output. Next bit fault follows the simulator’s processing order.")+"</p>")+
    (g.actual!==g.result?'<p class="danger">Reconstructed bit disagrees with the trace.</p>':"");
}

