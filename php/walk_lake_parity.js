// The parity replay uses physical layer dates for the interior of P3.
function parityPhase(s){
  const guard=splitGuard(s);
  if(guard)return guard.label;
  const i=s.layers.findIndex(l=>t<l.stop);
  if(R.direct)return ["ZZ · D2 and D3","ZZ · D3 and D4",
    t<parity.samples[0]?"MX3 · M"+"XY"[basis.value]+"4":
    t<parity.samples[1]?"D4 stationary Y read":"D3 and D4 restart in Z+ · read signs settling"][i]||"Align to next lap";
  return ["ZZ · D2 and D3","ZZ · D3 and D4","Launch |Y+⟩ on V4","XX · D4 and V4",
    t<parity.samples[1]?"MX3 · MZ4 · M"+(basis.value?"Z":"X")+" V4":"D3 restarts in Z+ · read signs settling","Reset D4"][i]||"Align to next lap";
}
function parityStops(add){
  const p=R.path, layers=blocks.find(s=>s.block===46).layers;
  const [e,f]=basis.meters, [b,r,c,d]=parity.meters, j=basis.value, q=bit(parity.value,1);
  const helper=j?"Z":"X";
  if(take){
    add(take.start,"Take the accepted T","Teleport the resource from D5 to D4. The data patch D2 stays in place on its ring.");
    add(take.t,"T delivered","The byproducts of the transfer are tracked on D4. Keep the T state there and prepare the neighboring relay.");
  }
  for(const m of reads){
    const target=m.reset==="T"?"raw T":"relay";
    add(m.read+1,"Clear D"+m.wire,"Measure the old scratch in Z. Its result will go to m2 at retirement.");
    add(m.latch,"Prepare "+target,m.reset==="T"?"Launch directly at D4. No batch check protects this seed.":"Replace D3 with |+⟩ to connect the data to D4.");
    add(m.t,"Store m2","D"+m.wire+" now carries the "+target+". The discarded scratch gave m2 = "+m.value+".");
  }
  if(p){
    const [,,u,v]=decode(p.site);
    const fault=R.physical?.find(f=>f[0]===p.hit-1&&f[1]===(p.site>>16));
    if(fault)add(fault[0],"Physical fault",p.slot+" · "+fault[3]+" on layer "+fault[2]+" carries "+fault[5]+". The decoder has only the measured comparisons.",p.slot);
    const simultaneous=R.physical?.find(f=>f[0]===p.hit&&f[1]===(p.site>>16));
    add(p.hit,"Detector fires",(simultaneous?simultaneous[5]+" on "+simultaneous[3]+" in this same tick. ":"")+p.slot+" · Z check ("+u+", "+v+") enters Fine. No frame change yet.",p.slot);
    add(p.up,"Fine → L1","The charge promotes after "+R.timers[0]+" ticks. L1 starts sending directional messages.",p.slot);
    add(p.exit,"L1 exit",p.slot+" contributes an X sign at the low boundary. "+
      (R.raw?"The second ZZ will need that sign to choose the "+(R.direct?"D4":"V4")+" basis.":"D2 keeps walking through the retry. Later frame updates can cancel this contribution."),p.slot);
  }
  add(layers[0].start,"ZZ on D2 and D3","Connect the data to the |+⟩ relay. D4 keeps the T state.");
  add(basis.samples[0],"First parity","Raw e = "+e+". The relay now carries the input coordinate up to a known or tracked offset.");
  add(layers[1].start,"ZZ on D3 and D4","The two ZZ results will give the data–T parity. The relay’s X frame cancels in their XOR.");
  add(basis.samples[1],"Second parity","Raw f = "+f+". Both ZZ samples exist. The local basis latch still waits for sign corrections.");
  if(R.direct){
    const [r,d]=parity.meters, [cut,ret]=parity.samples;
    add(basis.t,"Select M"+"XY"[j]+"4","Raw e ⊕ f = "+basis.raw+". The combined sign "+basis.correction+" gives j = "+j+". D3 and D4 start their last walk. m0 and m1 are still pending.");
    add(cut,"D3 clears the runway","D3 returns X = "+r+". "+(j?"D4 stays here for one pitch. Its last expansion waits for the reader while the other patches keep walking.":"D4 returns X = "+d+"."));
    if(j){
      add((cut+ret)/2,"Stationary Y reader","D3 is gone. The D4 reader reverses the clean Y preparation. Look behind the moving D4 slot in Lab.");
      add(ret,"D3 and D4 restart in Z+","Y4 = "+d+". Keep both raw bits. V3 and V4 track the fresh patches while the old read signs settle. "+R.rtl.spatial.upstream_rows+" rows were buffered.");
    }
  }else{
  add(layers[2].start,"Y helper","Launch |Y+⟩ on V4. Keep the T resource on D4.");
  add(basis.t,"Select M"+helper,"Raw e ⊕ f = "+basis.raw+". "+(R.raw?"The decoder flips f.":"Known X4 flips the parity. The decoder’s X2 and X4 cancel.")+" The dock latches j = "+j+" for M"+helper+" and starts XX. m0 and m1 are pending.");
  add(parity.samples[0],"XX sample","Raw b = "+b+" from the D4–V4 join. The three remaining reads share a layer.");
  add(layers[4].start,"Three reads","Read D3 in X, D4 in Z and V4 in "+helper+" together. The T patch needs no later read.");
  add(parity.samples[1],"Three samples","Raw r = "+r+", c = "+c+" and d = "+d+". Their signs will travel in the output frame. D3 starts again in Z+. V4 is still occupied by the helper’s decoder.");
  }
  if(!R.direct)add(layers.at(-1).start,"Recycle D4","D3 is already walking. Start D4 in |0⟩.");
  add(parity.t,"Write m0 and m1","Store j = "+j+" and q = "+q+" together. The last packet uses m1 to "+(q?"enable":"skip")+" Z2.");
  add(R.stop,"Release","The stationary diagnostic is complete. All eight columns agree with T on D2 scaled by "+(R.direct?"1/4":"1/8")+" up to a common phase.");
}
function parityCircuit(layers){
  const host=$("circuit"), w=Math.floor(host.getBoundingClientRect().width);
  const names=R.direct?["D2","D3","D4"]:["D2","D3","D4","V4"];
  const y=i=>R.direct?23+43*i:16+33*i, mx=known(basis)?(R.direct?"XY":"XZ")[basis.value]:"?";
  const gates=[
    [0,R.raw?"Raw T":R.cultivation?"Cultivate T":"Take T",[[2,"T"]]],
    [R.requests[1].start,"Relay",[[1,"+"]]],
    [layers[0].start,"ZZ23",[[0,"Z"],[1,"Z"]]],
    [layers[1].start,"ZZ34",[[1,"Z"],[2,"Z"]]],
    ...(R.direct?[[layers[2].start,"Read ×2",[[1,"MX"],[2,"M"+mx]]]]:[
    [layers[2].start,"Y helper",[[3,"Y+"]]],
    [layers[3].start,"XX4V4",[[2,"X"],[3,"X"]]],
    [layers[4].start,"Read ×3",[[1,"MX"],[2,"MZ"],[3,"M"+mx]]],
    ]),
    ...(R.direct?[[parity.samples[1],"Z+ ×2",[[1,"0"],[2,"0"]]]]:[
      [parity.samples[1],"Z+ D3",[[1,"0"]]],
      [layers.at(-1).start,"Z+ D4",[[2,"0"]]]]),
    [when.start,"Z2 if m1",[[0,t<when.start?"Z?":when.value?"Z":"I"]]]
  ];
  $("gateStatus").textContent=(R.raw?"Raw seed":R.cultivation?"Cultivated":"Factory")+" · "+(R.flyby?word(R.terminal)+" ticks":word(R.laps)+" laps");
  const dx=(w-27)/gates.length, x=i=>27+dx*(i+.5), cw=Math.min(dx-3,30);
  const text=(u,v,s,c)=>'<text x="'+u+'" y="'+(v+4)+'" fill="'+c+'">'+s+'</text>';
  const line=(u,v,X,Y,c)=>'<path d="M'+u+' '+v+'L'+X+' '+Y+'" stroke="'+c+'" stroke-width="1.5"/>';
  const now=t>=R.terminal?-1:gates.findLastIndex(g=>t>=g[0]);
  let svg=now<0?"":'<rect x="'+(x(now)-dx/2)+'" width="'+dx+'" height="131" rx="5" fill="#1a4d50"/>';
  for(const [i,name] of names.entries()){
    svg+=text(11,y(i),name,"#a8c7db")+line(i===3?x(4):26,y(i),i===3?x(6):w,y(i),"#54778e");
  }
  const buttons=[];
  for(const [i,[n,title,marks]] of gates.entries()){
    const u=x(i), color=now===i?"#89f3d1":n<=t?"#b3ccdc":"#7691a8";
    if(i===2||i===3||(!R.direct&&i===5))svg+=line(u,y(marks[0][0]),u,y(marks[1][0]),color);
    for(const [row,str] of marks){
      const v=y(row), c=i===gates.length-3&&row===names.length-1&&known(basis)?"#ffcf78":i===gates.length-1&&known(parity)?"#93d1ff":color;
      svg+='<rect x="'+(u-cw/2)+'" y="'+(v-11)+'" width="'+cw+'" height="22" rx="5" fill="#122c40" stroke="'+c+'"/>'+text(u,v,str,c);
    }
    const button=document.createElement("button");
    button.title=title+" · "+word(n);
    button.setAttribute("aria-label",button.title);
    button.setAttribute("aria-current",i===now?"step":"false");
    button.style.left=(u-dx/2)+"px";button.style.width=dx+"px";
    button.onclick=()=>jump(n);
    buttons.push(button);
  }
  host.innerHTML='<svg width="100%" height="134" aria-hidden="true">'+svg+"</svg>";
  host.append(...buttons);
}
function parityPanel(){
  const layers=blocks.find(s=>s.block===46).layers;
  parityCircuit(layers);
  const j=known(basis)?basis.value:"·", q=known(parity)?bit(parity.value,1):"·";
  $("memoryUse").textContent=known(parity)?"m1 → "+(when.value?"enable":"skip")+" Z2":
    known(basis)?"Dock j = "+j+" → M"+(R.direct?"XY"[j]+" D4":"XZ"[j]+" V4"):
    R.cultivation&&t<take.t?(t<R.sources[0].t?"P1 · awaiting acceptance":"P1 · accepted, transferring"):"Waiting for ZZ signs";
  const cells=$("registers");
  cells.replaceChildren();
  for(let i=0;i<4;i++){
    const m=i<2?parity:i===2?reads.findLast(known)||reads[0]:null, done=m&&known(m);
    const btn=document.createElement("button");
    btn.innerHTML=reg(i)+" <b>"+(done?(i<2?bit(m.value,i):m.value):"—")+"</b>";
    btn.dataset.index=i;
    btn.classList.toggle("store",m?.t===t);
    btn.classList.toggle("reading",i===1&&t===when.start);
    btn.disabled=!m;
    btn.title=m?"Go to store at "+word(m.t):"Unused";
    if(m)btn.onclick=()=>jump(m.t);
    cells.append(btn);
  }
  const eq=$("equations"), terms=[basis,parity].flatMap(d=>d.meters.map((v,i)=>t>=d.samples[i]?v:"·"));
  const row=values=>"<div>"+values.map(x=>"<span>"+x+"</span>").join("")+"</div>";
  eq.classList.toggle("direct",!!R.direct);
  eq.innerHTML=row(R.direct?["e · ZZ","f · ZZ","r · X3","d · "+(known(basis)?"XY"[j]:"?")+"4"]:["e · ZZ","f · ZZ","b · XX","r · X3","c · Z4","d · V4"])+row(terms);
  for(const [i,caption,d] of [[0,"j = e ⊕ f ⊕ signs ("+(known(basis)?basis.correction:"·")+")",basis],
      [1,R.direct?"q = r ⊕ d":"q = b ⊕ r ⊕ d ⊕ j(1 ⊕ c)",parity]]){
    const btn=document.createElement("button");
    btn.dataset.index=i;
    btn.innerHTML="<b>"+caption+"</b><strong>"+(i?q:j)+"</strong>";
    btn.classList.toggle("reading",t>=basis.start&&(i?known(basis)&&!known(parity):!known(basis)));
    btn.onclick=()=>jump(d.t);
    eq.append(btn);
  }
  const stages=$("stages");
  stages.replaceChildren();
  stages.setAttribute("aria-label","Parity control stages");
  stages.dataset.wire="RTL";
  for(const [n,caption] of [[basis.t,"Basis"],[parity.samples[1],R.direct?"Read ×2":"Read ×3"],[parity.t,"Store"]]){
    const btn=document.createElement("button");
    btn.classList.toggle("done",n<=t);
    btn.innerHTML=caption+" <b>"+word(n)+"</b>";
    btn.onclick=()=>jump(n);
    stages.append(btn);
  }
}
