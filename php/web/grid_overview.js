// §6.1. Keep the cell ports in coordinate order. Each presents one new
// slot per tick. Station 0 is local to each group. Only the drawing
// reserves space for inactive links, so schedule and noise counts do not
// depend on whether the fixed or compact layout is selected.
function gridLayout(run,shapes){
  const width=Math.max(...Array.from(shapes.values(),s=>s.width));
  const block=shapes.get("mem").block,gap=Math.max(1,Math.floor(run.lanes/2));
  const extra=Number(shapes.has("CS")||shapes.has("prepare"));
  const exchanges=run.events.filter(e=>e.kind==="exchange");
  const longest=exchanges.reduce((best,e)=>!best||best.path.length<e.path.length?e:best,null);
  const links=longest?longest.path.length-1:0;
  const rowHeight=block+gap,cellEnd=(run.side**2+extra)*rowHeight;
  const pair=2*block+gap,header=2*block,bank=2*links*pair+header;
  const start={bell:cellEnd+header,measure:cellEnd+bank+header};
  const link=g=>g.kind==="bell"||g.kind==="measure";
  const cellKey=cell=>cell[0]||cell[1]?"("+cell+")":"P";
  function position(group){
    const {kind,cell:[x,y],dir,hop}=group;
    if(link(group))return start[kind]+pair*(hop+(dir==="remote"?links:0));
    const i=y*run.side+x;
    return (i?i+extra:Number(kind==="prepare"))*rowHeight;
  }

  // The measurement overlay can also show a prior report waiting for
  // the receiver. Outside of that window draw an unvalued outline.
  let saved,idle;
  function snapshot(e){
    const rows=run.physical[e.tick].filter(link).map(group=>({
      group,y:position(group),g:shapes.get(group.kind)
    }));
    return {rows,feedback:gridFeedback.circuit(run,e),run,t:e.tick};
  }
  function place(world){
    world.width=width;
    world.height=cellEnd+(links?2*bank:0)-gap;
    for(const r of world.rows){
      r.y=position(r.group);
      if(!link(r.group))r.displayCode=cellKey(r.group.cell);
    }
    if(!links||world.feedback?.event.tick===world.t)return;
    const e=world.jump=world.feedback?.event??
      exchanges.findLast(e=>e.tick<world.t&&e.tick+run.slots>=world.t)??
      exchanges.find(e=>e.tick>world.t);
    if(e&&e.tick<world.t){
      if(saved?.t!==e.tick)saved=snapshot(e);
      world.previous=saved;
    }else{
      idle??=snapshot(longest);
    }
  }
  function backdrop(p,world){
    for(const r of world.rows){
      if(link(r.group))continue;
      const {kind,dir}=r.group;
      p.band(0,r.y,width,r.g.height,kind==="mem"&&!dir?"#f7f9fc":"#f1efff");
    }
    if(!links)return;
    const active=world.feedback?.event.tick===world.t;
    const e=active?world.feedback.event:world.jump;
    for(const kind of ["bell","measure"]){
      const top=p.Y(start[kind]-header),h=header*p.dy;
      const title=kind==="bell"?"Bell pairs · links between neighbors":"Bell measurements · reports and parity";
      const status=active?"Exchange at t "+world.t:world.previous?
        "From t "+e.tick+" · correction at t "+(e.tick+run.slots):
        "Idle"+(e?" · next exchange at t "+e.tick:"");
      p.rect(p.left,top,p.w,h,active?"#ebeafe":"#eff2f8");
      if(h>=10){
        p.textLabel(p.left+10,top+h/2,title,active?"#4931af":"#565f77",Math.min(11,h-1),"left",660,p.w*.5-12);
        p.textLabel(p.width-11,top+h/2,status,"#566281",Math.min(11,h-1),"right",540,p.w*.48-12);
      }
      const used=active?e.path.length-1:0;
      for(let i=0;i<links*2;i++){
        if(i%links<used)continue;
        const y=start[kind]+i*pair,right=shapes.get(kind).width;
        p.band(0,y,width,pair-gap,"#fafbfe");
        p.band(0,y,right,pair-gap,"#eef1f6");
        for(const j of [.5,1.5])p.wire(0,y+j*block,right,y+j*block,"#d4dbe8",.9);
        p.wire(right,y,right,y+2*block,"#d4dbe8");
      }
    }
  }
  function destinations(p,world){
    const active=world.feedback?.event.tick===world.t;
    for(const r of world.rows){
      const {kind,dir,bits}=r.group;
      if(link(r.group)||r.g.height*p.dy<9)continue;
      const x=p.X(r.g.width)+9,y=p.Y(r.y+r.g.height/2);
      if(x<p.left)continue;
      if(x+60>p.width)continue;
      const op=kind==="fix"?"Correct · X "+bits[0]+" · Z "+bits[1]:
        dir?"Receive":kind==="mem"?"Memory":kind;
      const changed=typeof faultTrail!=="undefined"&&faultTrail.carries(run,world.t,r,r.regs[0]);
      p.textLabel(x,y,r.code+" · "+op,changed?"#c44a0d":"#46577b",10,"left",600,p.width-x-5);
    }
    if(!links)return;
    const frame=active?world:world.previous??idle;
    const pin=active||world.previous;
    const e=frame.feedback.event;
    const x=p.X(shapes.get("bell").width)+55;
    const span=p.width-x;
    for(const r of frame.rows){
      const {kind,dir,cell,dest,hop}=r.group;
      if(!link(r.group))continue;
      const id=(kind==="bell"?"B":"M")+(hop+1+(dir==="remote"?e.path.length-1:0));
      if(!active)p.row(r.y,2*block-gap/2,id,"");
      if(kind!=="bell"||x<p.left||span<128||2*block*p.dy<10)continue;
      const y=p.Y(r.y+block);
      const name=dir==="primary"?"primary":"remote";
      const label=pin?cellKey(cell)+" → "+cellKey(dest):"Link "+(hop+1);
      p.textLabel(x,y,label+" · toward "+name,active?"#4b5680":"#858fa2",11,"left",530,span-5);
    }
    if(!active){
      drawGridFeedback(p,frame,null,null,world.previous?"waiting":"idle");
    }
  }
  return {place,backdrop,destinations};
}

// §§6.3–6.5. Fit both axes of each feedback circuit beside the measured
// blocks. The horizontal spacing shows dependencies in the periphery.
// The receiver tick marks when the bit re-enters a compiled ribbon.
function drawGridFeedback(p,world,selected,focus,mode="live"){
  const net=world.feedback;
  const idle=mode==="idle",current=mode==="live";
  const color=b=>idle?"#d6dce7":!current?(b?"#63918c":"#acb6cb"):b?"#00816d":"#8c97ac";
  const ink=current?"#34416a":"#7c889e",purple="#6045d9";
  const signal=current?gridFeedback.trace(net,focus):{path:[]};
  const {tracking,affected,amber,halo}=current?gridFeedback.highlights(world.run,world.t):
    {tracking:false,affected:()=>false};
  const path=new Set(tracking?[]:signal.path),accent=tracking?amber:purple;
  const tint=tracking?"#ffebcc":"#eae5ff";
  const lit=(route,node)=>affected(route,node.key)||path.has(node);
  for(const dir of ["primary","remote"]){
    const groups=world.rows.filter(r=>r.group.kind==="measure"&&r.group.dir===dir);
    const first=groups[0],last=groups.at(-1);
    const top=p.Y(first.y),height=p.Y(last.y+last.g.height)-top;
    const x0=Math.max(p.left,p.X(first.g.width)),w=p.width-x0;
    if(w<36||top>=p.height||top+height<=p.top)continue;
    const {side}=net,dy=height/(2*groups.length),pitch=height/(4*side+2);
    const labels=w>=178&&dy>=7.8,showBus=w>=254&&pitch>=7.6;
    // At site resolution a single branch could span millions of pixels.
    // Terminate each visible decoder lead with its named bus instead.
    const leadsOnly=height>4*p.height;
    const start=x0+(labels?40:2),bus=start+.27*(p.width-start);
    const end=p.width-(w>=408?146:w>=268?106:w>=190?78:w>=110?42:5);
    const wires=[],ports=[];
    function mark(x,y,r,label,probe){
      if(!current||x<p.left||x>p.width||y<p.top||y>=p.height)return;
      p.hotspot(p.worldX(x),p.worldY(y),r,label).feedback=probe;
    }
    function trace(a,b,x,y,bit,live){
      if(live)p.stroke(a,b,x,y,tracking?halo:"#c8bbff",Math.min(4,pitch+.5));
      const weight=live?1.8:Math.min(!idle&&bit?1.25:.95,pitch*.48);
      p.stroke(a,b,x,y,tracking&&live?amber:color(bit),weight,true);
    }
    if(dir==="remote")p.stroke(x0,top,p.width,top,"#d6ddea",.8);
    for(const route of net.routes){
      if(route.dir!==dir)continue;
      const {axis,basis,reports,target,due}=route;
      const destination=target+" · "+dir+" · t "+due;
      const center=top+height*(axis?.25:.75);
      const points=new Map();
      // Reverse the bus order on the inward chain, keeping adjacent
      // measurements close to their writers. Gate pairing stays fixed.
      for(const node of [...route.columns[0],...route.rows[0]]){
        const j=node.edge==="R"?1:0;
        const index=dir==="primary"?(j+1)*side-1-node.i:(1-j)*side+node.i;
        points.set(node.key,{x:bus,y:center+(index+.5-side)*pitch});
      }
      for(const {id,hop,value,bus:key,ideal} of reports){
        const row=groups[hop],lane=(1-axis)*row.g.block;
        // At bundle scale center the lead on its block. When lanes are
        // visible, use the physical d0 output of the measurement decoder.
        const y=p.Y(row.y+lane+(p.dy<1.35?row.g.block/2:.5));
        if(leadsOnly&&(y<p.top||y>p.height))continue;
        const live=tracking?affected(route,id):
          current&&focus.dir===dir&&focus.axis===axis&&focus.hop===hop&&!focus.empty;
        const cy=labels?Math.max(top+5,y):y;
        if(labels){
          const size=Math.min(10,dy);
          const here=live&&selected===row&&["read","decoded"].includes(focus.step);
          if(live)p.rect(x0+6,cy-size*.52,28,size+1,here?accent:tint);
          p.textLabel(x0+20,cy,idle?basis:basis+" "+value,idle?"#99a3b6":
            here?"white":live?accent:value?color(1):"#687693",size,"center",670);
        }
        if(current&&ideal!==value)p.dot(start-2,cy,Math.min(2.8,dy*.3),"#bf4d18");
        mark(x0+(labels?20:4),cy,Math.min(dy*.5,12),
          id+" · "+basis+" = "+value+" → "+key+" → "+destination,
          {dir,axis,hop,step:"decoded"});
        if(leadsOnly){
          trace(start,y,start+12,y,value,live);
          p.textLabel(start+16,y,key,live?accent:ink,10,"left",620);
        }else wires.push({y,node:points.get(key),value,live});
      }
      ports.push({route,center,points,destination});
    }
    if(leadsOnly)continue;
    // A white break distinguishes crossings from actual joins. Paint
    // the tracked report last so its color survives every crossing.
    for(const {y,node,value,live} of wires.sort((a,b)=>a.live-b.live)){
      const x=bus-(showBus?22:3);
      p.stroke(start,y,x,node.y,"white",3);
      trace(start,y,x,node.y,value,live);
      if(!showBus)trace(x,node.y,bus,node.y,value,live);
    }
    for(const {route,center,points,destination} of ports){
      const {axis,basis,op,target,due}=route;
      const selectedBit={dir,axis,hop:focus?.dir===dir?focus.hop:0};
      const title=basis+" → "+op+" · "+destination;
      const dx=(end-bus)/route.rows.length;
      const radius=Math.min(6,dy*.34,pitch*.51,dx*.18);
      function gate(node,x,y,r){
        const {value,key,inputs}=node;
        const ordered=inputs.map(input=>points.get(input.key)).sort((a,b)=>a.y-b.y);
        for(let i=0;i<2;i++){
          const pin=y+(i?1:-1)*r*.52,input=ordered[i];
          if(!input){
            trace(x-1.8*r,pin,x,pin,0,false);
            if(r>4&&dx>24)p.textLabel(x-2.6*r,pin,0,color(0),8);
            continue;
          }
          const bend=x-dx*.44;
          const wire=(x0,y0,x1,y1)=>trace(x0,y0,x1,y1,input.node.value,lit(route,input.node));
          wire(input.x+input.r,input.y,bend,input.y);
          wire(bend,input.y,bend,pin);
          wire(bend,pin,x,pin);
        }
        points.set(key,{x,y,r,node});
        if(tracking?affected(route,key):signal.node===node)p.dot(x,y,r+2,accent);
        if(r<1.5)p.dot(x,y,r,color(value));
        else p.dot(x,y,r,"white",color(value));
        if(r>=2.5){
          p.stroke(x-r*.63,y,x+r*.63,y,color(value),1.1);
          p.stroke(x,y-r*.63,x,y+r*.63,color(value),1.1);
        }
        mark(x,y,r+2,title+" · "+inputs[0].value+" ⊕ "+(inputs[1]?.value??0)+" = "+value,
          gridFeedback.choose(net,selectedBit,key));
      }
      for(const layers of [route.columns,route.rows]){
        for(const node of layers[0]){
          const {key,value}=node,point=points.get(key),{x,y}=point;
          const r=point.r=Math.min(4.75,pitch*.43,dx*.24);
          point.node=node;
          if(showBus)p.textLabel(x-12,y,key,lit(route,node)?accent:ink,Math.min(10,pitch),"center",580);
          if(tracking?affected(route,key):signal.node===node)p.rect(x-r-1.5,y-r-1.5,2*r+3,2*r+3,accent);
          p.rect(x-r,y-r,2*r,2*r,color(value));
          if(r>=3.2){
            p.stroke(x-r*.57,y-r*.36,x,y+r*.38,"white",1);
            p.stroke(x,y+r*.38,x+r*.57,y-r*.36,"white",1);
          }
          mark(x,y,r+1,key+" · wired OR = "+value+" · "+title,gridFeedback.choose(net,selectedBit,key));
        }
        for(const layer of layers.slice(1))for(const node of layer){
          const [a,b]=node.inputs.map(i=>points.get(i.key));
          gate(node,a.x+dx,b?(a.y+b.y)/2:a.y,radius);
        }
      }
      const out=route.nodes.get("final");
      gate(out,end,center,radius*1.35);
      if(w>=110&&height>=21){
        const active=lit(route,out),x=end+(w>=408?31:24);
        trace(end+radius*1.35,center,x-14,center,out.value,active);
        if(active)p.rect(x-14,center-6,28,12,tint);
        p.textLabel(x,center,idle?op:op+" "+out.value,active?accent:color(out.value),11,"center",700);
        mark(x,center,8,title+" = "+out.value,{...selectedBit,step:"return"});
        const caption=idle?(w>=268?dir:""):w>=408?destination:w>=268?target+" · t "+due:w>=190?target:"";
        if(caption){
          p.textLabel(x+16,center,"→ "+caption,affected(route,"return")?accent:ink,10,"left",580,p.width-x-19);
          mark(x+32,center,12,title,{...selectedBit,step:"tap"});
        }
      }
    }
  }
}
