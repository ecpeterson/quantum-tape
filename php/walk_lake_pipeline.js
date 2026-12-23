// The grouped B program has two independent clocks of interest. Use the
// recorded RTL spans for issue times and the measured outcomes for signs.
// The final retirement's frame is observable only after the terminal drain.
const pipeline=(()=>{
  let units,story,buttons,drawKey;
  const lime="#aadc72";
  const hex=s=>s.toUpperCase().match(/../g).join(" ");
  const packet=r=>"P"+(r+1);
  const current=()=>units.find(a=>t<a.stop||t===a.stop&&blocks[instruction].block===45)||units.at(-1);
  const running=(a,n=t)=>a.start<=n&&n<a.stop;
  const attempt=()=>R.attempts.find(a=>running(a));
  const stored=()=>R.deliveries.find(a=>a.completed<=t&&t<a.demand);
  const stage=()=>R.pipeline.stages.find(a=>running(a));
  const rail=s=>s.leg===1?"V2":"D3";
  const bit=(x,i)=>x>>i&1;
  const field=(n,v)=>t>=n?v:"·";
  const axis=d=>"XY"[d?.value];
  const pauli=x=>["I","X","Z","XZ"][bit(x,2)+2*bit(x,7)];

  function operations(){
    return R.pipeline.retirements.map(([stop,request,mid,frame,known],i,all)=>{
      const start=all[i-1]?.[0]??R.start;
      const spans=R.pipeline.stages.filter(s=>s.request===request&&s.stop>s.start);
      const span=name=>spans.find(s=>s.stage===name);
      const at=kind=>R.decisions.find(d=>d.kind===kind&&d.t>start&&d.t<=stop);
      const h=at("H"),basis=at("BASIS"),read=at("PARITY"),mr=at("MR");
      const op=h?"H":basis.inverse?"T†":"T";
      const name=op+" · D2";
      const packets=R.requests.slice(request,request+(h?1:4));
      const legs=spans.filter(s=>s.stage==="H_LAUNCH").map(s=>{
        const row=k=>spans.find(v=>v.leg===s.leg&&v.stage===k);
        return {slot:rail(s),launch:s,join:row("H_JOIN"),read:row("H_READ")};
      });
      const label=packet(request)+(h?"":"–"+packet(request+3));
      return {op,name,label,request,start,stop,mid,frame,known,packets,spans,span,
              h,legs,basis,read,mr};
    });
  }
  function blockName(s){
    const title=s.block===47||s.left==="CULTIVATE"?"Cultivate T":
      s.right==="LOCAL_H"?"Local H · D2":s.left==="LAND4"?"D4 delivery + two ZZ":
      s.right==="WAIT"?"Conditional Z2":"Read D3/D4 + reset";
    return packet(s.request)+" · "+title;
  }
  function short(d){
    switch(d.kind){
      case "MR":return "m2 ← "+d.value;
      case "CULTIVATE":return d.value?"Accept F0":"Retry";
      case "H":return "H2 · "+pauli(d.value);
      case "BASIS":return "M"+axis(d)+"4";
      case "TAKE":return "D4 frame";
      case "WHEN":return d.value?"Z2":"Skip Z2";
      default:return "m1m0 ← "+bits(d.value,2);
    }
  }
  function title(){
    if(t>=R.terminal)return t===R.stop?"Final frame released":"Walking stopped · terminal probe and drain";
    const s=stage(), q=rail(s), a=attempt();
    const parallel=a&&t<a.stop&&a.request!==s.request?"  ·  prefetch "+packet(a.request):
      stored()?"  ·  F0 buffered":"";
    const joins=R.contacts.filter(v=>running(v)).map(jointName);
    const name=({
      SUPPLY:"Cultivate T · F7 and F0",PREP:"Prepare W0 and W6 · clear D3 and D4",
      BIRTH:"Prepare W5, D3 and D4 · split guard",
      WAIT:"Align W5 and D4 · "+word(s.stop-t)+" rounds left",
      BELL:"Bell XX · W5–D4",BELL_GUARD:"Port closed · delayed links",
      D23_GUARD:"Three split guards in parallel",D34:"ZZ D3–D4 · read F0 and W0, W5, W6",
      D34_GUARD:"Settle Bell and ZZ signs",
      READ:"Read MX3 and M"+axis(current().basis)+"4",MY:"MY4 at D[7] · buffer walking samples",
      RESET:"Fresh |0⟩ on D3 and D4 · prior signs settling",PAD:"Walk to the retirement boundary",
      H_CLEAR:"Clear D3 and D4 for local H",H_CLEAR_GUARD:"Retire the old D3 and D4 signs",
      H_WAIT:"Walk to "+q[0]+"[7] · "+word(s.stop-t)+" rounds to launch",
      H_LAUNCH:"Y+ launch · "+q+" at "+q[0]+"[7]",H_BIRTH:q+" · Y+ preparation guard",
      H_SPLIT:"Split D2–"+q+" · guard",H_READ:"Read "+q+" in "+(q==="D3"?"X":"Z"),
      H_DRAIN:q+" · readout guard",H_RESET:"Restore |0⟩ on D3 and D4"
    })[s.stage]||joins.join("  /  ");
    return name+parallel;
  }
  function focus(){
    const s=stage();
    if(!s)return "D2";
    if(s.stage==="SUPPLY")return "F0";
    if(s.stage==="H_LAUNCH"||s.stage==="H_BIRTH"||s.stage==="H_READ")return rail(s);
    if(["WAIT","BELL","BELL_GUARD"].includes(s.stage))return "W5";
    if(["READ","MY","D34"].includes(s.stage))return "D4";
    return "D2";
  }
  function tour(){
    const events=new Map();
    function add(n,title,body,slot=""){
      const prior=events.get(n);
      events.set(n,{n,title,body:prior?prior.body+" "+body:body,slot});
    }
    for(const a of units){
      const {start,stop,h,span,legs,basis,read}=a;
      if(h){
        add(start,"Local H","Measure the old D3 and D4 scratch in Z. The input stays on D2 for all three rotations.","D2");
        for(const [j,{slot,launch,join,read:r}] of legs.entries()){
          const axis=j===1?"XX":"ZZ";
          add(launch.start,"Leg "+(j+1)+" · Y+ on "+slot,"The fixed "+slot[0]+"[7] station prepares "+slot+
            ". Its outgoing face joins the walking code at "+word(launch.stop)+".",slot);
          add(join.start,axis+" on D2 and "+slot,"Hold this joint for "+word(join.stop-join.start)+
            " rounds. The other data patches keep walking.","D2");
          add(r.stop,slot+" read","The raw joint and M"+(j===1?"Z":"X")+" are "+h.raw[2*j]+" and "+h.raw[2*j+1]+
            ". Their XOR is "+(h.raw[2*j]^h.raw[2*j+1])+". Retire the local signs during the guard.","D2");
        }
        add(span("H_RESET").start,"Restore D3 and D4","Initialize both scratch patches in Z. D2 has stayed on its wire.","D2");
        add(stop,"H complete","Exchange the incoming D2 axes and incorporate "+pauli(h.value)+" from the six H meters.");
      }else{
        const b=span("BELL"),cut=span("READ").stop;
        add(start,a.op+" · direct delivery","Use the next cultivated state for "+a.op+" on D2. D4 is the Bell receiver.");
        add(span("BIRTH").start,"New lifetimes","Prepare W5 and D4 in Z and D3 in X while W6 and W0 separate.","D4");
        add(b.start,"Bell XX · W5–D4","The two patches meet at the aperture for one 16-round pitch.","W5");
        add(b.stop,"Split and transfer","The quantum seam closes. The decoder can still exchange delayed messages.","D4");
        add(span("D23").start,"Three simultaneous joins","D2–D3 measures ZZ while F0–W0 measures XX and W5–W6 measures ZZ.","D2");
        add(span("D34").start,"ZZ and readout","D3–D4 measures ZZ during the final four factory reads.","D3");
        add(basis.t,"Choose M"+axis(basis)+"4","Both parity signs and the Bell frame are ready. Latch "+basis.value+
          " and select the "+axis(basis)+" basis. The m0 and m1 writes wait for retirement.","D4");
        if(basis.value)add(cut,"Stationary MY4","At D[7] the Y reader consumes D4 for one pitch. Other patches continue walking. The decoder buffers these samples.","D4");
        add(span("RESET").start,"Reset both scratch patches","The two raw readouts are "+read.meters.join(" and ")+
          ". Start the next Z lifetimes while the old decoder signs finish settling.","D3");
        add(stop,"Apply m1","Store "+bits(read.value,2)+" in m1m0 and "+(read.value&2?"toggle":"skip")+" the Z2 frame change with no extra walking rounds.","D2");
      }
    }
    for(const a of R.attempts){
      const d=R.deliveries.find(d=>d.request===a.request);
      const first=a.start===d.first;
      const tag=packet(a.request)+(d.early?" prefetch":"");
      const open=a.stop-Math.ceil(R.cultivation.gates.length/6);
      if(d.early&&first)add(a.start,"Prefetch "+packet(a.request),"Start another F/W lap for the next TAKE while the computer finishes its current gate.");
      add(open,tag+" · station","Panels F[7] and F[0] run "+R.cultivation.gates.length+" physical sublayers before the herald.");
      if(a.accepted)add(a.stop,tag+" · accept",d.held?"F0 walks for "+word(d.held)+" rounds before the data side consumes it.":"F0 is ready. Prepare the Bell path.","F0");
      else add(a.stop,tag+" · reject","Discard the failed attempt without creating an F0 lifetime. Retry on the next factory lap.");
    }
    add(R.terminal,"Stop walking","Begin the terminal comparison and drain.");
    add(R.stop,"Release","The decoded output agrees with the intended operation on the eight clean-scratch input columns.");
    return Array.from(events.values()).sort((a,b)=>a.n-b.n);
  }
  function index(){return find(nav.story,t+1)-1}
  function jump(n,playing=false,block=-1){
    const point=story.find(s=>s.n===n);
    if(point){pin=lab?"":point.slot;active=-1;track="";timeOrigin=null;space.reset()}
    return go(n,1,playing,block);
  }
  // A frame instruction costs zero rounds. Keep its T block selected
  // when a visitor follows the write even if the next gate starts now.
  function follow(n){
    return jump(n,false,blocks.findIndex(s=>s.block===45&&s.start===n));
  }
  async function advance(){
    const next=story[index()+1];
    if(next)await jump(next.n,true);
    if(!next||next.n===R.stop)stop();
  }
  function configure(){
    units=operations();story=tour();drawKey=null;
    document.body.classList.add("adaptive","parity");
    $("host").hidden=$("control").hidden=false;
    $("cause").hidden=$("tryT").hidden=$("tour").hidden=true;
    for(const [id,label] of [["speed","Story steps"],["event","Story step"]]){
      if(!$(id).querySelector('[value="story"]')){
        $(id).prepend(option("story",label));$(id).value="story";
      }
    }
    nav.story=story.map(s=>s.n);
    $("storySelect").replaceChildren(...story.map((s,i)=>option(s.n,(i+1)+" / "+story.length+"   "+s.title)));
    $("storySelect").onchange=e=>jump(+e.target.value);
    $("storyBack").onclick=()=>jump(story[find(nav.story,t)-1].n);
    $("storyNext").onclick=()=>jump(story[index()+1].n);
    buttons=units.map((u,i)=>{
      const b=document.createElement("button");
      b.innerHTML="<strong></strong><span>"+u.packets.map(p=>p.hex.toUpperCase()).join(" ")+"</span>";
      b.title="Go to "+word(u.start)+" · "+u.label+" · "+word(u.stop-u.start)+" rounds";
      b.onclick=()=>jump(u.start);
      return b;
    });
    $("packets").replaceChildren(...buttons);
  }
  function program(a){
    const pre=attempt()?.request??stored()?.request;
    for(const [i,b] of buttons.entries()){
      const u=units[i],on=a===u&&t<R.terminal;
      b.setAttribute("aria-current",on?"step":"false");
      b.classList.toggle("used",t>=u.stop);
      b.querySelector("strong").textContent=u.label+" · "+u.name+
        (u.request===pre&&!on?(stored()?" · buffered":" · prefetch"):"");
    }
    $("encoding").querySelector("summary").textContent="Serial input · "+R.binary.length/2+
      " B · "+a.label+" · "+word(a.stop-a.start)+" rounds";
    $("wire").innerHTML="<b>"+hex(R.binary.slice(0,4))+"</b> · "+units.map(u=>{
      const data=u.packets.map(p=>hex(p.hex)).join(" · ");
      return u===a?"<mark>"+data+"</mark>":data;
    }).join(" · ")+" · <b>"+hex(R.binary.slice(-8))+"</b>";
    $("unpack").innerHTML="<div>MSB first · B header, D/V +"+R.data_phase+" panels · D4 · fused · prefetch · fixed Y · final CRC32</div>";
    for(const [i,p] of a.packets.entries()){
      const label=a.h?"H2 · local implementation of the routed H packet":
        ["TAKE · cultivated T on D4","MZ3 → m2 · reset X",a.op+" · direct ZZ pair → m0, m1","Z2 if m1"][i];
      const row=document.createElement("div");
      row.textContent=packet(a.request+i)+"  "+hex(p.hex)+"  ·  "+label;
      $("unpack").append(row);
    }
    const table=document.createElement("div");table.className="joinTimes";
    table.innerHTML="<b>Join</b><b>Start</b><b>Split</b><b>Guard ends</b>";
    for(const c of R.contacts.filter(c=>c.start>=a.start&&c.start<a.stop)){
      const tag=document.createElement("span");tag.textContent=jointName(c);table.append(tag);
      const guard=a.spans.find(s=>s.start===c.stop);
      for(const n of [c.start,c.stop,guard.stop]){
        const b=document.createElement("button");
        b.textContent=word(n);b.onclick=()=>jump(n);table.append(b);
      }
    }
    $("unpack").append(table);
  }
  function drawBand(){
    const [c,w,h]=canvas("band"),left=w<510?33:79,right=w-4;
    // Linear time keeps prefetch visible across instruction boundaries.
    const x=n=>left+(right-left)*n/(R.stop+1);
    bandLimits=[0,R.stop+1,left,right-left];
    const ink=getComputedStyle(document.body).color;
    const fill=(u,v,y,col,label="")=>{
      const width=x(v)-x(u);
      if(width<=0)return;
      box(c,x(u),y-8,Math.max(1,width-1),16,1.5,col);
      if(label&&width>7*label.length+5)text(c,label,x(u)+width/2,y,"#102739",11,"center",650);
    };
    for(const [i,y] of [12,33].entries()){
      text(c,(w<510?["F/W","D/V"]:["Factory","Computer"])[i],left-7,y,ink,11,"right",600);
      fill(0,R.terminal,y,"#cfdee8");
      fill(R.terminal,R.stop+1,y,"#b0becb","Drain");
    }
    for(const d of R.deliveries){
      fill(d.completed,d.demand,12,tState,"Hold F0");
      fill(Math.max(d.demand,d.completed),d.aperture,12,"#b7aaec","Bell prep");
      const basis=units.find(a=>a.request===d.request).basis.t;
      fill(d.aperture,basis,12,"#a9c8ee","Project");
      fill(d.aperture,d.aperture+16,12,"#286caa");
    }
    for(const a of R.attempts)fill(a.start,a.stop,12,t<a.stop?"#956cc5":a.accepted?"#24b795":"#dc5989");
    for(const a of units){
      if(a.h){
        fill(a.start,a.legs[0].launch.start,33,"#b7dfd4","Clear");
        for(const [i,l] of a.legs.entries()){
          fill(l.launch.start,a.legs[i+1]?.launch.start??a.span("H_RESET").start,
               33,i===1?"#a9d9f7":"#f9d38e","H · "+(i===1?"XX":"ZZ")+" "+l.slot);
          fill(l.launch.start,l.launch.stop,33,lime);
        }
        fill(a.span("H_RESET").start,a.stop,33,"#b7dfd4");
      }else{
        const head=a.span("D23"),tail=a.span("D34");
        fill(a.start,head.start,33,"#91d8c3",a.op+" · D4 delivery");
        fill(head.start,tail.start,33,base[0],"ZZ23");
        fill(tail.start,a.basis.t,33,base[0],"ZZ34");
        fill(a.basis.t,a.stop,33,"#f7bcd1",t<a.basis.t?"Read":"M"+axis(a.basis)+"4");
        const bell=a.span("BELL");
        fill(bell.start,bell.stop,33,"#286caa");
      }
      line(c,x(a.start),2,x(a.start),43,ink,.8);
    }
    const now=x(t);
    line(c,now,0,now,h,ink,2);dot(c,now,3,3,ink);
  }

  function logical(a){
    const host=$("circuit"),w=host.clientWidth;
    const marks=[];
    const gate=(at,label,cells,col,stop)=>marks.push({at,label,cells,col,stop});
    const wire=a.h?["D3","D2","V2"]:["D2","D3","D4","W5"];
    if(a.h){
      for(const [j,l] of a.legs.entries()){
        const q=j===1?2:0,op=j===1?"X":"Z",read=j===1?"MZ":"MX";
        gate(l.launch.start,"Launch "+l.slot,[[q,"Y+"]],lime,l.join.start);
        gate(l.join.start,op+op+" · D2–"+l.slot,[[1,op],[q,op]],base[+(j===1)],l.join.stop);
        gate(l.read.start,read+" · "+l.slot,[[q,read]],rose,l.read.stop);
      }
    }else{
      const {basis,span,read}=a;
      gate(span("PREP").start,"Clear D3 and D4",[[1,"MZ"],[2,"MZ"]],rose);
      gate(span("BIRTH").start,"Fresh lifetimes",[[1,"+"],[2,"0"],[3,"0"]],mint);
      gate(span("BELL").start,"XX · W5–D4",[[2,"X"],[3,"X"]],base[1],span("BELL").stop);
      gate(span("D23").start,"ZZ · D2–D3",[[0,"Z"],[1,"Z"]],base[0],span("D23").stop);
      gate(span("D34").start,"ZZ · D3–D4",[[1,"Z"],[2,"Z"],[3,"MX"]],base[0],span("D34").stop);
      gate(basis.t,"Read D3 and D4",[[1,"MX"],[2,"M"+(t>=basis.t?axis(basis):"?")]],rose);
      gate(span("RESET").start,"Z+ · D3 and D4",[[1,"0"],[2,"0"]],mint);
      gate(a.stop,"Z2 if m1",[[0,t<read.t?"Z?":bit(read.value,1)?"Z":"I"]],mint);
    }
    $("gateStatus").textContent=a.h?"H2 · ZZ → XX → ZZ":a.op+" · W5 → D4";
    const dx=(w-29)/marks.length,x=i=>29+(i+.5)*dx,y=i=>a.h?35+36*i:16+32*i;
    const txt=(u,v,s,color)=>'<text x="'+u+'" y="'+(v+4)+'" fill="'+color+'">'+s+'</text>';
    const bar=(u,v,X,Y,col)=>'<path d="M'+u+' '+v+' L'+X+' '+Y+'" stroke="'+col+'" stroke-width="1.5"/>';
    const rect=(u,v,W,H,col,edge="none")=>'<rect x="'+u+'" y="'+v+'" width="'+W+'" height="'+H+'" rx="4" fill="'+col+'" stroke="'+edge+'"/>';
    let svg="";
    const hot=marks.findIndex((m,i)=>t>=m.at&&t<(m.stop??marks[i+1]?.at??m.at+1));
    if(hot>=0)svg+=rect(x(hot)-dx/2,1,dx,130,"#1c4b50");
    if(a.h){
      for(let i=0;i<3;i++){
        svg+=txt(x(3*i+1),9,"Leg "+(i+1),hot>=i*3&&hot<(i+1)*3?fg:dim);
        if(i)svg+=bar(x(3*i)-dx/2,2,x(3*i)-dx/2,127,"#324d62");
        const v=y(i===1?2:0);
        svg+=bar(x(3*i),v,x(3*i+2),v,"#6891a0");
      }
      svg+=bar(26,y(1),w,y(1),"#6891a0");
    }else{
      svg+=bar(26,y(0),w,y(0),"#6891a0");
      for(const i of [1,2]){
        svg+=bar(26,y(i),x(0),y(i),"#6891a0");
        svg+=bar(x(1),y(i),x(5),y(i),"#6891a0");
        svg+=bar(x(6),y(i),w,y(i),"#6891a0");
      }
      svg+=bar(x(1),y(3),x(4),y(3),"#6891a0");
    }
    for(const [i,q] of wire.entries())svg+=txt(10,y(i),q,i===3?purple:mint);
    const btns=[];
    for(const [i,m] of marks.entries()){
      const open=i===hot,color=t<m.at?"#7996aa":m.col;
      if(m.cells.length>1&&["X","Z"].includes(m.cells[0][1]))
        svg+=bar(x(i),y(m.cells[0][0]),x(i),y(m.cells[1][0]),color);
      for(const [row,s] of m.cells){
        const cw=Math.min(28,dx-3),col=row===3&&s==="MX"&&t>=m.at?rose:color;
        svg+=rect(x(i)-cw/2,y(row)-10,cw,20,open?col:"#10293e",col)+
             txt(x(i),y(row),s,open?"#0d2639":col);
      }
      const b=document.createElement("button");
      b.style.left=(x(i)-dx/2)+"px";b.style.width=dx+"px";
      b.title=m.label+" · "+word(m.at);
      b.setAttribute("aria-label",b.title);
      b.setAttribute("aria-current",open?"step":"false");
      b.onclick=()=>follow(m.at);btns.push(b);
    }
    host.innerHTML='<svg width="100%" height="133" aria-hidden="true">'+svg+"</svg>";
    host.append(...btns);
  }
  function memory(a){
    const cells=$("registers"),eq=$("equations"),nav=$("stages");
    const written=R.decisions.filter(d=>t>=d.t);
    cells.replaceChildren();nav.replaceChildren();
    for(let i=0;i<4;i++){
      const d=i<2?written.findLast(d=>d.kind==="PARITY"):written.findLast(d=>d.kind==="MR"&&d.dest===i);
      const b=document.createElement("button");
      b.dataset.index=i;b.disabled=!d;
      b.innerHTML="m"+i+"<b>"+(d?bit(d.value,i<2?i:0):"—")+"</b>";
      b.classList.toggle("store",d?.t===t);
      b.classList.toggle("reading",i===1&&d?.t===t);
      b.title=d?"Last write · "+word(d.t):"Unwritten";
      if(d)b.onclick=()=>follow(d.t);
      cells.append(b);
    }
    eq.classList.toggle("direct",!a.h);
    const row=terms=>"<div>"+terms.map(s=>"<span>"+s+"</span>").join("")+"</div>";
    function formula(i,label,value,at){
      const b=document.createElement("button");
      b.dataset.index=i;
      b.innerHTML="<b>"+label+"</b><strong>"+value+"</strong>";
      b.onclick=()=>follow(at);b.title="Jump to "+word(at);
      b.classList.toggle("reading",at===t);
      eq.append(b);
    }
    function stopAt(label,n){
      const b=document.createElement("button");
      b.classList.toggle("done",n<=t);
      b.innerHTML=label+"<b>"+word(n)+"</b>";
      b.onclick=()=>follow(n);nav.append(b);
    }
    if(a.h){
      $("memoryUse").textContent="H2 · registers held";
      const times=a.legs.flatMap(l=>[l.join.stop,l.read.stop]);
      eq.innerHTML=row(["ZZ","MX","XX","MZ","ZZ","MX"])+row(a.h.raw.map((v,i)=>field(times[i],v)));
      const sums=a.legs.map((l,j)=>field(l.read.stop,a.h.raw[2*j]^a.h.raw[2*j+1]));
      formula(0,"Pair XORs · a, b, c",sums.join("  "),a.legs[2].read.stop);
      const ready=t>=a.legs[2].read.stop;
      formula(1,"X₂ = 1⊕a⊕b · Z₂ = 1⊕b⊕c",ready?pauli(a.h.value):"·",a.legs[2].read.stop);
      nav.dataset.wire="Y+";
      nav.setAttribute("aria-label","Y launch windows");
      for(const l of a.legs)stopAt(l.slot,l.launch.start);
    }else{
      const {basis,read,span}=a,done=t>=basis.t;
      $("memoryUse").textContent=t>=read.t?(bit(read.value,1)?"m1 → Z2":"m1 → skip Z2"):
        done?"j = "+basis.value+" → M"+axis(basis)+"4":"Await ZZ signs";
      const samples=[span("D23").stop,span("D34").stop,span("READ").stop,span("RESET").start];
      eq.innerHTML=row(["e · ZZ","f · ZZ","r · X3","d · "+(done?axis(basis):"?")+"4"])+
        row([...basis.meters,...read.meters].map((v,i)=>field(samples[i],v)));
      formula(0,"j = e ⊕ f ⊕ signs ("+field(basis.t,basis.correction)+")"+(basis.inverse?" ⊕ 1":""),
        field(basis.t,basis.value),basis.t);
      formula(1,"m0 ← j   ·   m1 ← r ⊕ d",field(read.t,bit(read.value,1)),read.t);
      nav.dataset.wire="RTL";
      nav.setAttribute("aria-label","T basis and readout");
      stopAt("Basis",basis.t);stopAt("Read",samples[2]);stopAt("Store",read.t);
    }
  }
  function buffer(a){
    const b=$("readBuffer"), window=a.span("MY");
    b.hidden=!window||t<window.start||t>=a.stop;
    if(b.hidden)return;
    const {start,stop}=window, n=stop-start;
    const pending=t<stop, count=pending?t-start+1:n;
    const delay=R.pipeline.decoder_lag.find(([v])=>v===t);
    b.dataset.count=count;
    b.dataset.state=pending?"collect":"replayed";
    b.innerHTML="<span>"+(pending?"MY₄ buffer":"MY₄ replayed")+" · "+count+"/"+n+
      "</span><span>"+(pending?"Result at "+word(stop):"D4 raw "+a.read.meters[1])+"</span>"+
      "<i>"+Array.from({length:n},(_,j)=>j<count?"<b></b>":"<u></u>").join("")+"</i>"+
      "<small>"+(pending?"Sample "+word(t)+" reaches decoder "+delay[1]+" clocks later":"Measured face applied to the first sample")+"</small>";
    b.title=pending?"Jump to D4 result":"Rewind to D4 cut";
    b.onclick=()=>follow(pending?stop:start);
  }
  function render(s){
    const a=current(),i=index(),point=story[i],span=stage();
    buffer(a);
    const key=[i,instruction,t===point.n,span?.start,t===a.stop,$("circuit").clientWidth].join("/");
    if(drawKey===key)return;
    drawKey=key;
    program(a);logical(a);memory(a);
    $("position").textContent=t>=R.terminal?"Probe and drain":
      a.h?"Y+ on D3 → V2 → D3":a.op+" · "+s.label;
    $("storySelect").value=point.n;
    $("storyBack").disabled=t===R.start;
    $("storyNext").disabled=t===R.stop;
    $("narration").innerHTML="<b>"+word(point.n)+"</b>  "+point.body;
  }
  function decision(box){
    const d=R.decisions.findLast(d=>d.t<=t);
    const a=units.findLast(a=>t>=a.stop);
    const status=d?.kind==="CULTIVATE"?(d.value?"Accept · F0 walking":"Reject · retry "+packet(d.request)):
      d?.kind==="BASIS"?"Basis j = "+d.value+" → M"+axis(d)+"4 · m2 ← "+current().mr.value:
      d?.kind==="H"?"H · raw "+d.raw.join("")+" → "+pauli(d.value)+" on D2":
      d?.kind==="WHEN"?"m1m0 ← "+bits(d.before&3,2)+" · "+(d.value?"apply":"skip")+" Z2":"Awaiting a herald";
    const final=t>=R.terminal&&t<R.stop;
    const fmt=(frame,name)=>'<div class="num">D4…D0   X '+bits(frame&31,5)+"   Z "+bits(frame>>5,5)+
      ' <small>'+name+'</small></div>';
    box.innerHTML="<h3>"+(t===R.stop?"Released":"Latest decision"+(d?" · "+word(d.t):""))+"</h3>"+
      status+(final?'<div class="muted">Final decoder frame pending</div>':fmt(a?.frame||0,"decoder at retirement"))+
      fmt(a?.known||0,"known");
  }
  function annotate(note,P,all,extent){
    const a=current();
    if(a.h)return;
    if(t<a.basis.t||t>=a.stop)return;
    const cut=a.span("READ").stop,age=t-cut;
    for(const [i,q] of ["D3","D4"].entries()){
      if(!all.has(q)||age>extent||i&&age>=0&&t<a.span("RESET").start)continue;
      const [x,y]=all.get(q);
      note(P(x+.29,y,Math.max(0,age)),q+" · M"+(i?axis(a.basis):"X"),
        age<0?"paired read":"raw "+a.read.meters[i],i?base[0]:base[1],age<0?a.basis.t:cut,93);
    }
  }
  const landmarks=()=>story.map(p=>[p.n,p.title]);
  return {configure,blockName,short,focus,title,render,decision,annotate,drawBand,landmarks,jump,advance,current};
})();
