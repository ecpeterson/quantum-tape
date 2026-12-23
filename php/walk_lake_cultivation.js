// The fixed station and its enlarged lab view share the physical gate
// selector. A decoder pass is a separate coordinate of the same tick.
const cultivation=(()=>{
  let data, index=0, shot, timer, picked, points=[], route=[];
  const inset=$("stationView"), map=$("stationSites");
  const frame=a=>["I","X","Z","XZ"][a.frame];
  const layerAt=(a,n,sub)=>(n-a.stop)*6+sub+data.gates.length;
  const tickAt=(a,k)=>a.stop+Math.floor((k-data.gates.length)/6);
  const subAt=k=>mod(k-data.gates.length,6);
  const layer=()=>shot?Math.min(data.gates.length,layerAt(shot,t,gateDisplay.layer)):-1;
  const powered=()=>!!shot&&t<shot.stop&&layer()>=0;
  const current=()=>data.phases.findLast(([k])=>k<=layer())?.[1];
  const faultTicks=()=>R.cultivation?.attempts.flatMap(a=>a.faults.map(([k])=>
    a.stop+Math.floor((k-R.cultivation.gates.length)/6)))||[];
  const fault=()=>shot?.faults.find(([k])=>k===layer());
  const faultNow=()=>!!fault();
  const xy=q=>[2*(q%8)+((q>>3)&1)+(q<128?-16:0),(q>>3)&15];
  const labX=x=>mod(x,128);
  const location=q=>{
    const [u,v]=xy(q);
    return (q<128?"F7":"F0")+" ("+labX(u)+", "+v+")";
  };
  const phase=k=>data.phases.findLast(([n])=>n<=k)[1];
  function title(){
    if(shot&&t===shot.stop)return "Attempt "+(index+1)+" rejected · retry P1";
    return "Cultivate T · attempt "+(blocks[instruction].attempt+1)+" · "+
      (powered()?current():"waiting for the launch window");
  }
  function stops(add){
    for(const [i,a] of data.attempts.entries()){
      const name="Try "+(i+1)+" · ";
      add(tickAt(a,0),name+"fixed station","The last 77 gate layers of this F/W lap use panels F7 and F0. D continues walking.");
      add(tickAt(a,8),name+"inject T","A single T seeds the small patch. Inspect its gate on F7.");
      add(tickAt(a,23),name+"check T","Seven T gates act together. The inverse layer follows during the second check.");
      add(tickAt(a,35),name+"ZZ surgery","Three rounds connect the small patch to the surface code across the periodic edge.");
      add(tickAt(a,53),name+"grow","Grow to distance seven, then measure the outgoing surface checks.");
      for(const [k,q,pauli] of a.faults)add(tickAt(a,k),name+phase(k),
        "Simulator fault "+pauli+" at "+location(q)+" in layer "+k+". The station sees only its measurement reports.");
      if(!a.accepted){
        add(a.stop,"Reject · retry P1",a.fired.length+" strict checks fired. No state is released. Repeat the request without advancing the program.");
      }else{
        add(a.stop,"F0 departs","All 269 strict checks passed. F0 starts with frame "+frame(a)+". "+
          (a.residual.length?a.residual.length+" differences enter the fine decoder.":"All 48 comparisons agree."),"F0");
        if(a.residual.length)add(a.stop+1,"F0 · two cancellations","The four incoming charges meet in pairs on the first pass. No logical sign changes.","F0");
      }
    }
    const p=R.flyby.apertures[0];
    add(p.join-p.wait,"Align the port","The accepted T is on F0. The Bell pair waits for W5 and D5 to reach the fixed window together.");
    add(p.join,"Bell handoff","W5 and D5 join for one pitch. The factory and computer both continue to walk.");
    add(p.split,"Split","The quantum link closes. Delayed classical messages can still cross the split.");
  }
  function configure(){
    data=R.cultivation;shot=null;picked=null;points=[];route=[];
    $("tryCult").textContent=R.id==="cult"?"See retry →":R.id==="cultRetry"?"See first pass →":"Cultivate T →";
    const bar=$("cultRoute");
    bar.replaceChildren();
    bar.hidden=!data;
    if(!data)return;
    const button=(name,n,k,cut)=>{
      const b=document.createElement("button");
      b.textContent=name;b.dataset.tick=n;b.title="Jump to tick "+word(n);
      b.onclick=()=>{
        if(R.flyby.apertures.some(p=>p.join===n))space.configure(new URLSearchParams({view:"port",scale:"log"}));
        else if(!space.on()||bellPort.on())space.configure(new URLSearchParams({view:"trail",scale:"log"}));
        activeCamera(n);
        go(n,1,false,-1,k==null?null:subAt(k));
      };
      bar.append(b);
      route.push({b,n,k,cut});
    };
    if(R.pipeline){
      // A later attempt can run underneath the current computation. Keep
      // jumps in physical time order and expose the outcome only at its cut.
      const jumps=[];
      for(const a of data.attempts){
        if(!a.attempt)jumps.push([a.request?"Fetch P"+(a.request+1):"Seed",tickAt(a,8),8]);
        if(a.request)jumps.push(["Decision",a.stop,null,a]);
      }
      R.flyby.apertures.forEach((p,i)=>jumps.push(["Bell "+(i+1),p.join]));
      for(const a of R.sources)if(a.kind==="Y")
        jumps.push([siteName(a.i)+" Y+",a.t-a.rounds/2]);
      for(const s of R.pipeline.stages){
        if(s.stage==="H_JOIN"&&s.leg===1)jumps.push(["XX · V2",s.start]);
        if(s.stage==="MY")jumps.push(["MY₄",s.start]);
        if(s.stage==="H_RESET")jumps.push(["H done",s.stop]);
      }
      jumps.push(["Out",R.terminal]);
      for(const jump of jumps.sort((a,b)=>a[1]-b[1]))button(...jump);
    }else{
      for(const [i,a] of data.attempts.entries()){
        const tag=document.createElement("b");
        tag.textContent="Try "+(i+1);
        bar.append(tag);
        for(const [k,label] of [[8,"Seed"],[23,"T check"],[35,"ZZ"],[53,"Grow"],[75,"Surface"]]){
          button(label,tickAt(a,k),k);
        }
        button("Decision",a.stop,null,a);
      }
      const final=data.attempts.at(-1);
      if(final.residual.length)button("F0 pairs",final.stop+1);
      button("Bell XX",R.flyby.apertures[0].join);
      button("D4",R.decisions.find(d=>d.kind==="TAKE").t);
      button("X / Y",R.decisions.find(d=>d.kind==="BASIS").t);
      button("Z₂",R.terminal);
    }
    const phases=$("stationPhases");
    phases.replaceChildren();
    for(const [k,name] of [[0,"Encode"],[23,"Check"],[35,"ZZ"],[53,"Grow"],[59,"Surface"]]){
      const b=document.createElement("button");
      b.textContent=name;
      b.dataset.k=k;
      b.onclick=()=>seek(k);
      phases.append(b);
    }
    $("stationLayer").max=data.gates.length;
  }
  function activeCamera(n){
    track=pin="";timeOrigin=null;space.reset();active=-1;
    if(R.pipeline||n<=data.attempts.at(-1).stop||bellPort.on())lab=true;
    if(n===data.attempts.at(-1).stop+1){lab=false;pin="F0";$("span").value="40"}
  }
  function sync(n,sub){
    if(!data)return;
    const before=shot;
    index=data.attempts.findIndex(a=>tickAt(a,0)<=n&&n<=a.stop);
    shot=data.attempts[index];
    if(before!==shot||t!==n)picked=null;
    if(!shot)return;
    if(sub!=null)gateDisplay.layer=clamp(+sub|0,0,5);
    else if(t!==n||before!==shot){
      const first=layerAt(shot,n,0), preferred=[...shot.faults.map(f=>f[0]),8,...data.phases.map(p=>p[0])];
      gateDisplay.layer=(preferred.find(k=>k>=first&&k<first+6)??first)-first;
    }
  }
  function write(h){
    if(!data)return;
    if(!lab)h.set("cam","follow");
    if(shot)h.set("sub",gateDisplay.layer);
  }
  function seek(k,play=false){
    if(!shot)return;
    picked=null;
    return go(tickAt(shot,k),1,play,-1,subAt(k));
  }
  function pause(){
    clearTimeout(timer);timer=null;
    $("stationPlay").textContent="▶ Layers";
  }
  $("stationPlay").onclick=()=>{
    if(timer)return pause();
    stop();
    const end=data.gates.length;
    let k=layer()>=end?-1:layer();
    const next=async()=>{
      await seek(++k,true);
      if(!timer)return;
      if(k>=end){pause();updateLink()}
      else timer=setTimeout(next,205);
    };
    timer=setTimeout(next,0);
    $("stationPlay").textContent="Ⅱ Pause";
  };
  $("stationLayer").oninput=e=>seek(+e.target.value);
  $("stationRewind").onclick=()=>seek(0);
  $("stationPrev").onclick=()=>seek(layer()-1);
  $("stationNext").onclick=()=>seek(layer()+1);
  map.onclick=e=>{
    const q=points.findIndex(([x,y,r])=>Math.hypot(x-e.offsetX,y-e.offsetY)<r);
    picked=q<0||picked===q?null:q;
    redraw();
  };
  function draw(){
    const open=!!shot&&space.on()&&!bellPort.on();
    inset.hidden=!open;
    document.body.classList.toggle("stationOpen",open);
    if(!data)return;
    const here=route.findLast(v=>v.n<=t&&(v.n<t||v.k==null||v.k<=layer()));
    for(const item of route){
      const {b,cut}=item;
      if(cut){
        const done=t>=cut.stop;
        b.textContent=(done?(cut.accepted?"Accept":"Reject"):"Decision")+" "+cut.stop;
        b.dataset.result=done?(cut.accepted?"pass":"retry"):"";
      }
      b.setAttribute("aria-current",here===item?"step":"false");
    }
    if(!open)return;
    const k=layer(), decided=t===shot.stop, end=data.gates.length;
    inset.dataset.layer=k;
    $("stationClock").textContent=decided?"tick "+t:"tick "+t+" · gate "+gateDisplay.layer;
    const trial=R.pipeline?"P"+(shot.request+1)+" · try "+(shot.attempt+1):"Try "+(index+1);
    $("stationPhase").textContent=trial+" · "+(decided?"Decision":current()||"Waiting");
    $("stationIndex").textContent=decided?"Latched":k<0?"Before layer 0":"Layer "+k+" / "+(end-1);
    $("stationPrev").disabled=k<=0;
    $("stationNext").disabled=decided;
    $("stationLayer").value=Math.max(k,0);
    $("stationLayer").setAttribute("aria-valuetext",$("stationIndex").textContent);
    const buttons=[...$("stationPhases").children],on=buttons.findLast(b=>+b.dataset.k<=k);
    for(const b of buttons)b.setAttribute("aria-pressed",String(!decided&&b===on));
    const reports=data.taps.filter(([n])=>n<=k).length;
    const ready=data.detectors.filter(([n])=>n<=k).length;
    const fired=shot.fired.filter(j=>data.detectors[j][0]<=k);
    $("stationCounts").textContent=reports+"/304 reports · "+ready+"/269 checks ready";
    const result=$("stationResult");
    result.dataset.state=decided&&shot.accepted?"accept":fired.length?"flag":"";
    if(decided){
      result.textContent=shot.accepted?"ACCEPT  ·  "+frame(shot)+" frame → F0  ·  "+shot.residual.length+" of 48 differ":
        "REJECT  ·  "+fired.length+" fired  ·  no F0 release";
    }else result.textContent=fired.length?"Odd checks "+fired.join(", ")+" · pending":
      "No odd checks yet · decision at tick "+shot.stop;
    const mask=axis=>axis.toUpperCase()+" = "+data[axis].map(j=>shot.reports[j]).join(" ⊕ ")+" = "+(shot.frame>>(axis==="x"?0:1)&1);
    $("stationLegend").innerHTML=decided?(shot.accepted?
      mask("x")+"<br>"+mask("z"):"Odd checks "+fired.join(", ")+"<br>Retry the same request on the next lap."):
      '<span style="color:#83d7ff">●─⊕ CX</span>　<span style="color:#86f2d2">○ Reset</span>　<span style="color:#ff99c2">◇ Read</span>　<span style="color:#ffcf78">◆ T / T†</span><br>Fixed F7 and F0 meet at the wrap.';
    paint(k,decided);
  }
  // A cut is a register view, never another gate layer. On rejection
  // expose the failed parity equations without creating a phantom F0.
  function rejection(c,w,h){
    const cols=23, dx=Math.min((w-10)/cols,(h-36)/12), left=(w-cols*dx)/2;
    const focus=picked??shot.fired[0];
    text(c,"Strict checks · 0–268",w/2,13,purple,12,"center",650);
    points=data.detectors.map((mask,j)=>{
      const a=left+(.5+j%cols)*dx,b=27+(.5+Math.floor(j/cols))*dx;
      const odd=shot.fired.includes(j);
      box(c,a-dx*.4,b-dx*.4,dx*.8,dx*.8,2,odd?rose:"#244862",j===focus?fg:null,1.8);
      if(odd)text(c,j,a,b+.4,"#46152b",Math.max(8,dx*.5),"center",750);
      return [a,b,dx*.5];
    });
    const terms=data.detectors[focus].slice(1);
    $("stationPick").textContent="Check "+focus+" · "+terms.map(j=>"r"+j+"("+shot.reports[j]+")").join(" ⊕ ")+" = "+Number(shot.fired.includes(focus));
    map.setAttribute("aria-label","Select a strict check to see its input reports. "+$("stationPick").textContent);
  }
  function handoff(c,w,h){
    const pitch=Math.min((w-28)/32,(h-36)/16);
    const top=(h-16*pitch+17)/2, side=16*pitch;
    const hits=new Map();
    for(const [level,,kind,,id] of rows.get(t)?.[0]||[]){
      if(level||kind!=="in"||siteName(id>>16)!=="F0")continue;
      const [,s,u,v]=decode(id),b=2*v+(u+s)%2;
      hits.set((s?b:u)+8*(s?u:b),id);
    }
    const changed=[];
    points=[];
    for(const l of [0,1]){
      const x0=w/2+(l?9:-9-side);
      box(c,x0,top,side,side,5,"#182f49","#506781");
      text(c,l?"F0 · Fine inputs":"F0 · last reports",x0+side/2,11,purple,w<360?10:12,"center",680);
      for(const [i,j] of data.face.entries()){
        const [u,v]=xy(data.taps[j][1]);
        const a=x0+(u+1)*pitch,b=top+(v+1)*pitch,r=pitch*.55;
        const id=hits.get(u/2+4*v);
        const hot=id!=null,selected=picked!=null&&picked%48===i;
        const digit=l?(hot?sector(id):"·"):shot.reports[j];
        const tint=l?(hot?color(id):"#36516a"):digit==="1"?mint:"#55728d";
        dot(c,a,b,r,tint);
        text(c,digit,a,b+.4,l&&!hot||!l&&digit==="0"?fg:"#0c2031",Math.max(8,r*1.55),"center",700);
        if(selected||hot){
          c.strokeStyle=selected?fg:color(id);c.lineWidth=1.7;
          c.beginPath();c.arc(a,b,r+2.6,0,Math.PI*2);c.stroke();
        }
        points.push([a,b,pitch*.93]);
        if(l&&hot)changed.push(id);
      }
    }
    arrow(c,w/2-6,top+side/2,w/2+6,top+side/2,mint,1.8,4);
    if(picked!=null){
      const j=data.face[picked%48],[u,v]=xy(data.taps[j][1]),id=hits.get(u/2+4*v);
      $("stationPick").textContent="r"+j+" = "+shot.reports[j]+" · "+(id==null?"no input":describe(id)+" enters Fine");
    }else{
      const x=changed.filter(id=>sector(id)==="X").length;
      $("stationPick").textContent="48 comparisons  ·  "+x+" X and "+(changed.length-x)+" Z detections";
    }
    map.setAttribute("aria-label",$("stationPick").textContent+". Select a check to inspect both ends.");
  }
  function paint(k,decided){
    const [c,w,h]=canvas("stationSites");
    if(decided)return shot.accepted?handoff(c,w,h):rejection(c,w,h);
    const pitch=Math.min((w-14)/32,(h-31)/16);
    const center=w/2,y0=23+(h-25-pitch*16)/2;
    const x=u=>center+(u+.5)*pitch,y=v=>y0+(v+.5)*pitch;
    const cmd=data.gates[k];
    const bitAt=new Map();
    data.taps.forEach(([n,site],j)=>{
      if(n===k)bitAt.set(site,j);
    });
    const strike=showFaults&&fault();
    const select=picked??(strike?strike[1]:null);
    const summary=new Map();
    points=[];
    for(const [n,dx] of [[7,-16],[0,0]]){
      const X=center+dx*pitch;
      box(c,X+1,y0,16*pitch-2,16*pitch,5,n?"#192d49":"#1b334e","#506781");
      text(c,"F"+n+"  ·  lab panel",X+8*pitch,11,purple,12,"center",680);
    }
    line(c,center,18,center,y0+16*pitch+1,purple,1.6);
    let description="";
    for(let q=0;q<256;q++){
      const [u,v]=xy(q),a=x(u),b=y(v),z=parseInt(cmd?.[q]||"0",36);
      const j=bitAt.get(q),r=pitch*.35;
      points.push([a,b,pitch*.71]);
      if(z>=6&&z<10){
        const dir=z-6;
        line(c,a,b,x(u+(dir&1?1:-1)),y(v+(dir&2?1:-1)),base[1],1.6);
      }
      if(z<2)dot(c,a,b,z?1.8:1.15,z?"#7399ae":"#38526a");
      else{
        const col=z<=3?mint:z<=5?rose:z<14?base[1]:base[0];
        const kind=z>=6&&z<=9?"CX":gateDisplay.describe(z);
        if(z<10||z>13)summary.set(kind,(summary.get(kind)||0)+1);
        if(z<=3||z>=10&&z<=13){
          c.fillStyle="#12263b";c.strokeStyle=col;c.lineWidth=1.6;
          c.beginPath();c.arc(a,b,r,0,2*Math.PI);c.fill();c.stroke();
          if(z!==2){line(c,a-r,b,a+r,b,col,1.4);line(c,a,b-r,a,b+r,col,1.4)}
        }else if(z<=5||z>=14){
          c.save();c.translate(a,b);c.rotate(Math.PI/4);
          box(c,-r,-r,2*r,2*r,1,z>=14||shot.reports[j]==="1"?col:"#102338",col,1.6);
          c.restore();
        }else dot(c,a,b,r*.78,col);
      }
      if(select===q){
        const value=j!=null?" · r"+j+" = "+shot.reports[j]:"";
        const dir=(z-6)%4,peer=z>=6&&z<14?" ↔ ("+labX(u+(dir&1?1:-1))+", "+(v+(dir&2?1:-1))+")":"";
        description=location(q)+" · "+gateDisplay.describe(z)+peer+value;
      }
    }
    if(select!=null){
      const [a,b]=points[select];
      c.beginPath();c.arc(a,b,pitch*.73+1,0,2*Math.PI);c.strokeStyle=fg;c.lineWidth=1.4;c.stroke();
    }
    if(strike){
      const [,q,p]=strike,[a,b]=points[q];
      faultMark(c,a,b,Math.max(7,pitch*.6),p);
      if(select===q)description=p+" fault · "+description;
    }
    $("stationPick").textContent=description||([...summary].map(([key,n])=>n+" "+key).join(" · ")||"Station idle");
    map.setAttribute("aria-label",$("stationPick").textContent+". Select a site to inspect its command.");
  }
  function overlay(c,at,scale,tracks=false){
    if(!powered()||!lab)return;
    for(const j of [0,7]){
      const corners=[[0,0],[1,0],[1,1],[0,1]].map(([x,y])=>at(j+x,y));
      c.beginPath();for(const p of corners)c.lineTo(...p);
      c.closePath();c.fillStyle="#433b68";c.fill();c.strokeStyle=purple;c.lineWidth=1.6;c.stroke();
      if(scale>31)text(c,"F"+j,...at(j+.5,.5),fg,11,"center",650);
    }
    const hit=showFaults&&fault();
    if(tracks&&hit){
      const [u,v]=xy(hit[1]);
      faultMark(c,...at(mod(u+.5,128)/16,(v+.5)/16),6,hit[2],true);
    }
  }
  // Fixed hardware coordinates, including the F7 side of the periodic
  // edge. Only the outgoing patch acquires a decoder lifetime.
  function historyMarks(first){
    if(!data||!showFaults)return [];
    const marks=[];
    for(const a of data.attempts)for(const [k,q,pauli] of a.faults){
      const n=tickAt(a,k);
      if(n<first||n>t||n===t&&k!==layer())continue;
      const [u,v]=xy(q);
      marks.push({n,k,pauli,panel:q<128?7:0,x:(labX(u)+.5)/16,y:(v+.5)/16});
    }
    return marks;
  }
  function narration(){
    if(!shot||t>=shot.stop)return "";
    if(layer()<0)return "The station starts on the next gate layer.";
    const f=fault();
    const frame=showFaults&&f?"Simulator fault "+f[2]+" at "+location(f[1])+". ":"";
    const stage=data.phases.findLastIndex(([k])=>k<=layer());
    const text=[
      layer()<8?"Prepare the small patch across the wrap.":"A single T seeds the small patch on F7.",
      "Stabilize the small patch before testing the state.",
      "Apply seven T gates in parallel and begin the first check.",
      "The second check includes seven inverse T gates.",
      "Start the ZZ measurement between the small patch and the receiver.",
      "Repeat the seam checks on the same stationary sites.",
      "Finish the ZZ measurement. The transfer signs come from local parities.",
      "Grow the receiver to distance seven.",
      "Measure the surface checks on F0.",
      "Repeat the surface checks to compare consecutive rounds.",
      "The station sees measurement reports. The last 48 signs will initialize the walking comparisons on acceptance."
    ];
    return frame+text[stage];
  }
  const faultLabel=()=>faultNow()?fault()[2]+" fault · "+location(fault()[1])+" · station layer "+layer():"";
  return {narration,historyMarks,faultLabel,configure,sync,write,draw,pause,active:powered,faultTicks,faultNow,title,stops,overlay};
})();
