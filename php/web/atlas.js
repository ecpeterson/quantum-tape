// One clock drives the physical netlist, compiled ribbon and protected logic.
// Geometry is stable while registers move through the fabricated stations.
const atlas=(()=>{
  let lens="device",grid,used,world,view,p,canvas,drag,bound=false,focus="fit";
  let inspected="",sample,upsets,legendKey;
  const visible=()=>!!grid&&!!canvas?.getContext;
  const isRibbon=()=>lens==="device1d";
  function legend(tracking){
    const compressed=isRibbon()&&p.dy<1.35;
    const active=tracking&&faultTrail.active(grid.run,time);
    const key=[lens,compressed,tracking,active].join();
    if(legendKey===key)return;
    legendKey=key;
    const quantum='<span><i></i>Quantum</span>',bits='<span><i class="on"></i>Classical 1</span><span><i class="off"></i>Classical 0</span>';
    const fault='<span class="danger">● Fault</span>';
    const trace=active?'<span style="color:#c44a0d">━ Affected by selected fault</span>':
      isRibbon()&&!tracking?'<span style="color:#6542ce">◎ Tracked wire</span>':"";
    $("legend").innerHTML=compressed?
      '<span><i></i>Quantum routes</span><span><i class="on"></i>Control 1</span><span><i class="off"></i>Control 0</span>'+
      fault+trace+'<span>Click a delay dot to follow one issue</span>':
      isRibbon()?quantum+bits+fault+
      '<span style="color:#d05b13">━ X</span><span style="color:#8f3cc5">━ Z</span><span style="color:#c83272">━ Y</span>'+trace:
      lens==="bit"?bits+fault:lens==="signals"?bits+'<span class="danger">● Changed after protection</span>':
      quantum+bits+fault+trace+'<span>ⓧ CNOT target</span>';
  }
  function reset(){
    focus="fit";world=view=p=null;inspected="";legendKey=null;
  }
  function setup(){
    const map=visible();
    const compiled=isRibbon();
    ribbon.mode(compiled);
    $("details").hidden=!compiled;
    $("mapArea").hidden=$("zoomBar").hidden=!map;
    $("instrument").classList.toggle("mapped",map);
    for(const b of document.querySelectorAll("[data-lens]")){
      b.setAttribute("aria-pressed",b.dataset.lens===(lens==="bit"?"signals":lens));
      b.disabled=b.dataset.lens==="signals"&&!grid.run.signals;
    }
    $("mapBlock").textContent=compiled?"Stage":lens==="signals"?"Control":"Block";
    $("mapGate").textContent=compiled?"Sites":lens==="signals"?"Gate scale":"Gate";
    const bit=lens==="bit",signals=lens==="signals";
    $("microTools").hidden=signals||bit;
    $("instrument").classList.toggle("auxiliary",$("microTools").hidden||compiled);
    $("instrument").classList.toggle("routing",bit);
    $("bitBack").hidden=!bit;
    $("bitBack").textContent=sample?.visit!=null?"← Device":"← All signals";
    $("inspectBit").hidden=!signals||!grid.run.protection;
    $("inspectBit").disabled=!sample;
    $("bitFault").hidden=!(signals||bit)||!grid.run.protection;
    $("bitFault").disabled=!grid.run.protection?.length;
    const ref=compiled?["Fig. 7 · Tile transformation",41]:signals||bit?["Fig. 2 · Interfaces",15]:["Fig. 12 · Operation tiles",52];
    $("reference").href="https://arxiv.org/pdf/2611.23919#page="+ref[1];
    $("reference").textContent=ref[0]+" ↗";
  }
  function attach(run){
    ribbon.mode(false);
    canvas=$("netlist");
    grid=run?fabric.layout(run):null;
    reset();
    sample=upsets=null;
    if(lens==="bit")lens="signals";
    if(!grid){
      $("mapArea").hidden=$("zoomBar").hidden=true;
      for(const b of document.querySelectorAll("[data-lens]")){
        b.setAttribute("aria-pressed","false");
        b.disabled=false;
      }
      for(const cls of ["mapped","auxiliary","routing"])$("instrument").classList.toggle(cls,false);
      return;
    }
    if(!run.signals&&lens==="signals")lens="device";
    if(!bound&&canvas.getContext){
      if(run.broadcast)lens="device1d";
      bind();
    }
    setup();
  }
  function select(next){
    if(!grid||!["device","device1d","signals"].includes(next))return;
    if(next==="signals"&&!grid.run.signals)next="device";
    pause();
    sample=null;
    lens=next;reset();setup();
    showRecovery();
    faultTrail.status(grid.run,time);
  }
  // A wiring change affects the compiled stations. Preserve the visit
  // and show the new layout at the same stage when possible.
  function bookmark(){
    return {time,slot:follow.q,group:follow.group,register:scope.target.register,
      step:scope.steps[scope.at],path:isRibbon()?ribbon.bookmark():null,
      focus:!isRibbon()?"fit":focus==="manual"?"gate":focus};
  }
  function resume(position){
    if(!isRibbon()){lens="device1d";reset();setup()}
    focus=position.focus;
    if(position.path)ribbon.restore(position.path);
    const {time,slot,register,step}=position;
    const group=Math.min(position.group,Math.floor((grid.n-1)/7));
    seek(time,null,{slot,register,step,group});
  }
  function openBit(item){
    if(!item)return;
    sample=item;
    lens="bit";reset();setup();
    // Input lookahead and frame padding can extend beyond the program.
    seek(sample.visit??Math.min(sample.t,grid.run.ticks-1));
  }
  function nextBitFault(){
    faultTrail.clear();
    let item=upsets?.next().value;
    if(!item){
      upsets=bitFaults(grid.run);
      item=upsets.next().value;
    }
    openBit(item);
  }
  function target(){
    const hit=scope.hit,actual=hit&&scope.at===scope.hitAt&&hit.info.group===follow.group;
    const row=used.find(b=>actual&&b.live&&b.name===hit.info.register)||
      used.find(b=>b.event===scope.target)||used[0];
    const pin=fabric.cursor(grid,row,scope.steps[scope.at],actual?hit:null);
    return {row,pin};
  }
  function configure(){
    if(lens==="bit"&&time!==(sample.visit??Math.min(sample.t,grid.run.ticks-1))){
      lens="signals";sample=null;reset();setup();
    }
    if(isRibbon()){
      const next=ribbon.build(grid.run);
      if(next!==world&&!running&&focus!=="manual"&&ribbon.betweenTaps())focus="fit";
      world=next;
    }else if(lens==="device"){
      used=fabric.tick(grid,time);
      world=grid;
    }else if(lens==="bit"){
      if(!world)world=protectedBit(grid.run,sample);
    }else if(lens==="signals"){
      // The input and output banks advance once per tape clock. The
      // final drain has no new command, so retain the last valid column.
      const issue=Math.min(time,grid.run.ticks-1);
      if(world?.t!==issue){
        world=interfaceLayout(grid.run,issue);inspected="";sample=null;
        $("inspectBit").disabled=true;
      }
    }
  }
  function place(which){
    focus=which;
    if(isRibbon()){view=ribbon.view(which);return}
    const {width,height}=world;
    const fit=which==="fit",gate=which==="gate";
    let x=width/2,y=height/2,z=1;
    if(!fit){
      if(lens==="device"){
        const {row,pin}=target();
        const pass=scope.steps[scope.at]?.k?grid.Z:grid.X;
        x=gate?pin.x:pin.x<grid.X.x?pin.x:(pass.x+pass.out)/2;
        y=gate?pin.y:row.y+7*follow.group+(grid.L?3.5:.5);
        z=gate?height/11:height/29;
      }else if(lens==="bit"){
        x=gate?world.pin.x:width/2;y=world.pin.y;
        z=gate?Math.max(width/16,height/9):height/28;
      }else if(lens==="signals"){
        const control=world.banks.find(b=>b.name==="control")??world.banks[0];
        x=gate?12:width*.48;y=control.y+control.h/2;
        z=gate?height/26:height/(control.h+14);
      }
      z=Math.max(1.1,z);
    }
    view={x,y,z};
  }
  function centre(which){
    if(!visible())return;
    place(which);paint();
  }
  function zoom(factor,a,b){
    if(!p)return;
    const rx=a==null ? .5 :(a-p.left)/p.w,ry=b==null ? .5 :(b-p.top)/p.h;
    const maxDX=world.maxDX??68;
    const max=Math.max(world.height*88/p.h,world.width*maxDX/p.w,1.5);
    const z=Math.max(1,Math.min(max,view.z*factor));
    if(z===1&&factor<1)return centre("fit");
    const anchor=(low,span,frac,total,limit,pixels)=>{
      const before=low+span*frac,after=Math.max(total/z,Math.min(total,pixels/limit));
      return before+(.5-frac)*after;
    };
    if(isRibbon()){
      const zy=Math.max(1,Math.min(world.height*88/p.h,view.zy*factor));
      const size=Math.max(world.height/zy,Math.min(world.height,p.h/88));
      view={z,zy,x:anchor(p.x0,p.x1-p.x0,rx,world.width,maxDX,p.w),
        y:p.y0+(p.y1-p.y0)*ry+(.5-ry)*size};
    }else view={z,x:anchor(p.x0,p.x1-p.x0,rx,world.width,maxDX,p.w),
                 y:anchor(p.y0,p.y1-p.y0,ry,world.height,88,p.h)};
    focus="manual";paint();
  }
  function drawDevice(tracking){
    wiring.draw(p,grid,used,time,tracking?false:scope.target);
    const {row,pin}=target();
    if(tracking)faultTrail.drawDevice(p,grid,used,time);
    else if(row.live){
      p.aim(pin.x,pin.y);
      const step=scope.steps[scope.at];
      if(step&&p.dy>6){
        for(let i=0;i<7;i++){
          const op=errorName(step.frame,i);
          const lane=i+step.group*7;
          if(op)p.qgate(pin.x,row.y+lane+.28,op,orange,`Data frame · ${op} on lane ${lane}`);
        }
      }
    }
    const blocks=new Map(used.filter(b=>b.live).map(b=>[b.name,b]));
    for(const f of follow.byTick.get(time)??[]){
      const b=blocks.get(f.info.register);
      if(!b)continue;
      const pos=fabric.sitePoint(grid,b,f.info);
      if(pos)p.alert(pos.x,pos.y,f.raw,f===scope.hit);
    }
    p.finish("Station",grid.headers);
    const count=used.filter(b=>b.live&&!b.exit).length;
    const size=p.dy<.52?" · Dense view, zoom for gates":" · Drag to pan · Scroll to zoom";
    return `${count} live blocks · ${fmt(count*grid.n)} data lanes · ${fmt(2*count*(grid.n-1)/6)} recovery nodes${size}`;
  }
  function paint(hold=false){
    if(!visible()||!canvas.clientWidth||!canvas.clientHeight||$("explorer").hidden)return;
    configure();
    // Playback advances the data and inspector under the camera. A
    // Stage or Sites close-up belongs to the spot the user picked,
    // even when the tracked register moves to another station.
    if(!view||focus!=="manual"&&!hold&&!(isRibbon()&&running))place(focus);
    p=circuitCanvas(canvas,world,view);
    const tracking=(isRibbon()||lens==="device")&&typeof faultTrail!=="undefined"&&faultTrail.tracking(grid.run,time);
    legend(tracking);
    let status;
    if(isRibbon()){
      status=ribbon.draw(p);
    }else if(lens==="bit"){
      status=drawProtectedBit(p,world);
    }else if(lens==="signals"){
      drawInterface(p,world);
      status=`Issue ${world.t}${time!==world.t?" (draining)":""} · ${fmt(world.ones)} of ${fmt(world.count)} protected outputs on · Click a gate to probe`;
    }else status=drawDevice(tracking);
    if(isRibbon()&&world.controls)status="Click an instruction wire or tap to trace it · "+status;
    $("mapReadout").textContent=status;
    $("mapReadout").dataset.caption=status;
    for(const [id,f] of [["mapFit","fit"],["mapGate","gate"],["mapBlock","block"]])
      $(id).setAttribute("aria-pressed",String(focus===f));
  }
  function followRibbon(){
    if(!isRibbon()||!p)return;
    // Leave the physical array stationary while the cursor advances.
    // Recenter once the tracked site reaches the edge of the viewport.
    if(focus==="manual"||focus==="gate"){
      const {x,y}=ribbon.pin();
      if(x<p.x0+.15||x>=p.x1-.15)view.x=x;
      if(y<p.y0+.25||y>=p.y1-.25)view.y=y;
      paint(true);
      return;
    }
    paint();
  }
  function closest(x,y){
    if(!p)return null;
    let nearest=null,dist=Infinity;
    for(const g of p.gates){
      const d=(x-g.x)**2+(y-g.y)**2;
      const priority=g.fault||g.control&&!nearest?.fault;
      if(d<=g.r**2&&(d<dist||d===dist&&priority)){nearest=g;dist=d}
    }
    return nearest;
  }
  function inspect(x,y){
    const hit=closest(x,y);
    return hit?hit.label+(hit.bit!==undefined?` · output ${hit.bit??"idle"}`:""):lens==="device1d"?ribbon.hover(p,x,y):null;
  }
  function readout(label){$("mapReadout").textContent=label||$("mapReadout").dataset.caption}
  function click(x,y){
    if(!p||y<p.top)return;
    const desc=inspect(x,y);
    if(isRibbon())return ribbon.click(p,x,y,desc,closest(x,y)?.control);
    const u=p.worldX(x),v=p.worldY(y);
    if(lens==="signals"||lens==="bit"){
      if(lens==="bit"&&desc){
        const plane=world.events.find(i=>{
          const loc=world.site(i);
          return Math.hypot(p.X(loc.x)-x,p.Y(loc.y)-y)<11;
        });
        if(plane!=null){
          pause();
          sample={...sample,plane};world=protectedBit(grid.run,sample);
          inspected=desc;showRecovery();readout(desc);return;
        }
      }
      if(desc){
        pause();
        if(lens==="signals"){
          sample=closest(x,y).sample;
          $("inspectBit").disabled=!sample;
        }
        inspected=desc;showRecovery();readout(desc);
      }
      else zoom(2,x,y);
      return;
    }
    const tap=closest(x,y)?.sample;
    if(tap)return openBit(tap);
    const b=used.find(b=>b.y<=v&&v<b.y+grid.n+1);
    if(!b?.live){zoom(2,x,y);return}
    const hit=(follow.byTick.get(time)??[]).find(f=>f.raw===desc);
    if(hit){chooseFault(hit);centre("gate");return}
    if(typeof faultTrail!=="undefined")faultTrail.clear();
    const lane=Math.max(0,Math.min(grid.n-1,Math.floor(v-b.y)));
    const group=Math.floor(lane/7);
    const opts={slot:b.q,register:b.name,group};
    const k=u>=grid.Z.x?1:0,pass=k?grid.Z:grid.X;
    if(grid.L){
      const j=Math.round(u);
      let step={stage:"arrival",k:0};
      if(j>=pass.x){
        if(j<pass.cx)step={stage:"prepare",k,i:Math.min(21,Math.max(0,j-pass.x-fabric.pitch*(grid.L-1)))};
        else if(j===pass.cx)step={stage:"couple",k,i:lane%7};
        else if(j===pass.m)step={stage:"measure",k,i:lane%7};
        else if(j<pass.out-1){
          if(j>=pass.d+1&&j<=pass.d+3)step={stage:"xor",k,row:Math.round((lane%7)/3),i:j-pass.d-1};
          else step={stage:"locate",k,level:Math.max(0,Math.min(grid.L-1,Math.floor((j-pass.d)/fabric.depth)))};
        }else step={stage:"repair",k};
      }
      opts.step=step;
    }
    seek(time,null,opts);
    if(x<p.left)centre("block");
    readout(desc);
  }
  function bind(){
    bound=true;
    $("mapFit").onclick=()=>centre("fit");
    $("mapBlock").onclick=()=>centre("block");
    $("mapGate").onclick=()=>centre("gate");
    $("mapMinus").onclick=()=>zoom(.5);
    $("mapPlus").onclick=()=>zoom(2);
    $("inspectBit").onclick=()=>openBit(sample);
    $("bitBack").onclick=()=>select(sample?.visit!=null?"device":"signals");
    $("bitFault").onclick=nextBitFault;
    canvas.onwheel=e=>{
      e.preventDefault();
      zoom(Math.exp(-Math.sign(e.deltaY)*.25),e.offsetX,e.offsetY);
    };
    canvas.onpointerdown=e=>{
      if(!p)return;
      canvas.setPointerCapture(e.pointerId);
      drag={x:e.offsetX,y:e.offsetY,mx:(p.x0+p.x1)/2,my:(p.y0+p.y1)/2};
    };
    canvas.onpointermove=e=>{
      if(!drag){
        readout(inspect(e.offsetX,e.offsetY));
        return;
      }
      const dx=e.offsetX-drag.x,dy=e.offsetY-drag.y;
      if(!drag.moved&&Math.abs(dx)+Math.abs(dy)<4)return;
      drag.moved=true;focus="manual";
      view.x=drag.mx-dx/p.dx;view.y=drag.my-dy/p.dy;paint();
    };
    canvas.onpointerup=e=>{
      if(drag&&!drag.moved)click(e.offsetX,e.offsetY);
      drag=null;
    };
    canvas.onpointercancel=()=>{drag=null};
    canvas.onpointerleave=()=>readout(null);
    canvas.ondblclick=e=>zoom(2,e.offsetX,e.offsetY);
    if(typeof ResizeObserver!=="undefined")new ResizeObserver(()=>paint(isRibbon())).observe(canvas);
  }
  function inspector(){
    if(!visible()||!world)return "";
    if(isRibbon())return ribbon.info();
    if(lens==="bit")return protectionInspector(world,inspected);
    if(lens==="signals"){
      const banks=world.banks.map(bank=>line(bank.name,fmt(bank.layers.flatMap(l=>l.nodes).filter(n=>n.bit).length)+" on")).join("");
      return heading("§5.1 · Issue "+world.t,"Protected logic","Each column uses the recorded bit after protection. Delays and lookahead can bring in an earlier or later tick. Teal is 1 and gray is 0. Click a node to read its inputs.")+
        metronomeInfo(r,world.t)+
        block("Plane outputs",banks+line("Decoded instruction",ops[r.codes[world.t]]??"·"))+
        block("Signal probe","<p>"+xml(inspected||"Select a gate on the canvas.")+"</p>")+
        '<p>Select a node and choose Open bit decoder to inspect its protection. Next bit fault includes flips that leave the output unchanged.</p>';
    }
    return "";
  }
  return {visible,attach,paint,select,centre,zoom,inspector,click,inspect,followRibbon,bookmark,resume,
          signals:()=>!!grid&&(lens==="signals"||lens==="bit"),compiled:()=>isRibbon()&&visible()};
})();
