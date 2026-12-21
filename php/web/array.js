// §§4.4, 5.3. Place complete interacting groups on the same local
// station axis. A joint gate connects two visits and occupies one row.
// Shorter rows end at their outputs. We add no idle transport or noise.
const ribbonArray=(()=>{
  let templates,source,wanted,layout;
  function reset(run,hits,encoder){
    source=run;templates=new Map();wanted=new Map();
    // Record the coordinates of the sampled outputs only. At L4, keeping
    // every group's per-wire state history for the overview is costly.
    for(const {swap,info:{site,index}} of hits){
      if(swap)continue;
      if(!wanted.has(site))wanted.set(site,new Set());
      wanted.get(site).add(index);
    }
    // At the end of the reset lap every station is occupied. Use that
    // tick's hardware coordinates for the entire shot, including fill
    // and drain. Index by the fixed port, never by the moving qubit.
    const gap=Math.max(1,Math.floor(run.lanes/2));
    const ports=[],groups=[];
    let width=0,height=0;
    for(const {g,regs} of liveGroups(run,run.width-1,encoder)){
      const row={y:height,width:g.width,block:g.block,stations:regs.map(b=>b.s)};
      // At either boundary a fresh edge register replaces a missing CS
      // arm. With no recovery to omit, its prepare/discard adds stations.
      if(!run.levels&&regs.some(b=>b.gate&&b.path==="CS.a")){
        const first=Math.min(...row.stations),last=Math.max(...row.stations)+run.ticks-1;
        for(const t of [first,last]){
          const used=fabric.tick(fabric.layout(run),t);
          row.width=Math.max(row.width,shape(run,t,visitGroup(used,"edge"),encoder).width);
        }
      }
      for(const b of regs)ports[b.idx]=row;
      groups.push(row);
      height+=g.height+gap;
      width=Math.max(width,row.width);
    }
    layout={ports,groups,width,height:height-gap};
  }
  function shape(run,t,regs,encoder){
    // Names change with the travelling slots. The gate schedule depends
    // only on the kind of arm, presence of fresh inputs, and boundaries.
    const key=regs.map(b=>b.open||b.exit||b.gate?
      [b.path,+b.open,+b.gate,+b.exit].join("/"):(b.s===0&&b.owner.issue<run.width?"init":"idle")).join(",");
    if(!templates.has(key)){
      const pins=regs.map(()=>new Map());
      const locate=(g,j,site,wire,i)=>{
        if(!wanted.get(site)?.has(i))return;
        const x=Math.floor(g.at),phase=Math.round(3*(g.at-x));
        pins[j].set(site+":"+i,{wire,x,phase});
      };
      const g=compileVisit(run,t,regs[0].name,encoder,locate);
      const {width,height,block,pitch,parts,column,find,transports,quantumSwaps,exchanges,gates}=g;
      templates.set(key,{width,height,block,pitch,parts,column,find,pins,transports,quantumSwaps,exchanges,gates,
        localWidth:g.localWidth,fastWidth:g.fastWidth});
    }
    return templates.get(key);
  }
  function* liveGroups(run,t,encoder){
    const used=fabric.tick(fabric.layout(run),t);
    const placed=new Set();
    for(const b of used){
      if(!b.live||placed.has(b.idx))continue;
      const regs=visitGroup(used,b.name);
      for(const reg of regs)placed.add(reg.idx);
      yield {g:shape(run,t,regs,encoder),regs};
    }
  }
  function build(run,t,encoder,hits,events){
    if(source!==run)reset(run,hits,encoder);
    const byName=new Map(),rows=[];
    const idle=new Set(layout.groups);
    let liveWidth=0,transports=0,quantumSwaps=0,gates=0,exchanges=0;
    for(const {g,regs} of liveGroups(run,t,encoder)){
      const port=layout.ports[regs[0].idx];
      idle.delete(port);
      const row={g,regs,y:port.y,faults:[]};
      for(const reg of regs)byName.set(reg.name,row);
      rows.push(row);
      liveWidth=Math.max(liveWidth,g.width);
      gates+=g.gates;transports+=g.transports;exchanges+=g.exchanges;
      quantumSwaps+=g.quantumSwaps;
    }
    for(const hit of events){
      const {info,raw,swap}=hit,row=byName.get(info.register);
      const {g,regs}=row,j=regs.findIndex(b=>b.name===info.register);
      const mark=swap?{x:swap.x,phase:swap.phase,wire:j*g.block+swap.leaf*g.pitch+swap.rail}:
        g.pins[j].get(info.site+":"+info.index);
      if(!mark)throw Error("Missing compiled location "+raw);
      row.faults.push({...mark,raw,hit});
    }
    // Replay the actual bits and Pauli frames as the viewport reaches
    // individual wires. Retain only the last few expanded groups.
    const cache=new Map();
    function expand(row){
      if(!cache.has(row)){
        const line=compileVisit(run,t,row.regs[0].name,encoder);
        if(cache.size>=3)cache.delete(cache.keys().next().value);
        cache.set(row,line);
      }
      return cache.get(row);
    }
    const controls=run.routing?ringControls.layout(run,t,rows):null;
    return {run,t,width:layout.width,height:layout.height,liveWidth,idle,rows,byName,
      expand,transports,quantumSwaps,gates,exchanges,controls,maxDX:144};
  }
  function carry(a,b){
    if(b.exit)return "";
    const next=a.run.tracks[b.q]?.[a.t+1-b.q];
    return next?"S"+((b.s+1)%a.run.width):"";
  }
  // Condense sub-pixel bundles to bands while retaining the geometry of
  // the routed operations. Dashes are classical fanout and decoder logic.
  function bundles(p,g,active){
    const w=g.width;
    p.band(0,0,w,g.height,active?"#efebff":"#f3f6fb");
    for(let j=0;j<g.height;j+=g.block){
      const count=Math.min(g.block/g.pitch,Math.max(1,Math.floor(g.block*p.dy/4)));
      for(let k=0;k<count;k++){
        const y=p.Y(j+(k+.5)*g.block/count);
        p.stroke(p.X(0),y,p.X(w),y,"#b6c8e8",.6);
      }
    }
    for(const part of g.parts){
      const {start,end,gate,a,b,step,count,op}=part;
      if(!p.cols(start,end))continue;
      const x=p.X(start),z=p.X(end);
      if(part.zip){
        const {base,undo}=part,m=g.block;
        const sep=Math.max(1,Math.ceil(2/p.dy));
        for(let j=0;j<m;j+=sep){
          const u=p.Y(base+j),v=p.Y(base+m+j),y=p.Y(base+2*j);
          for(const h of [u,v])p.stroke(x,undo?y:h,z,undo?h:y,"#375790a5",.9);
        }
      }else if(part.bus||(!part.hold&&part.size)){
        const bit=part.bus||op==="XOR"||op==="AND"||op==="Copy";
        const color=bit?"#247e8288":"#3e66a8a1";
        const dx=(end-start)*p.dx;
        const skip=Math.max(1,Math.ceil(2/(step*p.dy)));
        const mid=p.X(gate+.24);
        const short=dx<1&&Math.abs(a-b)*p.dy<.65;
        if(short&&count===1)continue;
        if(short||dx<1&&step*p.dy<.7){
          p.band(gate,Math.min(a,b),.7/p.dx,count*step,color);
          continue;
        }
        p.each(Math.min(a,b),Math.ceil(count/skip),step*skip,j=>{
          const offset=j*step*skip+.5,u=p.Y(offset+a),v=p.Y(offset+b);
          if(part.bus||dx<.75)p.stroke(mid,u,mid,v,color,.65,bit);
          else{
            p.stroke(x,u,mid,v,color,.9,bit);
            p.stroke(mid,v,z,u,color,.9,bit);
          }
        });
      }else if(op!=="Transfer"&&op!=="Out"){
        const y=part.hold?part.base:Math.min(a,b??a);
        p.band(gate,y,Math.max(1,.7/p.dx),Math.min(g.height-y,count*step),"#5572aa87");
      }
    }
  }
  function axis(p,width){
    const spacing=width>100000?125:85;
    const power=10**Math.floor(Math.log10(spacing/p.dx));
    const step=Math.max(1,[1,2,5,10].find(j=>j*power*p.dx>=spacing)*power);
    const marks=[];
    for(let i=Math.floor(p.x0/step)*step;i<Math.min(width,p.x1);i+=step){
      const end=Math.min(width,i+step);
      const pixels=Math.min(p.width,p.X(end))-Math.max(p.left,p.X(i));
      if(step===1||pixels>spacing-16)marks.push([i,end,step===1?String(i):fmt(i)+"–"+fmt(end-1)]);
    }
    return marks;
  }
  function drawRows(p,a,g,r,selected,header,output,connections){
    const tracking=typeof faultTrail!=="undefined"&&faultTrail.tracking(a.run,a.t);
    const point=ribbonDraw.site(r.x,r.phase),cursor=r.x+Number(r.phase===2);
    const zoomed=p.dx>=3.2&&p.dy>=3.5,compressed=p.dy<1.35;
    for(const row of a.rows){
      if(!p.rows(row.y,row.y+row.g.height))continue;
      const active=row===selected&&!tracking;
      const s=p.surface(row.y,row.g.height);
      const path={wire:active?r.wire:null};
      const line=active?g:compressed?row.g:a.expand(row);
      if(p.x0<=line.width){
        if(compressed){
          bundles(s,line,active);
          if(active)ribbonDraw.track(s,line,r.wire);
        }else if(zoomed)ribbonDraw.detail(s,line,path);
        else ribbonDraw.overview(s,line,path);
        if(zoomed&&r.fade){
          const from=p.X(point)+(r.phase===2?-1:1)*Math.min(p.dx*.19,18);
          const to=Math.min(p.width,p.X(line.width));
          if(from<to)p.rect(from,s.Y(0),to-from,line.height*p.dy,"#f7f9ffae");
        }
      }
      if(tracking)faultTrail.drawRow(s,line,a.run,a.t,row);
      const col=line.column(Math.min(line.width-1,cursor));
      if(p.dy>=11){
        s.each(.5,line.height,1,(i,v)=>{
          const h=col.home(i);
          s.row(v-.5,.35,"#"+i,line.label(h),active&&r.wire===h);
        });
      }else{
        for(const [j,b] of row.regs.entries()){
          const start=j*line.block;
          s.row(start,line.block-.65,row.displayCode??row.code??"S"+b.s,b.name,active&&Math.floor(r.wire/line.block)===j);
          const y=s.Y(start+line.block/2),x=p.X(line.width);
          const next=output(row,b);
          if(next!==null&&p.width-x>50&&line.block*p.dy>=(row.code?10:12)){
            const color=tracking&&faultTrail.carries(a.run,a.t,row,b)?"#c44a0d":"#6b7995";
            p.textLabel(x+6,y,next?"→ "+next:b.exit?"discard":"out",color,10,"left");
          }
        }
      }
    }
    connections?.();
    // Paint markers last so a narrow neighboring row cannot hide a fault.
    for(const row of a.rows){
      for(const f of row.faults){
        const c=row.g.column(f.x+Number(f.phase===2));
        p.alert(ribbonDraw.site(f.x,f.phase),row.y+c.map(f.wire)+.5,f.raw,
          !tracking&&row===selected&&f.wire===r.wire&&r.x===f.x&&r.phase===f.phase);
      }
    }
    if(!tracking)p.aim(point,selected.y+g.column(cursor).map(r.wire)+.5);
    p.finish(p.dy>=11?"Lane":header,axis(p,a.width));
    return zoomed;
  }
  function draw(p,a,g,r){
    for(const {y,width,block,stations} of a.idle){
      for(const [i,s] of stations.entries()){
        const top=y+i*block;
        if(!p.rows(top,top+block))continue;
        p.band(0,top,width,block,"#f6f8fc");
        p.wire(0,top+block/2,width,top+block/2,"#dae1ee");
        p.row(top,block-.65,"S"+s,"idle",false);
      }
    }
    const zoomed=drawRows(p,a,g,r,a.byName.get(g.names[0]),"Ring",(_,b)=>carry(a,b),
      ()=>{if(a.controls)ringControls.leads(p,a.controls)});
    if(a.controls)ringControls.draw(p,a.controls,r.control);
    return fmt(a.byName.size)+(a.byName.size===1?" register · ":" registers · ")+
      fmt(a.rows.length)+(a.rows.length===1?" group · ":" parallel groups · ")+
      fmt(a.transports)+" total transport SWAPs · "+(zoomed?"Click a wire to track it":"Choose a path, then Sites to inspect");
  }
  return {build,draw,drawRows,carry};
})();
