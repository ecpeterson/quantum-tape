// One replay clock. Program counters point at the issued request. Local memory
// changes at retirement, even when the next request issues at that same tick.
const legacyFeedback=(()=>{
  let reads, a, b, take, when, basis, parity, story, packetButtons, lastKey;
  const enabled=()=>!!R.requests;
  const pairs=hex=>hex.match(/../g).join(" ").toUpperCase();
  const reg=i=>"m"+i;
  const bit=(x,i)=>(x>>i)&1;
  const correction=d=>d.basis==="X"?"Z":"X";
  const resetName=s=>({X:"|+⟩",Y:"|Y+⟩",Z:"|0⟩",T:"raw |T⟩"})[s];
  const known=d=>t>=d.t;
  const label=g=>g[0]==="H"?"H"+g[1]:g.join("");
  const phaseGate=q=>q.kind==="Image"?"T† D2":q.listing.map(s=>s.replace(" -> "," → ")).join(" · ");
  const requestName=q=>{
    const d=q.args;
    if(q.kind==="Parity")return R.direct?"ZZ23 · ZZ34 · X/Y4":"ZZ23 · ZZ34 · XX4V4";
    if(q.kind==="Measure"&&d.reset==="T")return "Raw T → D4";
    if(q.kind==="Measure"&&R.circuit==="parity")return "|+⟩ → D3";
    if(q.kind==="TakeT")return R.cultivation?"Cultivate T → D4":"Take T → D4";
    if(q.kind==="Measure")return "M"+(d.when==null?d.basis:"[m"+d.when+"]")+" D"+d.wire+" → m"+d.dest;
    return phaseGate(q);
  };
  function blockName(s){
    const q=R.requests[s.request];
    const prefix="P"+(s.request+1)+" · ";
    if(s.block===47)return prefix+"A"+(s.attempt+1)+" · CULTIVATE";
    if(s.block<35)return prefix+"A"+(s.attempt+1)+" · "+
      (s.block>=2&&s.block<32?"T"+Math.floor(s.block/2)+" · ":"")+s.left;
    if(s.block===43)return prefix+"TAKE · D5 → D4";
    if(Array.isArray(s.right))return prefix+label(s.right);
    if(s.block===35)return prefix+"FIX · T†";
    return prefix+requestName(q);
  }
  function short(d){
    switch(d.kind){
      case "BASIS":return R.direct?"D4 · M"+"XY"[d.value]:"V4 · M"+"XZ"[d.value];
      case "PARITY":return "m1m0 ← "+bits(d.value,2);
      case "MR":return reg(d.dest)+"←"+d.value;
      case "H":return "H4";
      case "WHEN":return d.value?d.axis+d.wire:"Skip";
      case "TAKE":return "T→D4";
      case "CULTIVATE":return d.value?"Accept":"Reject";
      case "CHECK":return d.value?"Retry":"Pass";
      case "READ":return "Read";
      default:return d.value?"S":"Drop";
    }
  }
  function issued(s){
    const r=s.right;
    if(Array.isArray(r))return label(r);
    if(s.block===46)return parityPhase(s);
    if(s.block===44)return "Measure D"+r.wire+" in "+r.basis+" · prepare "+resetName(r.reset);
    if(s.block===45)return when.axis+when.wire+" "+(when.value?"enabled":"skipped")+" by m"+when.source;
    if(s.block===42)return "Product readout";
    if(s.block===43)return "Transfer T to D4";
    if(typeof r==="string"&&r.startsWith("FIX")){
      const dock=R.decisions.find(d=>d.kind==="DOCK");
      return t<dock.t?"T† · await ZZ":dock.value?"T† · install S":"T† · discard Y+";
    }
    return "Memory";
  }
  function phase(s){
    const d=reads.find(d=>d.start===s.start);
    if(d){
      if(t===d.read+1)return "D"+d.wire+" read out · "+d.basis+" basis";
      if(t<d.read)return "D"+d.wire+" · "+d.basis+" read in progress";
      if(t<d.latch)return "D"+d.wire+(t>=R.life[d.fresh].birth?" in Z+":"")+" · settling the read sign";
      return "D"+d.wire+" · replacement "+resetName(d.reset)+" · store pending";
    }
    if(s.block===46)return parityPhase(s);
    if(s.block===45)return "Conditional "+when.axis+when.wire+" · frame only";
    if(s.block===43)return "Teleport T from D5 to D4"+(R.cultivation?"":" · prefetch");
    return (s.block<35?s.left:issued(s))+" · walking memory";
  }
  function focus(){
    const s=blocks[instruction];
    if(s.block===46)return t<basis.t?"D3":R.direct?"D4":"V4";
    if(s.block===44)return "D"+s.right.wire;
    if(s.block===45)return "D"+when.wire;
    if(s.block===43)return "D4";
    if(Array.isArray(s.right))return "D"+s.right[1];
    return "F0";
  }
  function stops(){
    const path=R.path, exit=path&&blocks.find(s=>s.start<=path.exit&&s.stop>path.exit);
    const stages=new Map();
    function add(n,title,body,slot=""){
      const prior=stages.get(n);
      stages.set(n,{n,title,body:prior?prior.body+" "+body:body,slot});
    }
    const input=R.readout?"Start the interference check on 00101.":"Prepare to inject T on D2. D3 and D4 are scratch.";
    add(0,"Start",input+" The entire "+R.bytes+"-byte program is already loaded.");
    if(R.cultivation)cultivation.stops(add);
    for(const d of R.decisions){
      if(d.kind==="CHECK"){
        add(d.t,d.value?"Factory rejects":"Open the Bell port",
          "CHECK "+bits(d.raw,4)+" ⊕ "+bits(d.correction,4)+" = "+bits(d.value,4)+
          (d.value?". Discard F0 and retry the same request.":". The accepted state can cross to D5."));
        if(!d.value){
          const seam=R.contacts.find(c=>c.start>=d.t&&siteName(c.a)==="W5"&&siteName(c.b)==="D5");
          if(seam)add(seam.start,"Bell handoff","W5 and D5 join across the two rings. F0 still holds the accepted resource.");
        }
      }
      if(d.kind==="DOCK")add(d.t,"Independent inverse","The original T† dock selects its correction from the ZZ read. The local m bits persist.");
      if(d.kind==="H")add(d.t,"Hadamard","Six raw outcomes update the two Pauli frames at H4. SWAP moves the data back to D2.");
    }
    if(parity){
      parityStops(add);
      return [...stages.values()].sort((u,v)=>u.n-v.n);
    }
    const [discard,u,v]=take.raw;
    add(take.latches[1],"ZZ byproduct","The D4–D5 join latches "+u+". This byproduct selects X on the resource. The old D4 Z read ("+discard+") is discarded.");
    add(take.t,"T on D4","ZZ and X gave "+u+" and "+v+". Track "+(["I","X","Z","XZ"][u+2*v])+" on D4 as SWAP carries T to D3.");
    const y=reads.find(d=>d.dest===2);
    add(y.latch,"Load the Y helper","The scratch read latches "+y.raw+". Its replacement uses the D4 Y+ launch station.");
    const cx=blocks.filter(s=>Array.isArray(s.right)&&s.right[0]==="CX"&&s.start<a.start);
    for(const s of cx){
      const seam=R.contacts.find(c=>c.start>=s.start&&c.start<s.stop);
      add(seam?.start??s.start,label(s.right)+" surgery","D2 controls D"+s.right[2]+". The same route instruction drives the physical contacts and the decoder geometry.");
    }
    if(path){
      const [,sector,u0,v0]=decode(path.site);
      add(path.hit,"Detector fires",path.slot+" · "+(sector?"X":"Z")+" check ("+u0+", "+v0+") enters Fine. No frame change yet.",path.slot);
      add(path.up,"Fine → L1","After "+R.timers[0]+" ticks the charge promotes on "+path.slot+". L1 starts sending directional messages.",path.slot);
      add(path.exit,"L1 exit","The low boundary commits "+path.axis+"·"+path.slot+" to the local sign. Its contribution to m"+path.dest+" still has to pass through the circuit.",path.slot);
      const carry={
        auto01:"CX24 retires. The Z sign on D4 contributes to the later X readout.",
        reuse:"CX23 retires. The X sign on D3 contributes to its later Z readout."
      };
      add(exit.stop,"Frame transfer",carry[R.id]||"The controller carries the committed Pauli sign through this block.");
    }
    for(const d of [a,b]){
      const p="D"+d.wire, m=reg(d.dest);
      add(d.read+1,p+" sample",p+"’s last physical tick was "+word(d.read)+". Raw "+d.raw+" is available at the patch. "+m+" is still unwritten.");
      add(d.latch,p+" latch","RTL folds the sign of raw "+d.raw+". "+(R.life[d.fresh].birth<d.latch?"The replacement is already walking. ":"Start the replacement. ")+m+" stays unwritten until retirement.");
      const signs=[d.known&&"known "+correction(d)+d.wire,d.frame&&"decoder "+correction(d)+d.wire,d.packet&&"local read"].filter(Boolean);
      const why=signs.length?signs.join(" and ")+(signs.length===2?" cancel.":signs.length===1?" flips the sample.":" flip the sample."):"No sign flips the sample.";
      add(d.t,"Store "+m,(why[0].toUpperCase()+why.slice(1))+" "+m+" = "+d.value+
        (d===a?" selects the "+b.basis+" basis on D4.":(when.value?" enables":" suppresses")+" the Z2 update."));
    }
    if(when.t===R.terminal)add(when.t,"Walking stops","Store m1 and use it immediately for the known Z2 frame. Only the stationary diagnostic remains.");
    else add(when.t,"Z frame",when.value?"The controller toggles known Z2. No physical S surgery is needed.":"The controller leaves known Z2 unchanged. Both scratch slots now hold |0⟩.");
    if(R.readout){
      const reuse=blocks.find(s=>s.start>=when.t&&Array.isArray(s.right)&&s.right[2]===3);
      add(reuse.stop,"Reuse the scratch","D3 now carries a copy of the D2 basis coordinate. The next CNOT uses D4 too.");
      add(R.terminal,"Terminal read","Raw "+bits(R.readout.raw,5)+" ⊕ "+bits(R.readout.correction,5)+" = "+bits(R.readout.value,5)+" in D4…D0 order.");
    }
    add(R.stop,"Release",R.readout?"The readout agrees with the input after uncomputation.":"All eight clean-scratch input columns agree with T/2 up to a common phase for this branch.");
    return [...stages.values()].sort((u,v)=>u.n-v.n);
  }
  const index=()=>find(nav.story,t+1)-1;
  function jump(n,playing=false,block=-1){
    const point=story.find(s=>s.n===n);
    if(point){
      pin=lab?"":point.slot;
      active=-1;track="";timeOrigin=null;
      space.reset();
    }
    return go(n,1,playing,block);
  }
  async function advance(){
    const p=story[index()+1];
    if(p)await jump(p.n,true);
    if(!p||p.n===R.stop)stop();
  }
  function configure(){
    const on=enabled();
    document.body.classList.toggle("adaptive",on);
    $("host").hidden=$("control").hidden=!on;
    $("tryT").hidden=on;
    for(const [id,value,title] of [["speed","story","Story steps"],["event","story","Story step"]]){
      const menu=$(id), prev=menu.querySelector('[value="story"]');
      if(prev&&!on){if(menu.value===value)menu.value=id==="speed"?"6":"up";prev.remove()}
      if(on&&!prev){menu.prepend(option(value,title));menu.value=value}
    }
    document.body.classList.toggle("parity",R.circuit==="parity");
    if(!on)return;
    basis=R.decisions.find(d=>d.kind==="BASIS");
    parity=R.decisions.find(d=>d.kind==="PARITY");
    reads=R.decisions.filter(d=>d.kind==="MR");
    a=reads.find(d=>d.dest===0);b=reads.find(d=>d.dest===1);
    take=R.decisions.find(d=>d.kind==="TAKE");
    when=R.decisions.find(d=>d.kind==="WHEN");
    story=stops();nav.story=story.map(s=>s.n);
    $("storySelect").replaceChildren(...story.map((s,i)=>option(s.n,(i+1)+" / "+story.length+"   "+s.title)));
    $("storySelect").onchange=e=>jump(+e.target.value);
    $("storyBack").onclick=()=>jump(story[find(nav.story,t)-1].n);
    $("storyNext").onclick=()=>jump(story[index()+1].n);
    packetButtons=R.requests.map(q=>{
      const btn=document.createElement("button");
      btn.innerHTML="<strong>"+requestName(q)+"</strong><span>"+pairs(q.hex)+"</span>";
      btn.onclick=()=>jump(q.start,false,q.step);
      btn.setAttribute("aria-label","Request "+(q.index+1)+" · "+phaseGate(q)+" · "+pairs(q.hex));
      return btn;
    });
    $("packets").replaceChildren(...packetButtons);
    lastKey=null;
  }
  function landmarks(){
    return story.map(p=>[p.n,p.title]).concat(reads.map(d=>[d.start,"Issue · "+phaseGate(R.requests[d.request])]));
  }

  // A request may span dozens of blocks. The circuit shows logical order
  // and keeps the two CNOTs independently addressable within one packet.
  function circuit(curr){
    const host=$("circuit"), w=Math.floor(host.getBoundingClientRect().width), y=i=>20+42*(i-2);
    const first=R.requests[take.request].start, pre=t<first, post=R.readout&&t>=when.t&&curr.block!==45;
    const from=pre?0:post?when.t:first, until=pre?first:post?R.terminal:when.t;
    const gates=[];
    for(const q of R.requests){
      if(q.kind==="When"?pre||post:q.start<from||q.start>=until)continue;
      if(q.kind==="Clifford"){
        q.args.gates.forEach((g,j)=>gates.push({...blocks[q.step+j],g,name:label(g)}));
      }else gates.push({...q,g:[q.kind],name:phaseGate(q)});
    }
    $("gateStatus").textContent=pre?"Prepare H2":post?"Reuse · T† · read":"Autocorrected T · D2";
    const dx=(w-30)/gates.length, x=j=>30+dx*(j+.5);
    const active="#89f3d1", past="#9fbed3", future="#7691a8", hot="#ffcf78", blue="#93d1ff";
    const path=(d,c,size=1.5,dash="")=>'<path d="'+d+'" fill="none" stroke="'+c+'" stroke-width="'+size+'" stroke-dasharray="'+dash+'"/>';
    const txt=(u,v,s,c)=>'<text x="'+u+'" y="'+(v+4)+'" fill="'+c+'">'+s+'</text>';
    const line=(x,y,X,Y,c)=>path("M"+x+" "+y+"L"+X+" "+Y,c);
    const rect=(x,y,w,h,c,stroke="none")=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="5" fill="'+c+'" stroke="'+stroke+'"/>';
    const op=(u,v,s,c)=>{
      const width=Math.min(dx-2,Math.max(25,9+7*s.length));
      return rect(u-width/2,v-12,width,24,"#122c40",c)+txt(u,v,s,c);
    };
    const circle=(u,v,r,c,fill)=>'<circle cx="'+u+'" cy="'+v+'" r="'+r+'" stroke="'+c+'" fill="'+fill+'"/>';
    let body="";
    const now=gates.findIndex(g=>g.start<=t&&t<g.stop);
    if(now>=0)body+=rect(x(now)-dx/2,0,dx,127,"#1a4d50");
    for(let i=2;i<5;i++){
      body+=txt(12,y(i),"D"+i,past)+line(29,y(i),w-2,y(i),"#54778e");
    }
    if(!pre&&!post){
      // Dashed dependencies only light up after the corrected result exists.
      const feedbackLine=(i,j,d,c)=>{
        const from=x(i), to=x(i+1), v=y(j);
        const tint=known(d)?c:future;
        const end=j===3?y(4)-14:y(2)+14;
        const k=j===3?1:-1;
        return path("M"+from+" "+(v+13*k)+"H"+to+"V"+end,tint,1.6,"3 2")+
          path("M"+(to-4)+" "+(end-4*k)+"l4 "+4*k+"l4 "+(-4*k),tint)+
          (j===3?txt(from,v+25,reg(d.dest),tint):txt(to-13,y(2)+27,reg(d.dest),tint));
      };
      body+=feedbackLine(5,3,a,hot)+feedbackLine(6,4,b,blue);
    }
    const buttons=[];
    for(const [i,g] of gates.entries()){
      const u=x(i),[kind,k,j]=g.g;
      const c=i===now?active:t>=g.stop?past:future;
      if(kind==="CX"||kind==="SWAP"){
        body+=line(u,y(k),u,y(j),c);
        if(kind==="CX"){
          body+=circle(u,y(k),3.6,c,c)+circle(u,y(j),8,c,"#10283c")+
            line(u-8,y(j),u+8,y(j),c)+line(u,y(j)-8,u,y(j)+8,c);
        }else for(const v of [y(k),y(j)])body+=path("M"+(u-6)+" "+(v-6)+"l12 12m-12 0l12 -12",c,2);
      }else if(kind==="H")body+=op(u,y(k),"H",c);
      else if(kind==="TakeT")body+=op(u,y(4),"T",c);
      else if(kind==="Measure"){
        const d=reads.find(d=>d.request===g.index);
        const basis=d.when==null||t>=d.start?d.basis:"?";
        const color=d===a?hot:d===b?blue:c;
        body+=op(u,y(d.wire),"M"+basis,color);
        if(d.dest===2)body+=txt(u,y(4)+24,"Y+",c);
      }else if(kind==="When")body+=op(u,y(2),t<when.start?"Z?":when.value?"Z":"I",c);
      else if(kind==="Image")body+=op(u,y(2),"T†",c);
      else if(kind==="Readout")for(let n=2;n<=4;n++)body+=op(u,y(n),"M"+(bit(g.args.x_mask,n)?"X":"Z"),c);
      const button=document.createElement("button");
      button.setAttribute("aria-label",g.name+" · "+word(g.start));
      button.setAttribute("aria-current",i===now?"step":"false");
      button.title=g.name+" · "+word(g.start);
      button.style.left=(u-dx/2)+"px";button.style.width=dx+"px";
      button.onclick=()=>jump(g.start,false,g.step??-1);
      buttons.push(button);
    }
    host.innerHTML='<svg width="100%" height="134" aria-hidden="true">'+body+"</svg>";
    host.append(...buttons);
  }
  function program(s,q){
    const pc=q.index;
    for(const [i,button] of packetButtons.entries()){
      button.setAttribute("aria-current",i===pc&&(t<R.terminal||t===q.start)?"step":"false");
      button.classList.toggle("used",t>=R.requests[i].stop);
    }
    const details=$("encoding");
    const body=R.requests.map(r=>r===q?"<mark>"+pairs(r.hex)+"</mark>":pairs(r.hex));
    $("wire").innerHTML="<b>"+pairs(R.wire.slice(0,2))+"</b> · "+body.join(" · ")+" · <b>"+pairs(R.wire.slice(-8))+"</b>";
    const binary=q.hex.match(/../g).map(b=>bits(parseInt(b,16),8)).join(" ");
    const desc={
      Parity:R.direct?"F2 applies T, F3 applies T† · local X/Y choice on D4 · store m0 and m1 · CRC8":"F0 applies T, F1 applies T† · local choice on V4 · store m0 and m1 · CRC8",
      Measure:"Opcode, X/Z and slot · reset, destination and basis selector · CRC8",
      When:"Opcode, axis and slot · invert and source · CRC8",
      TakeT:R.cultivation?"Cultivated T opcode and retry limit minus one · CRC8":"Opcode and retry limit minus one · CRC8",
      Clifford:"Opcode and count · route IDs · CRC8",
      Image:"Phase header, predicate words and route bindings · two CRC8 checks",
      Readout:"Opcode and X mask · CRC8"
    };
    const regUse=q.args.when!=null?" · m"+q.args.when+" = "+bit(q.before,q.args.when)+" selects M"+s.right.basis:"";
    const addr="P"+(pc+1)+" / "+R.requests.length+" · byte "+q.offset;
    details.querySelector("summary").textContent="Serial input · "+R.bytes+" B    /    "+addr+"    /    "+phaseGate(q)+regUse;
    $("unpack").innerHTML="<div>MSB first · header and final CRC32 in bold · offsets from zero</div><code>"+binary+"</code><div>"+desc[q.kind]+"</div>"+
      (q.kind==="Image"?"<code>"+q.listing.join("<br>")+"</code>":"")+
      "<div>RTL block "+s.block+" · route "+s.route+" · local PC "+s.pc+" · r3…r0 "+bits(s.local,4)+"</div>";
    // Actual start and split come from the joint record. Only the
    // local sequencer's layer end includes the post-split guard.
    const joins=R.contacts.filter(c=>s.start<=c.start&&c.start<s.stop);
    if(joins.length){
      const rev=14*(R.d+1), timing=document.createElement("div");
      timing.className="joinTimes";
      const when=n=>word(n)+" (+"+(n%rev)+")";
      timing.innerHTML="<b>Join</b><b>Start</b><b>Split</b><b>Guard ends</b>";
      for(const c of joins){
        const layer=s.layers.find(l=>l.start===c.start);
        const label=document.createElement("span");
        label.textContent=jointName(c);
        timing.append(label);
        for(const n of [c.start,c.stop,layer.stop]){
          const btn=document.createElement("button");
          btn.textContent=when(n);
          btn.onclick=()=>jump(n);
          timing.append(btn);
        }
      }
      $("unpack").insertAdjacentHTML("beforeend","<div>RTL layer times in rounds · (+offset) within each "+rev+"-round program lap</div>");
      $("unpack").append(timing);
    }
    const lines=[...$("tour").children];
    for(const line of lines)line.hidden=+line.dataset.request!==pc;
    $("tour").hidden=lines.every(l=>l.hidden);
    $("position").textContent=t===R.stop?"After the final drain":t>=R.terminal?"Diagnostic probe and drain":s.left+"   /   "+issued(s);
  }
  function memory(s){
    const cells=$("registers");
    const guard=t===when.start?when.source:s.block===44?R.requests[s.request].args.when:null;
    const writing=reads.find(d=>d.t===t);
    const use=t>R.terminal?null:guard;
    const verb=use===0?"m0 → M"+b.basis+" D4":use===1?"m1 → "+(when.value?"enable":"skip")+" Z2":"";
    $("memoryUse").textContent=(writing?"Store "+reg(writing.dest)+(verb?" / ":""):"")+verb;
    cells.replaceChildren();
    for(let i=0;i<4;i++){
      const d=reads.find(d=>d.dest===i), done=d&&known(d);
      const btn=document.createElement("button");
      btn.innerHTML=reg(i)+" <b>"+(done?d.value:"—")+"</b>";
      btn.dataset.index=i;
      btn.classList.toggle("store",writing?.dest===i);
      btn.classList.toggle("reading",use===i);
      btn.disabled=!d;
      btn.title=d?"Go to store at "+word(d.t):"Unused";
      if(d)btn.onclick=()=>jump(d.t);
      cells.append(btn);
    }
    const eq=$("equations");
    eq.innerHTML='<div><span>Read</span><span>Raw</span><span>Known</span><span>Frame</span><span>Local</span><span>Store</span></div>';
    const scratch=reads.find(d=>d.dest===2);
    for(const d of reads){
      const active=t>=d.start&&t<d.t;
      const row=document.createElement("button");
      const terms=["D"+d.wire+"·"+(d.when!=null&&t<d.start?"?":d.basis),t>d.read?d.raw:"·",t>=d.start?d.known:"·",t>=d.start?d.frame:"·",known(d)?d.packet:"·",reg(d.dest)+(known(d)?"="+d.value:"")];
      row.innerHTML=terms.map(v=>"<span>"+v+"</span>").join("");
      row.dataset.index=d.dest;
      row.classList.toggle("waiting",t<d.start);
      row.classList.toggle("reading",active);
      row.onclick=()=>jump(d.read+1);
      row.title="Jump to D"+d.wire+" sample";
      eq.append(row);
    }
    const selected=reads.find(d=>d.start<=t&&t<d.t) || (known(b)?b:t<scratch.t?scratch:a);
    const stages=$("stages");
    stages.replaceChildren();
    for(const [n,caption] of [[selected.read+1,"Sample"],[selected.latch,"Latch"],[selected.t,"Store"]]){
      const btn=document.createElement("button");
      btn.classList.toggle("done",n<=t);
      btn.innerHTML=caption+" <b>"+word(n)+"</b>";
      btn.onclick=()=>jump(n);
      stages.append(btn);
    }
    stages.setAttribute("aria-label","D"+selected.wire+" measurement stages");
    stages.dataset.wire="D"+selected.wire;
  }
  function cause(){
    const path=R.path, row=$("cause");
    row.hidden=!path;
    if(!path){row.replaceChildren();return}
    row.innerHTML="<b>Trace "+path.axis+"·"+path.slot+" → "+reg(path.dest)+"</b>";
    for(const [key,title] of [["hit","Hit"],["up","↑ L1"],["exit","⊕ Exit"]]){
      const button=document.createElement("button");
      button.textContent=title;
      button.title=title+" · "+word(path[key]);
      button.dataset.kind=key;
      button.setAttribute("aria-current",t===path[key]?"step":"false");
      button.onclick=()=>jump(path[key]);
      row.append(button);
    }
  }

  /* parity */
  function render(s){
    const q=R.requests[s.request];
    const i=index(), point=story[i];
    const station=cultivation.narration();
    const key=[instruction,i,station,station?t:"",t===point.n,t===s.start,t>=R.terminal,s.block===46?parityPhase(s):"",
      reads.some(d=>t>d.read&&t<d.latch),$("control").clientWidth].join("/");
    if(lastKey===key)return;
    lastKey=key;
    program(s,q);
    if(parity)parityPanel();
    else {circuit(s);memory(s)}
    cause();
    $("storySelect").value=point.n;
    $("storyBack").disabled=t===R.start;
    $("storyNext").disabled=t===R.stop;
    $("narration").innerHTML="<b>"+word(station?t:point.n)+"</b>   "+(station||point.body);
  }
  function decision(box){
    const d=R.decisions.findLast(x=>x.t<=t);
    const s=blocks[instruction];
    let body="";
    if(d){
      const raw=d.kind==="WHEN"||d.kind==="CULTIVATE"?"":Array.isArray(d.raw)?d.raw.join(""):bits(d.raw,d.kind==="CHECK"?4:d.kind==="READ"?5:1);
      if(d.kind==="CULTIVATE"){
        const shot=R.cultivation.attempts[d.attempt];
        body=short(d)+" · "+shot.fired.length+" / 269 fired<br>"+(d.value?
          "F0 · "+["I","X","Z","XZ"][shot.frame]+" frame · "+shot.residual.length+" residual checks":
          "No patch released · retry P1");
      }else if(d.kind==="MR"){
        body="D"+d.wire+" · "+d.basis+" read → "+reg(d.dest)+"<br>"+raw+" ⊕ "+d.known+" ⊕ "+d.frame+" ⊕ "+d.packet+" = "+d.value;
      }else if(d.kind==="BASIS"){
        body="Raw ZZ ⊕ signs = "+d.raw+" ⊕ "+d.correction+" → "+short(d)+"<br>Basis latched · m0 and m1 pending";
      }else if(d.kind==="PARITY"){
        body=short(d)+" · "+(d.value&2?"enable":"skip")+" Z2";
      }else if(d.kind==="READ"||d.kind==="CHECK"){
        const n=d.kind==="READ"?5:4;
        body=short(d)+" · "+raw+" ⊕ "+bits(d.correction,n)+" = "+bits(d.value,n);
      }else if(d.kind==="WHEN"){
        body=reg(d.source)+" = "+bit(d.before,d.source)+" · "+(d.value?"toggle":"skip")+" "+d.axis+d.wire;
      }else if(d.kind==="H"||d.kind==="TAKE"){
        body=short(d)+" · raw "+raw;
      }else {
        body=(d.kind==="DOCK"?"Dock":"T"+d.j)+" · "+(d.value?"Install S":"Discard Y+")+
          "<br>"+raw+" ⊕ "+d.correction+(d.inverse?" ⊕ 1":"")+" = "+d.value;
      }
    }
    // WHEN changes the known frame on issue. The decoder packet still
    // includes the independent terminal comparison.
    const finalAction=d?.kind==="WHEN"&&d.t===R.terminal;
    const after=s.stop===R.terminal?t===R.stop:t>=s.stop;
    const x=after?s.outFrame:s.frame, k=after||finalAction?s.outKnown:s.known;
    const title=finalAction?(after?"Frame after drain":"Known frame updated · walk stopped at "+word(d.t)):
      "Latest decision"+(d?" · "+word(d.t):"");
    box.innerHTML="<h3>"+title+"</h3>"+
      (body||"Waiting for the first result.")+
      (t>=R.terminal&&R.readout?"":'<div class="num">D4…D0   X '+bits(x&31,5)+"   Z "+bits(x>>5,5)+
        ' <small>decoder</small><br>D4…D0   X '+bits(k&31,5)+"   Z "+bits(k>>5,5)+' <small>known</small></div>');
  }
  function band(c,x,start,stop){
    if(parity&&start===basis.start){
      for(const [n,title] of [[basis.t,"Basis"],[parity.samples[1],R.direct?"Read ×2":"Read ×3"],[parity.t,"Store"]]){
        line(c,x(n)-1,23,x(n)-1,44,"#d88b28",2);
        if(x(stop)-x(start)>295)text(c,title,x(n)-6,33,"#15364d",11,"right",600);
      }
    }
    for(const d of reads){
      if(d.start!==start)continue;
      const tint=d.dest===0?"#d88b28":"#2381b1";
      for(const [n,title] of [[d.read+1,"Sample"],[d.latch,"Latch"],[d.t,"Store "+reg(d.dest)]]){
        line(c,x(n)-1,23,x(n)-1,44,tint,2);
        const width=x(n)-x(start);
        if(x(stop)-x(start)>280&&width>60)text(c,title,x(n)-6,33,"#15364d",11,"right",600);
      }
    }
  }
  // The read face stays attached to the old lifetime. The replacement
  // may already be visible by the time the register gets written.
  function annotate(note,P,all,extent){
    if(parity&&R.direct&&t>=basis.t&&t<parity.t){
      for(const [i,slot,b] of [[0,"D3","X"],[1,"D4","XY"[basis.value]]]){
        const cut=parity.samples[0], age=t-cut;
        if(!all.has(slot)||age>extent||(i===1&&age>=0&&t<parity.samples[1]))continue;
        const [x,y]=all.get(slot);
        note(P(x+.29,y,Math.max(0,age)),slot+" · M"+b,age<0?"paired read":"raw "+parity.meters[i],i?"#ffcf78":"#93d1ff",age<0?basis.t:cut,93);
      }
    }else if(parity&&t>=basis.t&&t<parity.t){
      const age=t-parity.samples[1];
      if(age<=extent)for(const [i,slot,b] of [[1,"D3","X"],[2,"D4","Z"],[3,"V4",basis.value?"Z":"X"]]){
        if(!all.has(slot)||(age<0&&slot!=="V4"))continue;
        const [x,y]=all.get(slot);
        note(P(x+.29,y,Math.max(0,age)),slot+" · M"+b,age<0?"j = "+basis.value:"raw "+parity.meters[i],i===3?"#ffcf78":"#93d1ff",age<0?basis.t:parity.samples[1],93);
      }
    }
    const d=reads.find(d=>t>=d.start&&t<=d.t);
    if(!d)return;
    const slot="D"+d.wire;
    if(!all.has(slot))return;
    const [x,y]=all.get(slot);
    const tint=d.dest===0?"#ffcf78":d.dest===1?"#93d1ff":"#b6ead8";
    if(t<=d.read){
      note(P(x+.29,y,0),slot+" · M"+d.basis,(d.when==null?"→ "+reg(d.dest):"m"+d.when+" = "+bit(d.before,d.when)),tint,d.read+1,93);
    }else if(t-d.read-1<=extent){
      note(P(x+.29,y,t-d.read-1),slot+" · raw "+d.raw,known(d)?reg(d.dest)+" = "+d.value:t<d.latch?"Guard":"Latched",tint,d.read+1,93);
    }
  }
  return {configure,blockName,short,phase,focus,render,decision,band,annotate,landmarks,jump,advance};
})();

// A programs use individual requests. The B controller fuses multiple
// requests and can begin the next TAKE while H is still in flight.
const feedback=Object.fromEntries(Object.keys(legacyFeedback).map(key=>
  [key,(...args)=>(R?.pipeline?pipeline:legacyFeedback)[key](...args)]));
