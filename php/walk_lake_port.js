// One physical chart for the tape, comparison pins and dated decoder events.
const bellPort=(()=>{
  const on=()=>document.body.dataset.view==="port";
  const bg="#0a1e30",grid="#395a72",soft="#aac6db",tone=[purple,mint];
  const focus=()=>R.requests?R.flyby.apertures[0].join:R.focus;
  let scene=null,plan=false;
  $("portPlan").onclick=()=>{plan=!plan;if(plan)active=-1;redraw()};
  for(const [id,lake] of [["tryPort","pass"],["portLive","carry"],["portExample","retry"],["portNoise","busy"]]){
    $(id).onclick=()=>{
      if(id==="tryPort"&&R.pipeline){
        const p=R.flyby.apertures.find(a=>t<a.split)||R.flyby.apertures[0];
        return load(new URLSearchParams({lake:R.id,view:"port",t:p.join}));
      }
      load(new URLSearchParams({lake,view:"port"}));
    };
  }
  function configure(link){
    plan=link.get("plan")==="1";
    const ports=R.flyby.apertures;
    $("portView").hidden=!ports.length;
    if(!R.requests&&!["view","pin","track","gates","cam","plane"].some(k=>link.has(k)))link.set("view","port");
    if(link.get("view")==="port"){
      if(ports.length){
        link.set("cam","lab");link.delete("pin");link.delete("track");
        if(!link.has("t"))$("speed").value="6";
      }else link.delete("view");
    }
    $("portStops").replaceChildren();
    scene=null;
    for(const [k,p] of ports.entries()){
      const items=[[p.birth,"Prepare"],[p.join-p.wait,"Align"],[p.join,"XX join"]];
      if(R.directed)items.push([R.directed[1][0],"2nd fault"]);
      items.push([p.split,"Split"]);
      for(const [n] of R.flyby.residents)if(n>=p.split&&n<p.guard)items.push([n,"L1 sign"]);
      items.push([p.split+deadline(),"Links off"],[p.guard,"Project"]);
      if(R.burst)items.push([R.burst.t,"X burst"]);
      const group=document.createElement("div");
      if(ports.length>1){
        const label=document.createElement("b");
        label.textContent="Pair "+(k+1);
        group.append(label);
      }
      for(const [j,[n,label]] of items.entries()){
        const b=document.createElement("button");
        b.dataset.stop=items[j+1]?.[0]??R.life[p.ids[0]].end;
        b.textContent=label;b.dataset.tick=n;b.title="Go to round "+word(n);
        b.onclick=()=>{if(["activity","story"].includes($("speed").value))$("speed").value="6";go(n,1)};
        group.append(b);
      }
      $("portStops").append(group);
    }
  }
  function sync(){
    const showing=on(),scope=showing?$("portScope"):$("volume");
    if($("scopebar").parentElement!==scope)scope.append($("scopebar"));
    document.body.toggleAttribute("data-plan",showing&&plan);
    $("portPlan").setAttribute("aria-pressed",String(plan));
    $("portLive").textContent=R.id==="carry"?"Restart fault pair ↺":"Two reset faults →";
    $("tryPort").hidden=showing;
    $("bankHeading").textContent=showing?"Decoder timing":"Physical decoder banks";
    $("model").textContent=$("model").dataset.original;
    $("gatePanel").hidden=!R.gateBus;
    if(showing&&$("speed").value==="lap")$("speed").value="6";
    $("speed").querySelector('[value="lap"]').disabled=showing;
  }

  function geometry(time){
    const n=clamp(time,0,R.terminal),P=2*(R.d+1),{apertures,lengths}=R.flyby;
    const p=apertures.find(a=>n<R.life[a.ids[0]].end+2*(deadline()+1))||apertures.at(-1);
    const shifts=lengths.map((N,r)=>stripPosition(r,n)%(N*P));
    const origin=(r,j)=>mod(homePanel(r,j)*P+shifts[r],lengths[r]*P);
    function address(i,x,y){
      const r=stripRow(i)+Math.floor((y+n%2)/P);
      // Map the lower half to the actual receiving patch.
      const slot=r===2 && siteName(i)==="W5" ? R.receiver||"D5" : siteName(i);
      return [r,mod(origin(r,+slot[1])+x,lengths[r]*P),mod(y+n%2,P)];
    }
    return {n,p,P,shifts,lengths,origin,address};
  }
  function layout(){
    const g=geometry(t),{n,p,P,lengths,origin}=g;
    const tracks=lengths.map((len,r)=>({len,name:slots[r],
      tiles:Array.from({length:7},(_,j)=>{
        const slot=slots[r]+j;
        const id=R.life.findIndex(a=>a.slot===slot&&a.birth<=t&&endOf(a)>t);
        return {slot,id:id<0?null:id,x:origin(r,j)/P};
      })}));
    const panels=tracks.flatMap(({name,len},r)=>Array.from({length:len},(_,col)=>({
      r,col,label:name+"["+col+"]"
    })));
    // For the split and its entire guard, display the observed owner
    // from the latest transfer. Outside the guard the clock is sufficient.
    const routes=p.ids.map((id,i)=>{
      const r=i+1;
      const last=R.flyby.hops.findLast(([k,j])=>j===i&&k>p.join&&k<=n&&k<p.guard);
      const col=n>=p.split&&n<p.guard?last[3]-panelBase(r):Math.floor(origin(r,+siteName(id)[1])/P);
      return {side:i,id,last,owner:panels[panelBase(r)+col],pins:[],charges:[],messages:[],markers:[]};
    });
    // Route the two pin sheets independently. A patch straddling a
    // panel boundary has one bank owner but can receive from both panels.
    for(const pin of inputPins(n)){
      const B=(P/2)**2, index=Math.floor(pin/B),half=+(index>=panels.length);
      const {r,col,label}=panels[index%panels.length],route=routes[r-1];
      if(!route)continue;
      const x=col*P+2*Math.floor((pin%B)/(P/2))+(n+half)%2;
      if(mod(x-origin(r,+siteName(route.id)[1])-half,P*lengths[r])<P)route.pins.push({pin,half,label});
    }
    const frame=R.flyby.gates.links.find(a=>a[0]===n);
    return {...g,tracks,panels,routes,joined:!!frame,frame,faults:[]};
  }

  function map(c,s,w,h){
    const size=Math.min((w-48)/9,(h-98)/4.55),B=size*.93;
    const px=x=>w/2+(x-4.5)*size+6,py=r=>h/2+(r-1.5)*size*1.12;
    const tag=(v,x,y,col=fg)=>text(c,v,x,y,col,clamp(size*.19,10,14),"center",650);
    for(let j=0;j<9;j++)tag(j,px(j+.5),py(0)-B*.76,soft);
    for(const [r,tr] of s.tracks.entries()){
      const ink=tone[r>>1],y=py(r);
      tag(tr.name,Math.max(10,px(-.28)),y,ink);
      for(let j=0;j<tr.len;j++)box(c,px(j),y-B/2,size,B,1,"#163249",grid);
      for(const {id,slot,x} of tr.tiles)if(id!=null){
        const bell=s.p.ids.includes(id);
        for(const start of [x,x-tr.len]){
          const a=Math.max(start,0),b=Math.min(start+1,tr.len);
          if(b-a<.04)continue;
          box(c,px(a)+1,y-B*.45,px(b)-px(a)-2,.90*B,3,
              r<2?bell?"#60478b":"#39365b":bell?"#1a6b5b":"#1d4947",ink,bell?2:1);
          if(b-a>.5)tag(slot,px((a+b)/2),y,ink);
        }
      }
    }
    if(R.pipeline){
      const at=(x,y)=>[px(x),py(y-.5)];
      cultivation.overlay(c,at,size,true);
      for(const site of drawFixedY(c,at,size,s)){
        if(site.mode==="idle")continue;
        const read=site.mode==="read",ink=read?rose:fixedYInk;
        box(c,px(7.04),py(site.row)-B*.43,size*.92,.86*B,3,read?"#653652":"#2d503b",ink,2);
        tag((size>=48?site.slot+" ":"")+(read?"MY":"Y+"),px(7.5),py(site.row),ink);
      }
    }
    const y=(py(1)+py(2))/2;
    s.bridges=drawBridges(c,(x,v)=>[px(x),y+(v-2)*size],size);
    for(const a of R.contacts)if(a.start<=t&&t<a.stop){
      const r=stripRow(a.a),X=s.origin(r,+siteName(a.a)[1])/s.P;
      if(!a.axis)line(c,px(mod(X+1,s.lengths[r])),py(r)-B*.43,px(mod(X+1,s.lengths[r])),py(r)+B*.43,base[0],4);
      else for(const x of [X,X-s.lengths[r]])if(x+1>0)
        line(c,px(Math.max(x,0)),(py(r)+py(r+1))/2,px(Math.min(s.lengths[r],x+1)),(py(r)+py(r+1))/2,base[1],5);
    }
    if(!R.pipeline||(s.n>=s.p.birth&&s.n<R.life[s.p.ids[0]].end))for(const {owner:{r,col}} of s.routes){
      const y=py(r)+(r===1?-1:1)*B*.48;
      line(c,px(col+.04),y,px(col+.96),y,tone[r-1],3);
    }
    tag("Port 0–1  ·  "+(s.joined?"XX active":"idle"),w/2,py(3)+.8*B,portGold);
    return {px,py,B,tag,size};
  }
  function activity(c,s,flat,edges,states){
    const {address,p,P,routes}=s;
    const {px,py,B,tag,size}=flat||{};
    const screen=([r,x,y])=>[px((x+.5)/P),py(r)+((y+.5)/P-.5)*B];
    function checkPoint(id,kind,k,extra={}){
      const [i,side,u,v]=decode(id),a=2*v+(u+side)%2;
      const at=address(i,2*(side?a:u),2*(side?u:a));
      const route=routes[p.ids.indexOf(i)];
      if(route){
        const item={id,at,kind,k,...extra};
        if(kind==="charge")route.charges.push(item);
        if(kind==="message")route.messages.push(item);
        route.markers.push(item);
      }
      return flat?screen(at):[];
    }
    const charges=[],crosses=[],arrivals=new Map();
    for(const [k,b,kind,src,dst,,mask] of edges){
      if(b>pass)continue;
      if(dst>=0&&kind!=="up"){
        const key=[k,b,kind==="drift",dst].join(",");
        arrivals.set(key,(arrivals.get(key)||0)+1);
      }
      if(kind==="up")checkPoint(src,"up",k);
      if(mask)frame(dst<0?src:dst,k,mask);
    }
    function frame(id,k,mask){
      const xy=checkPoint(id,"frame",k,{mask});
      if(flat)tag("⊕",...xy,mint);
    }
    for(const [,id,mask] of rows.get(t)?.[2]||[])if(mask)frame(id,0,mask);
    for(const [key,count] of arrivals)if(count%2===0){
      const id=+key.split(",").at(-1);
      const xy=checkPoint(id,"cancel",+key.split(",")[0]);
      if(flat)cancelMark(c,...xy,clamp(size*.41,4,8));
      crosses.push(id);
    }
    for(const [k,b,items] of states)if(b===pass)for(let h=0;h<items.length;h+=3){
      const id=items[h],field=items[h+1],age=items[h+2],side=sectorIndex(id);
      const [x,y]=checkPoint(id,field?"message":"charge",k,{field,age});
      if(!flat)continue;
      if(field){
        if(fields){
          c.globalAlpha=.68;
          message(c,x,y,id,field,Math.min(5,(px(1)-px(0))/P*1.8));
          c.globalAlpha=1;
        }
        continue;
      }
      const radius=clamp(size*.31,4,7);
      shapes(c,x,y,radius+1.5,side,bg);
      shapes(c,x,y,radius,side,color(id));
      charges.push([x,y,id,k,items[h+2]]);
    }
    if(showFaults)for(const fault of faultWindow(t))for(const mark of faultSites(fault)){
      const at=address(mark.i,mark.u*2-1,mark.v*2-1);
      const xy=flat?screen(at):at;
      routes[p.ids.indexOf(mark.i)]?.markers.push({kind:"fault",at,pauli:mark.pauli});
      if(flat)faultMark(c,...xy,clamp(size*.45,5,9),mark.pauli);
      s.faults.push(xy);
    }
    return {charges,crosses};
  }

  function message(c,x,y,id,f,r){
    const dx=f===3?-1:1,dy=f===2?-1:1,s=sectorIndex(id);
    arrow(c,x,y,x+(s?dy:dx)*r,y+(s?dx:dy)*r,["",purple,mint,rose][f],1.35,r*.55);
  }

  function decoder(s){
    const {n,p,P,shifts,routes}=s;
    $("portClocks").replaceChildren(...[0,2].map(r=>{
      const el=document.createElement("span"),lap=P*s.lengths[r];
      el.textContent=(r?"D/V":"F/W")+"  "+word(Math.floor(n/lap))+" laps + "+(n%lap)+"/"+lap+(r&&R.data_phase?"  ·  reset +"+R.data_phase:"");
      return el;
    }));
    const commit=R.flyby.residents.find(([k])=>k===n);
    const waiting=R.pipeline?"Next W5–D4 opening · "+word(p.join):"Awaiting preparation";
    $("portPair").textContent=n<p.birth?waiting:n<p.join?"Independent memories":
      n<p.split?"XX joint open":commit?"L1 committed the XX sign":n<p.split+deadline()?"Split · classical links draining":
      n<p.guard?"Split · quiet guard":"Bell guard complete";
    const host=$("portRoutes");
    host.hidden=$("portGuide").hidden=n<p.birth||n>=R.life[p.ids[0]].end+deadline();
    if(host.hidden)return;
    for(const {side:i,owner,charges,messages,pins,markers} of routes){
      if(!host.children[i]){
        const row=document.createElement("div");
        row.innerHTML="<b></b><span></span><span></span><button></button>";
        host.append(row);
      }
      const [address,count,input,hop]=host.children[i].children;
      address.textContent=siteName(p.ids[i])+" @ "+owner.label;
      const levels=unique([...charges,...messages].map(v=>v.k)).map(planeName);
      const promotion=markers.find(m=>m.kind==="up");
      const summary=promotion?planeName(promotion.k)+" → "+planeName(promotion.k+1):levels.join(" + ");
      const age=charges.length===1?" · "+sector(charges[0].id)+" age "+charges[0].age:"";
      count.textContent=commit&&!i?"L1 sign · age "+commit[4]:summary?summary+" · "+charges.length+"q "+messages.length+"m"+age:
        markers.some(m=>m.kind==="cancel")?"XOR cancellation":"No charges or messages";
      count.classList.toggle("hot",!!summary||!!commit&&!i);
      input.textContent=pins.length?"□ "+pins.length+" changes · "+[...new Set(pins.map(a=>a.label))].join(", "):"No pin changes";
      input.title=pins.map(a=>(a.half?"Outgoing":"Incoming")+" pin "+a.pin).join("\n");
      input.classList.toggle("hot",!!pins.length);
      const h=R.flyby.hops.find(([k,j])=>k===p.split&&j===i);
      const activity=["Empty","Z checks","X checks","Both sectors"][h[4]];
      hop.textContent="Split · "+activity+" · "+h[5]+" clock"+(h[5]===1?"":"s");
      hop.onclick=()=>go(p.split,1);
      hop.title="Replay bank transfer at "+word(p.split)+" · "+s.panels[h[2]].label+" → "+s.panels[h[3]].label;
    }
  }
  function caption({n,p}){
    const {join:j,split:b,guard:g,wait}=p,receiver=siteName(p.ids[1]);
    const commit=R.flyby.residents.find(([k])=>k===b+7);
    if(n<p.birth)return "The factory and computer keep walking. The next Bell pair starts at "+word(p.birth)+".";
    if(n<j-wait&&R.pipeline)return "W5 and D4 are fresh Z+ patches. Their preparation overlaps the W6–W0 split guard.";
    if(n<j-wait)return "Prepare W5 and "+receiver+" in Z+. Complete the local joints before the two strips align.";
    if(n<j)return "Alignment takes "+tickCount(wait)+". Both rings keep walking. W5 and "+receiver+" reach panel 0 together in "+tickCount(j-n)+".";
    if(n<b){
      if(R.directed&&n===j+7)return "Second Z fault on a W5 reset. The seam stays open for nine more rounds, then the decoder carries the charge into panel 1.";
      return "XX round "+(n-j+1)+" of "+(b-j)+". W5 and "+receiver+" cross the fixed two-panel port together. The quantum link closes at "+word(b)+".";
    }
    if(commit&&n===commit[0])return "L1 closes the old seam. A charge already there for "+commit[4]+" ticks toggles the XX sign. A new arrival would use the split boundary.";
    if(n<g)return "The patches walk independently. "+(n<b+deadline()?"Classical messages can still cross until "+word(b+deadline())+".":"All transverse links have closed.")+" The guard ends at "+word(g)+".";
    if(R.pipeline){
      const stage=R.pipeline.stages.find(a=>a.start<=n&&n<a.stop);
      if(stage?.stage==="D23")return "The port is closed. The two Bell projections run alongside the D2–D3 parity.";
      if(stage?.stage==="D34")return "D3–D4 measures ZZ while F0, W0, W5 and W6 are read.";
      return "The W5–D4 port is closed. The strips continue independently until the terminal probe.";
    }
    return "The guard is complete. Local measurements consume the Bell pair and deliver the factory state to the computer.";
  }
  function render(edges,states){
    const s=scene=layout();
    const [c,w,h]=plan?canvas("portMap"):[];
    const flat=plan&&map(c,s,w,h);
    const current=activity(c,s,flat,edges,states);
    const seen=plan?current:space.render(edges,states,s);
    portCircuit.render(s);
    portDetail(s);
    decoder(s);
    $("portCaption").textContent=caption(s);
    if(plan)$("portMap").setAttribute("aria-label","Round "+word(t)+". Four forward strips. Fixed port on panels 0 and 1. "+caption(s));
    for(const button of $("portStops").querySelectorAll("button"))
      button.setAttribute("aria-pressed",String(t>=+button.dataset.tick&&t<+button.dataset.stop));
    return seen;
  }
  return {on,configure,sync,focus,render,geometry,get plan(){return plan},get scene(){return scene}};
})();
