// §5.1. Each control bank is drawn in parallel at the source issue of
// the selected register. A nonzero delay labels an edge from another time.
function interfaceLayout(run,t){
  const banks=controlGraph(run,t);
  let height=0,width=0,count=0,ones=0;
  for(const bank of banks){
    bank.y=height;
    bank.h=Math.max(38,...bank.layers.map(l=>l.nodes.length));
    bank.x=j=>1.8+3.2*j;
    bank.pos=(j,i)=>bank.y+(i+.5)*bank.h/bank.layers[j].nodes.length;
    height+=bank.h+8;
    width=Math.max(width,bank.x(bank.layers.length));
    for(const layer of bank.layers) for(const n of layer.nodes){count++;ones+=n.bit;}
  }
  return {width,height,banks,count,ones,t};
}

function drawInterface(p,world){
  const gateSymbol={AND:"∧",OR:"∨",XOR:"⊕",ADV:"A",DELAY:"D",MASK:"∧",PASS:"=",FAN:"F",IN:"IN"};
  for(const bank of world.banks){
    const {layers,x,pos,name,y,h}=bank;
    if(!p.rows(y,y+h))continue;
    p.band(0,y,world.width,h,"#f8fafc");
    p.row(y,h,name,fmt(layers.reduce((n,l)=>n+l.nodes.length,0))+" bits");
    for(const [j,layer] of layers.entries()){
      if(!p.cols(x(j)-7,x(j)+1))continue;
      for(const [i,node] of layer.nodes.entries()){
        const a=x(j),b=pos(j,i);
        for(const input of node.inputs){
          const l=input.layer,external=l<0;
          const u=external?a-1.16:x(l),v=external?b:pos(l,input.wire);
          if(!p.rows(Math.min(b,v),Math.max(b,v)))continue;
          const color=wiring.classical(input.bit);
          p.c(u,v,a,b,input.bit);
          if(p.dy>=13&&p.dx>=27&&input.t!==world.t){
            const dt=input.t-world.t;
            p.textLabel(p.X(a-.64),p.Y(b)-5,(dt>0?"+":"")+dt,color,9);
          }
        }
      }
    }
    for(const [j,layer] of layers.entries()){
      if(!p.cols(x(j),x(j)))continue;
      for(const [i,n] of layer.nodes.entries()){
        const a=x(j),b=pos(j,i);
        if(!p.rows(b,b))continue;
        const inputs=n.inputs.map(v=>(v.name??layers[v.layer].name)+"["+v.wire+"]@"+v.t+" = "+v.bit);
        const tag=`${name}.${layer.name}[${i}] · ${n.op} · ${inputs.join("  /  ")}`;
        const hit=p.logic(a,b,gateSymbol[n.op],n.bit,tag);
        const sample={stage:name+"."+layer.name,wire:i,t:world.t};
        if(hit)hit.sample=sample;
        if(n.changed){
          const alert=p.alert(a,b,tag+` · protection changed ${n.before} to ${n.bit}`);
          if(alert)alert.sample=sample;
        }
        if(j===layers.length-1)p.c(a,b,a+1.6,b,n.bit);
      }
      if(p.dy>1)p.textLabel(p.X(x(j)),p.Y(y+h+3.8),layer.name,dim,
                            Math.min(11,p.dy*7),"center",600,3*p.dx);
    }
  }
  const longest=world.banks.reduce((a,b)=>b.layers.length>a.length?b.layers:a,[]);
  p.finish("Issue "+world.t,longest.map((l,j)=>[.2+3.2*j,3.4+3.2*j,"Layer "+j]));
}

// §2.2.1. Follow a Pauli generator through the adjacent-gate realization.
// Intervals are sparse changes to the frame, not a lanes × depth matrix.
function probeEncoder(route,input,pauli){
  const starts=new Uint32Array(route.lanes),frame=new Uint8Array(route.lanes),segments=[],transfers=[];
  frame[input]=pauli;
  function set(q,value,end){
    if(frame[q]===value)return;
    if(frame[q])segments.push([q,starts[q],end,frame[q]]);
    starts[q]=end; frame[q]=value;
  }
  for(const [j,ops] of route.columns.entries()){
    for(const {kind,a,b} of ops){
      const u=frame[a],v=frame[b];
      if(kind==="H")set(a,(u>>1)|((u&1)<<1),j+1);
      if(kind==="CX"){
        const spread=(u&1)|(v&2);
        if(spread)transfers.push([a,b,j+1,spread,0]);
        set(a,u^(v&2),j+1);set(b,v^(u&1),j+1);
      }
      if(kind==="SWAP"){
        if(u)transfers.push([a,b,j+1,u,.38]);
        if(v)transfers.push([b,a,j+1,v,.38]);
        set(a,v,j+1);set(b,u,j+1);
      }
    }
  }
  const output=frame.slice();
  for(let i=0;i<frame.length;i++)set(i,0,route.depth+2);
  return {segments,transfers,output};
}

function drawRoute(p,world){
  const {route,probe}=world;
  const colors=["","#c35418","#6845d3","#aa376a"];
  const dy=p.dy;
  p.each(.5,route.lanes,1,(i,y)=>{
    p.q(0,y,world.width,y,"#afbad0");
    if(dy>12||i%7===0)p.row(y-.5,.35,"Leaf "+i,"",world.input===i);
  });
  for(const [lane,start,end,bits] of probe.segments){
    if(p.cols(start,end)&&p.rows(lane,lane+1)){
      p.stroke(p.X(start),p.Y(lane+.5),p.X(end),p.Y(lane+.5),colors[bits],dy>4?2.9:1.5);
    }
  }
  for(let col=Math.max(0,Math.floor(p.x0)-2);col<Math.min(route.depth,Math.ceil(p.x1));col++){
    const x=col+1;
    for(const {kind,a,b,level,group,gate} of route.columns[col]){
      if(!p.rows(a-1,a+2))continue;
      const y=a+.5,v=b+.5;
      const label=`L${level} · group ${group} · encoder gate ${gate+1} · ${kind} ${a}`+(kind==="H"?"":" → "+b);
      if(kind==="H")p.qgate(x,y,"H",wiring.blue,label);
      else if(kind==="CX")p.cx(x,y,v,wiring.focus,label);
      else if(p.dx<1.3){
        p.band(x,Math.min(y,v)-.1,Math.max(1,1/p.dx),1.2,"#8190ac79");
      }else{
        p.q(x-.38,y,x+.38,v,"#657897");p.q(x-.38,v,x+.38,y,"#657897");
        p.qgate(x,y,"×","#7c8ba9",label);p.qgate(x,v,"×","#7c8ba9",label);
      }
    }
  }
  for(const [a,b,x,bits,dx] of probe.transfers){
    if(!p.cols(x,x)||!p.rows(a-1,a+2))continue;
    p.stroke(p.X(x-dx),p.Y(a+.5),p.X(x+dx),p.Y(b+.5),colors[bits],p.dx>3?2:.7);
  }
  p.finish("Line",route.sections.map(s=>[s.start+.5,s.end+.5,`Level ${s.level}  ·  ${fmt(s.end-s.start)} columns`]));
}
