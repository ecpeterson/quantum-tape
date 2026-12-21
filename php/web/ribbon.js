// A ring tick selects an entire compiled visit. The inner clock follows
// one slot through the printed stations, three physical layers at a time.
// Compare like-for-like even when the fit-to-window scale has changed.
function compareStationCounts(local,fast,broadcast){
  const el=$("details"),key=[local,fast,broadcast].join();
  if(el.dataset.widths===key)return;
  el.dataset.widths=key;
  const bar=(label,width,active)=>`<span class="rb-length" aria-current="${active}">
    ${label}<i style="width:${100*width/local}%"></i><b>${fmt(width)}</b></span>`;
  el.innerHTML=`<span>Longest group<br>Stations · ${(local/fast).toFixed(2)}×</span>`+
    `<span>${bar("Local",local,!broadcast)}${bar("Fast",fast,broadcast)}</span>`;
}

const ribbon=(()=>{
  let g,run,owner,target,hit,group,reg,manual,clock=0,wire=0,bound=false;
  let array,pending,control,swaps=[];
  const selected=()=>array.byName.get(g.names[0]);
  const x=()=>Math.floor(clock/3),phase=()=>clock%3;
  const end=()=>3*(g.width-1);
  function reset(){
    g=owner=manual=run=array=pending=hit=target=control=null;swaps=[];
  }
  function mode(active){
    if(active)delete $("details").dataset.widths;
    $("ribbonBar").hidden=$("ribbonPick").hidden=!active;
    $("instrument").classList.toggle("ribbon",active);
    if(!active){reset();return}
    if(!bound)bind();
  }
  // A long bus can extend almost to the next group's first wire.
  // Identify its group by the segment midpoint, not just the sender.
  function endpoints({a,b,count,step},lane){
    const mid=(a+(b??a))/2;
    const j=Math.max(0,Math.min(count-1,Math.round((lane-mid)/step)));
    return {j,one:a+j*step,two:b==null?null:b+j*step};
  }
  function onBus(p,lane){
    return p.op==="Broadcast"&&lane>=p.a&&lane<=p.b+(p.count-1)*p.step&&(lane-p.a)%g.pitch===0;
  }
  function selectWire(p,preferred=wire){
    if(!p)return;
    const c=g.column(p.gate??p.start);
    const current=c.map(preferred);
    const {one,two}=endpoints(c.pair??c.swap,current);
    wire=c.home(current===two||onBus(p,current)?current:one);
  }
  // A chain of flag-to-flag copies corresponds to a single broadcast.
  // Other operations keep their order within the same gadget stage.
  const operation=p=>p.op==="Copy"&&p.a%g.pitch===1?"Broadcast":p.op;
  function bookmark(){
    if(!g)return null;
    const part=g.find(x()),op=operation(part);
    const ordinal=g.parts.filter(p=>p.section===part.section&&p.start<part.start&&operation(p)===op).length;
    return {reg,register:g.names[Math.floor(wire/g.block)],local:wire%g.block,
      section:part.section,stage:g.sections[part.section].name,levels:run.levels,
      op,ordinal,length:part.end-part.start,offset:clock-3*part.start};
  }
  function restore(mark){
    pending={reg:mark.reg,mark};
  }
  function locate(mark){
    const index=g.names.indexOf(mark.register);
    if(index>=0&&mark.local<g.block)wire=index*g.block+mark.local;
    const section=mark.levels===run.levels?mark.section:g.sections.findIndex(s=>s.name===mark.stage);
    const matches=g.parts.filter(p=>p.section===section&&operation(p)===mark.op);
    if(!matches.length){
      clock=3*(g.sections[section]?.start??0);
      return;
    }
    let i=mark.ordinal;
    if(mark.op==="Broadcast"){
      // On a relay chain, select the copy that feeds the tracked tap.
      const {a,step}=matches[0];
      i=Math.floor(((wire-a)%step)/g.pitch)-1;
    }
    const part=matches[Math.max(0,Math.min(i,matches.length-1))];
    // Never reinterpret a deleted SWAP layer as a hit on the new layout.
    // If the walk changed length, land directly on the receiving gate.
    clock=mark.length===part.end-part.start?3*part.start+mark.offset:3*(part.gate??part.start);
    clock=Math.min(clock,end());
  }
  // On a memory-only visit there may be no fanout to follow. Offer a
  // jump to the first enabled CS switch, or another live user switch.
  function switchExample(data){
    const button=$("rbTrace");
    button.hidden=true;
    button.onclick=null;
    if(!data.routing)return;
    let best;
    for(const track of data.tracks)for(const e of track){
      for(const s of e.switches??[]){
        if(!s.active||s.source<data.width)continue;
        const rank=s.line==="CS"?0:1;
        if(!best||rank<best.rank||(rank===best.rank&&e.tick<best.e.tick))best={e,s,rank};
      }
    }
    if(!best)return;
    const {e,s}=best;
    button.hidden=false;
    button.textContent="Trace "+s.line+(data.broadcast&&data.lanes>1?" broadcast":" control")+" · t "+e.tick;
    button.onclick=()=>{
      chooseControl(s.line,s.source,e.tick-s.source);
      const p=g.parts.find(p=>p.pulse===s);
      if(p)go(3*p.gate,p.a,true);
    };
  }
  function chooseControl(name,source,delay){
    manualWire();
    control={name,source};
    seek(source+delay);
    atlas.centre(currentControl()?.tap?"gate":"fit");
  }
  function currentControl(){
    return control&&array?.controls?.find(l=>l.name===control.name)?.nodes.find(n=>n.source===control.source);
  }
  // A selected pulse follows the same issue across ticks. A switch may
  // write a flag in the neighboring block, especially on the second CS arm.
  function prepare(data,t,options){
    if(!control)return options;
    const {source,name}=control;
    if(options.hit||options.slot!=null||t<source||t>=source+data.routing[name].length){
      control=null;return options;
    }
    if(array?.run!==data||array.t!==t)
      array=ribbonArray.build(data,t,recordings.microscope.encoder,follow.faults,follow.byTick.get(t)??[]);
    const tap=currentControl()?.tap;
    if(!tap)return {slot:source%data.width};
    const {receiver,part,row}=tap;
    pending={reg:receiver.name,local:part.a%row.g.block,clock:3*part.gate};
    return {slot:receiver.q,register:receiver.name,group:0};
  }
  function build(data){
    if(run!==data){
      switchExample(data);
      swaps=follow.faults.filter(f=>f.swap||/^move[12]$/.test(f.info.site));
      $("rbSwap").disabled=!swaps.length;
    }
    if(array?.run!==data||array.t!==time){
      array=ribbonArray.build(data,time,recordings.microscope.encoder,follow.faults,follow.byTick.get(time)??[]);
    }
    if(g&&!pending&&run===data&&owner===scope.visit&&hit===scope.hit&&target===scope.target){
      if(group!==follow.group){
        group=follow.group;
        wire=g.names.indexOf(reg)*g.block+g.pitch*group*7;
      }
      return array;
    }
    if(owner!==scope.visit||target!==scope.target||hit!==scope.hit)manual=null;
    if(pending)manual=pending.reg;
    run=data;owner=scope.visit;hit=scope.hit;target=scope.target;group=follow.group;
    const options=fabric.tick(fabric.layout(run),time).filter(b=>b.live&&b.owner===owner);
    const inVisit=name=>options.some(b=>b.name===name);
    reg=manual??(hit&&inVisit(hit.info.register)?hit.info.register:target.register);
    if(!inVisit(reg))reg=owner.register;
    $("ribbonReg").replaceChildren(...options.map(b=>new Option(b.name,b.name)));
    $("ribbonReg").value=reg;
    g=array.expand(array.byName.get(reg));
    $("rbSection").replaceChildren(...g.sections.map((s,i)=>new Option(s.name,i)));
    $("rbSlide").max=end();
    $("rbStation").max=g.width-1;
    $("rbFault").disabled=!g.faults.length;
    $("rbCross").disabled=!g.exchanges;
    $("rbGate").disabled=!g.parts.some(isGate);
    wire=g.names.indexOf(reg)*g.block+g.pitch*group*7;
    const event=hit&&g.faults.find(f=>f.raw===hit.raw);
    const request=pending;pending=null;
    const branch=!request&&typeof faultTrail!=="undefined"&&faultTrail.focus(run,time,reg);
    if(request?.mark)locate(request.mark);
    else if(request?.clock!=null){
      wire=g.names.indexOf(reg)*g.block+request.local;
      clock=request.clock;
    }else if(event){
      clock=3*event.x+event.phase;
      wire=event.wire;
    }else if(branch){
      wire=branch.wire;
      clock=3*branch.x;
    }else{
      const low=g.names.indexOf(reg)*g.block;
      const p=g.parts.find(p=>p.size&&p.a>=low&&p.a<low+g.block)??g.parts.find(p=>p.zip);
      clock=p?3*p.start-1:0;
      if(p){
        const c=g.column(p.start);
        const j=Math.max(0,Math.min(c.swap.count-1,Math.floor((wire-low)/c.swap.step)));
        const u=c.home(c.swap.b+j*c.swap.step);
        wire=u>=low&&u<low+g.block?u:c.home(c.swap.a+j*c.swap.step);
      }
    }
    return array;
  }
  function pin(){
    const here=x()+Number(phase()===2);
    return {x:ribbonDraw.site(x(),phase()),y:selected().y+g.column(here).map(wire)+.5};
  }
  function view(focus){
    const stage=g.sections[g.find(x()).section];
    const point=pin();
    const {width,height}=array;
    if(focus==="fit")return {x:width/2,y:height/2,z:1,zy:1};
    if(focus==="block")return {x:(stage.start+stage.end)/2,y:point.y,
      z:Math.max(1,width/Math.max(12,stage.end-stage.start+2)),zy:Math.max(1,height/50)};
    // Fit both ends of an ordinary fast wire in the close-up. Longer
    // outer-level wires have buttons to jump between their endpoints.
    const part=g.find(x());
    let rows=12;
    if(!phase()&&part.bus){
      const {one,two}=endpoints(part,wire),length=Math.abs(one-two);
      if(length<=35&&(one===wire||two===wire||onBus(part,wire))){
        point.y+=(one+two)/2-wire;
        rows=Math.max(rows,length+4);
      }
    }
    return {x:point.x,y:point.y,z:Math.max(1,width/9),zy:Math.max(1,height/rows)};
  }
  function draw(p){
    const station=x(),k=phase();
    compareLengths();
    $("rbLocation").textContent="/ "+fmt(g.width-1);
    $("rbStation").value=station;
    $("rbPrev").disabled=!clock;
    $("rbNext").disabled=clock===end();
    $("rbSection").value=g.find(station).section;
    $("rbSlide").value=clock;
    for(let i=0;i<3;i++){
      $("rbPhase"+i).setAttribute("aria-pressed",k===i);
      $("rbPhase"+i).disabled=station===g.width-1&&i>0;
    }
    const path={x:station,phase:k,wire,control,fade:$("rbFade").checked};
    return ribbonArray.draw(p,array,g,path);
  }
  // Fit all rescales the drawing to the viewport. Use the same ruler
  // for these two lengths, independent of zoom or the active wiring.
  function compareLengths(){
    const local=Math.max(...array.rows.map(row=>row.g.localWidth));
    const fast=Math.max(...array.rows.map(row=>row.g.fastWidth));
    compareStationCounts(local,fast,g.broadcast);
  }
  // Find the next operation on this same wire without enumerating the
  // intervening transport layers. The ordinary batches restore pin order.
  function nextUse(){
    return g.parts.find(p=>{
      if(!isGate(p)||p.gate<=x())return false;
      const inside=(offset,stride)=>offset!=null&&wire>=offset&&
        (wire-offset)%stride===0&&(wire-offset)/stride<p.count;
      if(p.hold)return inside(p.base,g.pitch)||inside(p.base+g.block,g.pitch)||inside(p.flag,g.pitch);
      if(onBus(p,wire))return true;
      return inside(p.a,p.step)||inside(p.b,p.step);
    });
  }
  function traceButton(home){
    return '<button data-rb-wire="'+home+'">Follow '+g.label(home)+'</button>';
  }
  function deviceInfo(){
    const b=selected().regs[Math.floor(wire/g.block)];
    const port=ribbonArray.carry(array,b);
    const next=port&&wire%g.pitch===0?
      '<div class="rb-actions"><button data-rb-port>Follow '+g.label(wire)+' to '+port+' →</button></div>':"";
    return line("Tick "+time+" · ring station","S"+b.s+" · "+b.name)+next;
  }
  function totals(){
    return block("All live registers",
      line("Longest group",fmt(array.liveWidth)+" stations")+
      line("Operations",fmt(array.gates))+
      line("Lane exchanges",fmt(array.exchanges))+
      line("All transport SWAPs",fmt(array.transports))+
      line("Carrying qubits",fmt(array.quantumSwaps))+
      "<p>Rows start together. The slider follows the selected group. Shorter rows end at their own outputs.</p>");
  }
  function info(){
    if(!g)return "";
    const k=phase(),s=x(),c=g.column(s),next=s<g.width-1?g.column(s+1):null;
    const from=c.map(wire),to=next?.map(wire);
    const val=g.value(wire,clock/3),faults=g.faults.filter(f=>f.x===s&&f.phase===k);
    const section=g.sections[c.part.section];
    let name,caption,other="";
    if(k===1){
      name="Hand off to the buffer";
      caption="A straight SWAP moves the state from even row "+2*s+" to odd row "+(2*s+1)+", in lane "+from+".";
    }else if(k===2){
      name=from===to?"Advance one station":"Cross into lane "+to;
      caption=from===to?"A second straight SWAP carries this state to the next gate row.":
        "This state swaps with the returning state in lane "+to+". A separate diagonal carries the other forward state to lane "+from+".";
      if(next.swap)caption+=" "+fmt(next.swap.count)+" adjacent pair"+(next.swap.count===1?" exchanges":"s exchange")+" lanes on this link.";
    }else if(!c.gate){
      name="Routing";
      caption="The incoming diagonal SWAPs exchanged "+fmt(c.swap.count)+" adjacent pair"+(c.swap.count===1?"":"s")+". The local gate layer is idle.";
    }else{
      const part=c.part,{count}=c.pair;
      const {j,one,two}=endpoints(c.pair,from);
      name=part.op==="Out"?"Gadget output":part.op==="Transfer"?"Transport input":part.op;
      caption=part.op==="Out"?"Data have returned to the original lane order. Temporary bits are released.":
        part.op==="Transfer"?"The two SWAPs on this link bring the incoming data to the tile.":
        (count>1?fmt(count)+" parallel operations. ":"")+
        (from===one||from===two?"":"Nearest operation on ")+g.label(c.home(one))+
        (two==null?"":" → "+g.label(c.home(two)))+".";
      if(part.op==="Tap"){
        const b=selected().regs[part.arm];
        const delay=b.s+Number(b.path==="CS.b");
        name=fabric.line(b.path)+" tap · "+b.path;
        caption="Delay "+delay+" sets "+g.label(part.a)+" to "+(val-5)+". "+
          (val===6?"The switch exchanges the payloads.":"The switch leaves the payloads in place.");
      }
      if(part.literal)caption+=" Test "+part.literal+".";
      if(part.flag!=null){
        const flag=part.flag+j*g.pitch,bit=g.value(flag,s)-5;
        if(wire===flag){
          caption=g.label(flag)+" is "+bit+" and "+(bit?"enables":"disables")+" the adjacent CX from "+
            g.label(c.home(one))+" to "+g.label(c.home(two))+".";
          other=traceButton(c.home(one))+traceButton(c.home(two));
        }else caption+=" The adjacent flag "+g.label(flag)+" is "+bit+".";
      }
      if(part.op==="PREP")caption+=" Leaf 0 receives |"+part.input+"⟩. Other leaves start in |0⟩.";
      if(part.op==="Ready"){
        name="Encoder output";
        caption="The prepared block passes through a final identity layer. Each output is a sampled fault location.";
      }
      if(part.op==="Broadcast"){
        const taps=(two-one)/g.pitch,bit=g.value(one,s)-5;
        caption=g.label(one)+" sends "+bit+" to "+fmt(taps)+" other flags through "+g.label(two)+
          " in one station. No qubit moves to relay this bit.";
        if(part.pulse)caption+=" The "+part.pulse.line+" control came from issue "+part.pulse.source+".";
        if(count>1)caption+=" "+fmt(count)+" groups broadcast independently.";
        other=traceButton(from===one?two:one);
      }else if(two!=null&&(one===from||two===from)){
        if(part.bus)caption+=" The control bit "+(g.value(one,s)-5)+" travels on a fast wire.";
        const peer=c.home(one===from?two:one);
        const old=g.value(peer,s-1/3),now=g.value(peer,s);
        other=traceButton(peer)+(part.flag!=null?traceButton(part.flag+j*g.pitch):"");
        if(old!==now)caption+=" "+g.label(peer)+" changes from "+ribbonDraw.state[old]+" to "+ribbonDraw.state[now]+".";
      }
    }
    const here=k===2?to:from;
    const before=g.value(wire,(clock-1)/3);
    const info=before===val?ribbonDraw.state[val]:ribbonDraw.state[before]+" → "+ribbonDraw.state[val];
    const ok=!g.failures.length;
    const model=run.swap_p==null?"Only the incoming data link uses Gate p. Other SWAPs are ideal.":
      "SWAP p = "+rate(run.swap_p)+" on transfers carrying qubits. Classical transfers are ideal.";
    const role=["Data","Control copy","Ancilla or readout","Decoder scratch","Repair accumulator"][wire%g.pitch];
    const nextUseButton=nextUse()?'<button data-rb-use>Next use of '+g.label(wire).split(" ").at(-1)+' →</button>':"";
    const fastButtons=run.broadcast?
      (g.parts.some(isFast)?'<button data-rb-fast>Next fast wire →</button>':"")+
      (g.parts.some(isFanout)?'<button data-rb-fan>Next broadcast →</button>':""):"";
    const swap=k&&faults.find(f=>f.wire===wire);
    if(swap)caption+=" This SWAP adds "+swap.raw.at(-1)+" to the selected qubit’s Pauli frame.";
    const signal=currentControl();
    return heading("Layer "+k+" · "+section.name,name,caption)+
      (signal?ringControls.inspect(run,time,signal):"")+
      block("Selected path",line(role,g.label(wire))+line("Physical lane","#"+here)+line("State",info)+
        (faults.length?'<p class="danger">'+faults.slice(0,3).map(f=>xml(f.raw)).join("<br>")+"</p>":"")+
        '<div class="rb-actions">'+nextUseButton+other+fastButtons+'</div>'+deviceInfo())+
      '<details id="rbDiagnostics"'+(!ok||$("rbDiagnostics")?.open?" open":"")+'>'+
      '<summary>Layout and replay checks</summary>'+
      block("Compiled visit · "+g.names.join(" + "),
        line("Lanes × stations",fmt(g.height)+" × "+fmt(g.width))+
        line("Classical routing",g.broadcast?"Fast wires":"Local")+
        line("Stations · local / fast",fmt(g.localWidth)+" / "+fmt(g.fastWidth))+
        line("Physical sites",fmt(g.sites))+line("Operations",fmt(g.gates))+
        line("Lane exchanges",fmt(g.exchanges))+line("All transport SWAPs",fmt(g.transports))+
        line("Carrying qubits",fmt(g.quantumSwaps)))+totals()+
      block("Trace replay",'<p class="'+(ok?"success":"danger")+'">'+
        (ok?fmt(g.checks)+" checks agree with the shot.":xml(g.failures[0]))+"</p>"+
        "<p>"+model+" Colors on qubits show the Pauli frame. Dashed paths show measured and computed bits.</p>")+
      "</details>";
  }
  const isGate=p=>p.gate!=null&&p.op!=="Transfer"&&p.op!=="Out";
  const isFast=p=>p.bus&&Math.abs(p.a-p.b)>1;
  const isFanout=p=>p.op==="Broadcast";
  function go(at,home=wire,center=false){
    pause();
    clock=Math.max(0,Math.min(end(),at));wire=home;
    if(center)atlas.centre("gate");
    else atlas.followRibbon();
    $("inspector").innerHTML=info();
  }
  function openPath(t,q,reg,local,at,event){
    if(event&&typeof faultTrail!=="undefined")faultTrail.selectRing(run,t,event);
    pending={reg,local,clock:at};
    seek(t,null,{slot:q,register:reg,group:Math.floor(local/(7*g.pitch)),hit:event});
  }
  function nextSwap(){
    const event=swaps.find(f=>scope.hit?f.id>scope.hit.id:f.e.tick>=time)??swaps[0];
    if(!event)return;
    const s=event.swap;
    openPath(event.e.tick,event.q,event.info.register,s?s.leaf*g.pitch+s.rail:event.info.index*g.pitch,
      s?3*s.x+s.phase:null,event);
    atlas.centre("gate");
  }
  function pointAt(p,a,b){
    if(!array||b<p.top)return null;
    const v=p.worldY(b),row=array.rows.find(r=>r.y<=v&&v<r.y+r.g.height);
    if(!row)return null;
    const {g:line}=row;
    const u=p.worldX(a),x=Math.max(0,Math.min(line.width-1,Math.floor(u)));
    const at=a<p.left?Math.min(clock,3*(line.width-1)):
      3*x+Number(x<line.width-1&&u-x>.5);
    const c=line.column(Math.floor(at/3)+Number(at%3===2));
    const lane=Math.floor(v-row.y);
    const h=a<p.left&&p.dy<11?lane:c.home(lane);
    const slot=row.regs[Math.floor(h/line.block)];
    return {slot,at,local:h%line.block,width:line.width};
  }
  function hover(p,a,b){
    const pos=pointAt(p,a,b);
    if(!pos)return null;
    const {slot,at,width}=pos;
    return "S"+slot.s+" · "+slot.name+" · station "+fmt(Math.floor(at/3))+" of "+fmt(width);
  }
  function manualWire(){
    control=null;
    if(typeof faultTrail!=="undefined")faultTrail.clear();
  }
  function focusFault({hit,wire,x,phase}){
    openPath(time,hit.q,hit.info.register,wire%g.block,3*x+phase,hit);
    atlas.centre("gate");
  }
  function click(p,a,b,desc,node){
    if(node&&node.value!=null)return chooseControl(node.name,node.source,node.delay);
    if(a>=p.labelsWidth&&a<p.left)return;
    const fault=desc&&array.rows.flatMap(r=>r.faults).find(f=>f.raw===desc);
    if(fault)return focusFault(fault);
    const pos=pointAt(p,a,b);
    if(pos){
      manualWire();
      openPath(time,pos.slot.q,pos.slot.name,pos.local,pos.at);
    }
  }
  function bind(){
    bound=true;
    $("ribbonReg").onchange=e=>{
      manualWire();
      openPath(time,follow.q,e.target.value,follow.group*7*g.pitch,null);
      atlas.centre("gate");
    };
    $("rbSlide").oninput=e=>go(Number(e.target.value));
    $("rbStation").onfocus=pause;
    $("rbStation").onchange=e=>{
      const s=Number(e.target.value);
      if(Number.isSafeInteger(s))go(s*3,wire,true);
      else e.target.value=x();
    };
    $("rbStation").onkeydown=e=>{
      if(e.key==="Enter"){e.preventDefault();e.target.blur()}
    };
    $("rbSwap").onclick=nextSwap;
    $("rbFade").onchange=()=>atlas.paint(true);
    $("rbPrev").onclick=()=>go(clock-1);
    $("rbNext").onclick=()=>go(clock+1);
    for(let k=0;k<3;k++)$("rbPhase"+k).onclick=()=>go(x()*3+k);
    $("rbSection").onchange=e=>{
      const section=g.sections[Number(e.target.value)];
      const p=g.find(section.start);
      if(p.zip)wire=g.column(p.start).home(g.column(p.start).swap.b);
      else selectWire(p);
      go(section.start*3);atlas.centre("block");
    };
    $("rbGate").onclick=()=>{
      const p=g.parts.find(p=>isGate(p)&&p.gate>x())??g.parts.find(isGate);
      if(p){selectWire(p);go(p.gate*3,wire,true)}
    };
    $("rbFault").onclick=()=>{
      const faults=selected().faults.slice().sort((a,b)=>a.x-b.x||a.phase-b.phase);
      const f=faults.find(f=>3*f.x+f.phase>clock)??faults[0];
      if(f)focusFault(f);
    };
    $("rbCross").onclick=()=>{
      const here=x()+Number(phase()===2);
      for(const start of [here+1,1]){
        for(const p of g.parts){
          if(p.end<=start||!(p.size||p.zip))continue;
          let j=Math.max(start,p.start);
          if(j===p.gate)j++;
          if(j>=p.end)continue;
          const c=g.column(j),h=c.map(wire)!==g.column(j-1).map(wire)?wire:c.home(c.swap.b);
          return go(3*j-1,h,true);
        }
      }
    };
  }
  function inspectAction(button){
    if(button.rbDelay!=null&&control)return chooseControl(control.name,control.source,Number(button.rbDelay));
    if(button.rbPort!=null){
      const b=selected().regs[Math.floor(wire/g.block)];
      openPath(time+1,b.q,b.name,wire%g.block,0);
    }else if(button.rbFast!=null||button.rbFan!=null){
      const match=button.rbFan!=null?isFanout:isFast;
      const part=g.parts.find(p=>match(p)&&p.gate>x())??g.parts.find(match);
      if(part)go(part.gate*3,endpoints(part,wire).one,true);
    }else if(button.rbWire!=null){
      go(clock,Number(button.rbWire),true);
    }else if(button.rbUse!=null){
      const use=nextUse();
      if(use)go(use.gate*3,wire,true);
    }
  }
  const betweenTaps=()=>control&&!currentControl()?.tap;
  return {mode,build,prepare,betweenTaps,bookmark,restore,view,draw,click,info,pin,hover,follow:inspectAction,step:dir=>go(clock+dir)};
})();

