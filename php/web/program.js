// §§5.2–5.3 and §6.6.1. Source gates → compiled actions → device time.
// Gate indices are stable across repeated instructions and noisy commands.
// They are debugger metadata. Only the decoded pulses drive the simulator.
const programView=(()=>{
  const schedules=new WeakMap();
  const names=["Idle","H","MR","CS","T"],delay=[0,3,1,10,6];
  const at=(r,t,s)=>{const q=mod(t-s,r.width);return r.tracks[q]?.[t-q]};
  const text=(s)=>xml(s).replaceAll('"',"&quot;");
  const label=s=>s.replace(/ (\d+)/g," q$1");
  function issueLabel(r,issue){
    if(issue<0||issue>=r.ticks)return "Drain";
    if(issue<r.width)return "Initialize";
    const id=r.issue_sources?.[issue];
    if(id!=null)return label(r.circuit[id]);
    return at(r,issue,0)?.source??"Idle";
  }
  function schedule(r){
    if(schedules.has(r))return schedules.get(r);
    let read=0;
    const gates=r.circuit.map((instruction,i)=>{
      const [op,...args]=instruction.split(" ");
      return {op,i,targets:args.map(Number),label:label(instruction),read:op==="M"?read++:null};
    });
    const events=new Map();
    if(r.tracks){
      for(const [key,id] of Object.entries(r.issue_sources??{})){
        const issue=+key,t=issue+delay[r.intended[issue]],g=gates[id];
        if(g.first==null){g.first=t;g.slot=issue%r.width}
        g.last=t;
      }
    }else{
      for(const e of r.events)events.set(e.tick,e);
      for(const [i,[start,first,last,end]] of (r.source_windows??[]).entries())
        Object.assign(gates[i],{start,first,last,end});
    }
    const order=gates.filter(g=>g.first!=null).sort((a,b)=>a.first-b.first);
    const plan={gates,order,events};
    schedules.set(r,plan);
    return plan;
  }
  // Get the first gate scheduled strictly after t. Multiple disjoint
  // layers may overlap in flight and assertions can reach different taps.
  function upper(order,t,field){
    let l=0,h=order.length;
    while(l<h){
      const k=(l+h)>>1;
      if(order[k][field]<=t)l=k+1;else h=k;
    }
    return l;
  }
  function ringState(r,t,plan){
    const slots=sequence(16).map(s=>at(r,t,s)),active=new Set(),taps=[];
    const actions=[];
    const source=issue=>r.issue_sources?.[issue];
    for(const e of slots){
      if(!e)continue;
      for(const tap of e.switches)if(tap.active){
        const name=issueLabel(r,tap.source);
        const target=tap.line===names[r.intended[tap.source]]&&source(tap.source)!=null?
          name:tap.line+" s"+e.station;
        if(!taps.includes(target))taps.push(target);
        if(source(tap.source)!=null)active.add(source(tap.source));
      }
      if(e.op==="I"||e.path==="CS.b"&&slots[10]?.path==="CS.a")continue;
      const issue=e.issue-Number(e.path==="CS.b");
      const id=source(issue),what=issueLabel(r,issue);
      const action=e.op==="MR"&&issue<r.width?"Initialize":e.op;
      if(id!=null)active.add(id);
      if(what.startsWith("Route"))actions.push("Route · "+action);
      else if(id!=null&&r.intended[issue]===r.codes[issue])
        actions.push(what.startsWith(e.op+" ")||e.op==="MR"?what:action+" for "+what);
      else actions.push(action+" q"+(e.issue%r.width));
    }
    if(source(t)!=null)active.add(source(t));
    const issued=issueLabel(r,t),code=r.codes[t];
    const sent=code==null?issued:code!==r.intended[t]?issued+" → "+names[code]:
      issued.startsWith("Route")?"Route · "+names[code]:issued;
    const next=plan.order[upper(plan.order,t,"first")];
    return {active,slots,next,rows:[
      ["Issue",sent],["Taps",taps.join(" · ")||"Off"],
      ["On data",actions.join(" · ")||"Memory shift"],
      next?["Next",next.label+" · t "+next.first]:["Readout",readout(r,t,plan)]
    ]};
  }
  function readout(r,t,plan){
    if(!r.output)return "—";
    return plan.gates.filter(g=>g.read!=null).map(g=>g.last<=t?r.output[g.read]:"·").join("");
  }
  function gridState(r,t,plan){
    const g=plan.order[upper(plan.order,t,"start")-1],e=plan.events.get(t);
    const setup=t<r.setup_ticks,active=new Set();
    if(g)active.add(g.i);
    let address;
    // The latched address stays visible during the alignment wait.
    if(!e)for(let j=t-1;j>=Math.max(0,t-2*r.slots);j--){
      const item=plan.events.get(j);
      if(item){if(item.kind==="address")address=item;break}
    }
    const schedule=gridSteps.at(r,t,g,plan.events);
    const cell=e?.cell??schedule?.route?.cell??address?.cell;
    const op=!e?address&&t<address.tick+address.duration?"Load address":"Memory shift":
      e.kind==="gate"?e.op+" · slot "+e.slots.join(", "):
      e.kind==="exchange"?"Exchange · slot "+e.slot:
      e.kind==="fixup"?"Correct · slot "+e.slot:
      e.kind==="address"?"Load address":"Memory shift";
    const phase=setup?"Initialize":!g?"Idle":schedule?
      ({fetch:"Fetch",align:"Local SWAP",apply:"Apply",undo:"Undo SWAP",return:"Return"})[schedule.step.kind]:
      t<g.first?"Fetch / align":t<=g.last?"Apply":"Restore / align";
    return {active,cell,event:e??schedule?.route??address,schedule,rows:[
      ["Source",g?.label??(setup?"Initialization":"Idle")],
      ["Phase",phase],["Cell "+(cell?"("+cell+")":"(0,0)"),op],
      g?["Gate",g.first===g.last?"t "+g.first:"t "+g.first+"–"+g.last]:
        ["Start","t "+r.setup_ticks]
    ]};
  }


  function svg(w,h,body,title){
    return `<svg xmlns="http://www.w3.org/2000/svg" role="group" aria-label="${text(title)}" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}">${body}</svg>`;
  }
  const button=(attr,title,art)=>`<g role="button" tabindex="0" ${attr} aria-label="${text(title)}"><title>${text(title)}</title>${art}</g>`;
  function ring(r,t,state){
    const X=s=>30+44*(s<8?s:15-s);
    const Y=s=>s<8?38:62;
    const loop="M30 38 H338 Q359 38 359 50 Q359 62 338 62 H30 Q9 62 9 50 Q9 38 30 38";
    let art=path(loop,"#e5eaf5",7)+path(loop,"#9facc7",1.4)+
      path("M355 47 l4 6 4 -6 M5 53 l4 -6 4 6","#65779b",1.6)+
      txt(30,12,"Input",dim,11,600)+path("M30 21 V28","#a6b3cb",1.5);
    for(const [op,i,j,y] of [["MR",1,1,12],["H",2,4,12],["T",5,7,12],["CS",8,12,105]]){
      if(op==="T"&&r.pins!==17)continue;
      const on=s=>state.slots[s]?.switches.some(a=>a.line===op&&a.active);
      const active=on(i)||on(j)||state.slots.some(e=>e?.path.startsWith(op));
      const color=active?aqua:"#a6b3cb";
      const w=active?2:1.5;
      art+=path(`M${X(i)} ${Y(i)} V${y} H${X(j)} V${Y(j)}`,color,w);
      if(op==="CS")art+=path(`M${X(i)-6} ${Y(i)} V83 H${X(j)-6} V${Y(j)}`,color,w);
      art+=box(X(j)-15,y-10,30,20,5,active?aqua:"#f0f4fb",color)+
        txt(X(j),y,op,active?white:"#44567a",12,680);
      for(const station of new Set([i,j]))if(on(station)){
        const x=X(station),cy=Y(station)+(i<8?-14:14);
        art+=dot(x,cy,3.4,aqua,white);
      }
    }
    const tracked=typeof follow!=="undefined"?follow.q:null;
    let visible=false;
    for(const [s,e] of state.slots.entries()){
      if(!e||e.path!=="mem")art+=dot(X(s),Y(s),4,white,"#afbad1");
      if(!e)continue;
      const q=e.issue%r.width,selected=q===tracked,diverted=e.path!=="mem";
      // ADV aligns the b arm with its partner one station ahead.
      const x=X(s+Number(e.path==="CS.b"));
      const y=e.path==="CS.b"?83:e.path==="CS.a"?105:diverted?12:Y(s);
      if(selected)visible=true;
      const fill=selected?purple:diverted?mint:q<r.n?"#e8f0fd":white;
      const border=selected?purple:diverted?aqua:q<r.n?"#90aee2":"#c6d0e1";
      const fg=selected?white:diverted?aqua:q<r.n?"#305590":"#666e87";
      art+=button('data-slot="'+q+'"',`q${q} · station ${s} · ${e.path}`,
        box(x-16,y-9,32,18,5,fill,border,1.15)+
        txt(x,y,"q"+q,fg,q<100?11:9,620));
    }
    const back=r.width>16?(r.width-16)+" return stations":"Return";
    art+=txt(15,103,"←  "+back,dim,11,550,"start");
    if(!visible&&tracked!=null&&r.tracks[tracked]?.[t-tracked])
      art+=txt(15,84,"q"+tracked+" returning",purple,11,650,"start");
    return svg(368,116,art,"Ring at tick "+t);
  }
  function array(r,t,state){
    const n=r.side,h=Math.min(35,99/(n-1)),w=(state.schedule?117:155)/(n-1);
    const x=i=>32+i*w,y=j=>58+((n-1)/2-j)*h;
    const route=state.event?.path??[];
    let art="";
    for(let i=0;i<n;i++){
      art+=path(`M${x(i)} ${y(0)} V${y(n-1)} M${x(0)} ${y(i)} H${x(n-1)}`,"#cdd7e8",1.2);
    }
    for(const [[a,b],i] of route.slice(1).map((p,k)=>[p,k])){
      const [u,v]=route[i];
      art+=path(`M${x(u)} ${y(v)} L${x(a)} ${y(b)}`,purple,3.2);
    }
    for(let j=0;j<n;j++)for(let i=0;i<n;i++){
      const primary=!i&&!j,remote=state.cell?.[0]===i&&state.cell[1]===j;
      const on=route.some(([a,b])=>a===i&&b===j);
      const high=primary||remote,fg=primary?ink:remote?purple:on?purple:"#b6c4db";
      const width=Math.min(43,.9*w),height=Math.min(23,.85*h);
      art+=box(x(i)-width/2,y(j)-height/2,width,height,4,high?fg:on?lilac:white,fg)+
        txt(x(i),y(j),primary?"P":i+","+j,high?white:on?purple:"#596782",11,630);
    }
    if(state.schedule)art+=gridSteps.tape(r,t,state.schedule);
    else art+=txt(233,34,"Primary",ink,12,650,"start")+txt(346,34,"(0,0)",ink,12,550,"end")+
      txt(233,58,"Remote",purple,12,650,"start")+txt(346,58,state.cell?"("+state.cell+")":"—",purple,12,550,"end")+
      txt(233,82,"Tape slot",dim,12,600,"start")+txt(346,82,t%r.slots+" / "+(r.slots-1),ink,12,550,"end");
    return svg(368,116,art,"Cell path at tick "+t);
  }


  const chunk=24;
  function score(r,t,gates,active,lanes){
    if(!gates.length)return '<p>Only the initialization runs.</p>';
    const left=lanes.at(-1)>=100?85:62;
    const X=i=>left+27+54*i,Y=q=>46+34*lanes.indexOf(q);
    const w=left+54*gates.length+8,h=32+34*lanes.length;
    let art="";
    for(const q of lanes){
      const y=Y(q);
      art+=txt(left-32,y,"q"+q,ink,12,630,"end",true)+txt(left-15,y,gates[0].i?"…":"|1⟩",dim,13,540)+
        path(`M${left} ${y} H${w-3}`,"#aab9d2",1.6);
    }
    for(const [j,g] of gates.entries()){
      const {op,targets,first,last,i,read}=g;
      const live=active.has(i),past=last<t,x=X(j),y=Y(targets[0]);
      const acting=live&&(!(r.source_steps||r.comparison_steps)||first<=t&&t<=last);
      const fg=live?purple:past?aqua:"#536589",bg=acting?purple:live?lilac:past?mint:white;
      const opText=acting?white:fg;
      const when=first==null?"":("t "+first);
      let gate=box(x-25,2,50,h-5,7,live?"#7352e815":"transparent")+
        txt(x,14,when,fg,11,620);
      if(targets.length===2){
        const b=Y(targets[1]);
        gate+=path(`M${x} ${y} V${b}`,fg,1.8);
        if(op==="SWAP"){
          for(const v of [y,b])gate+=path(`M${x-7} ${v-7} l14 14 M${x-7} ${v+7} l14 -14`,fg,2.1);
        }else{
          gate+=dot(x,y,4.7,fg)+box(x-13,b-12,26,24,6,bg,fg,1.6)+
            txt(x,b,op[1],opText,13,680);
        }
      }else{
        const value=read!=null&&last<=t?r.output[read]:null;
        const tag=op==="RESET"?"Reset":value!=null?"M "+value:op;
        const width=tag.length===1?28:45;
        gate+=box(x-width/2,y-12,width,24,6,bg,fg,1.5)+txt(x,y,tag,opText,tag.length<5?13:11,670);
      }
      const title="#"+(i+1)+" "+g.label+(when?" · "+when:"");
      art+=when?button('data-instruction="'+i+'" aria-current="'+live+'"',title,gate):gate;
    }
    return svg(w,h,art,"Source gates. Select one to visit its first scheduled operation.");
  }
  // The matched program has one remote CS. The intervals are issue times.
  // Jump to the first primitive at its station, after the propagation delay.
  function tapeSteps(run,t){
    const steps=run.comparison_steps;
    if(!steps)return "";
    const cs=steps.find(s=>s.kind==="apply"),issue=cs.start+cs.slot;
    const total=steps.at(-1).end-steps[0].start,gate=cs.end-cs.start;
    const stages=steps.map(s=>{
      const active=s.start<=t&&t<s.end,n=s.end-s.start;
      const progress=active?100*(t+1-s.start)/n:t>=s.end?100:0;
      const label=s===cs?"Apply CS":(s.start<cs.start?"Swap ":"Undo ")+s.slots.join(" ↔ ");
      return `<button class="${s.kind}" data-route-slot="${s.slot}" data-step-tick="${s.pulse}"
        aria-current="${active}" style="--progress:${progress}%"><b>${label}</b>
        <span>t ${s.start}–${s.end-1} · ${n} ticks</span></button>`;
    });
    return `<section class="journey" id="compareRoute" aria-label="Tape routing for CS">
      <div class="journeyHead"><b>CS q0 q5 · ${fmt(total)} issue ticks</b>
        <span>${fmt(total-gate)} routing + ${gate} gate</span><small>Select a stage to jump to its first operation</small></div>
      <div class="journeySteps">${stages.join("")}</div>
      <div class="journeyDetail"><span>Each SWAP takes 3 CNOTs, each H, CS, CS, H. Each primitive takes one ${run.width}-tick lap.
        At t ${cs.pulse}, the ring slot labeled q1 carries q5 into CS with q0.</span>
        <div><button data-route-slot="${cs.slot}" data-step-tick="${issue}" data-encoding>See CS instruction · t ${issue}</button></div></div>
      </section>`;
  }
  let page=0,previous,bellHelp=false;
  function draw(run,tick,mode,manual){
    const host=$("program");
    if(!host)return;
    host.hidden=!run?.circuit||!(mode==="system"||mode==="grid");
    if(host.hidden)return;
    const plan=schedule(run),ringMode=mode==="system";
    const state=ringMode?ringState(run,tick,plan):gridState(run,tick,plan);
    if(run.comparison_steps?.some(s=>s.start<=tick&&tick<s.end))
      state.active.add(plan.gates.find(g=>g.op==="CS").i);
    const {gates}=plan,index=[...state.active][0]??state.next?.i;
    const count=Math.max(1,Math.ceil(gates.length/chunk));
    if(manual!=null)page=manual;
    else if(previous!==run||index!=null)page=Math.floor((index??0)/chunk);
    previous=run;
    const shown=gates.slice(page*chunk,(page+1)*chunk);
    const lanes=[...new Set(shown.flatMap(g=>g.targets))].sort((a,b)=>a-b);
    const size=(lanes.length&&lanes.length<run.n?lanes.length+" of ":"")+run.n;
    const pager=count>1?`<button data-page="${page-1}" ${!page?"disabled":""}>←</button> ${page+1} / ${count}
      <button data-page="${page+1}" ${page+1===count?"disabled":""}>→</button>`:"";
    const title=ringMode?"Ring · "+run.width+" slots":run.side+" × "+run.side+" cells";
    const old=host.querySelector?.(".programScore");
    const top=old?.scrollTop??0,left=old?.scrollLeft??0;
    const offset=host.querySelector?.(".journeySteps")?.scrollLeft??0;
    const content=`<div class="programMap"><h3>${title}</h3>${ringMode?ring(run,tick,state):array(run,tick,state)}</div>
      <div class="programInput"><div class="programHead">
        <h3>Logical circuit · ${size} qubit${run.n===1?"":"s"}</h3>
        <span>${pager||(gates.length?"Select a gate to jump":"")}</span></div>
        <div class="programScore">${score(run,tick,shown,state.active,lanes)}</div></div>
      <div class="programNow"><h3>Tick ${tick}</h3>
        ${state.rows.map(([k,v])=>`<div><span>${text(k)}</span><strong>${text(v)}</strong></div>`).join("")}</div>`;
    host.innerHTML=content+(ringMode?tapeSteps(run,tick):gridSteps.panel(run,tick,state,plan,bellHelp));
    if(!ringMode||run.comparison_steps){
      const stages=host.querySelector?.(".journeySteps");
      if(stages){
        stages.scrollLeft=offset;
        const stage=stages.querySelector('[aria-current="true"]');
        if(stage&&stages.scrollWidth>stages.clientWidth){
          const {left,right}=stage.getBoundingClientRect(),view=stages.getBoundingClientRect();
          if(left<view.left||right>view.right)stages.scrollLeft+=(left+right-view.left-view.right)/2;
        }
      }
    }
    const strip=host.querySelector?.(".programScore");
    if(strip){
      strip.scrollLeft=left;strip.scrollTop=top;
      const gate=strip.querySelector?.('[aria-current="true"]');
      if(gate){
        const a=strip.getBoundingClientRect(),b=gate.getBoundingClientRect();
        if(b.left<a.left||b.right>a.right)strip.scrollLeft+=(b.left+b.right-a.left-a.right)/2;
        if(b.top<a.top||b.bottom>a.bottom)strip.scrollTop+=b.top-a.top;
      }
    }
    host.onclick=e=>{
      const target=e.target.closest("[data-instruction],[data-slot],[data-page],[data-step-tick],[data-bell-help]");
      if(!target)return;
      const {instruction,slot,page,stepTick,dir,hop,bellHelp:toggle}=target.dataset;
      if(toggle!=null){
        if(typeof pause!=="undefined")pause();
        bellHelp=!bellHelp;
        draw(run,tick,mode);
        host.querySelector?.("[data-bell-help]")?.focus({preventScroll:true});
        return;
      }
      if(stepTick!=null){
        if(target.dataset.encoding!=null)$("instructionEncoding").open=true;
        if(target.dataset.routeSlot!=null)return switchSlot(+target.dataset.routeSlot,+stepTick);
        seek(+stepTick);
        if(dir&&run.physical)gridPhysical.report(dir,+hop,0);
        return;
      }
      if(page!=null)return draw(run,tick,mode,+page);
      if(slot!=null)return switchSlot(+slot,tick);
      const gate=gates[+instruction];
      if(ringMode)switchSlot(gate.slot,gate.first);else seek(gate.first);
    };
    host.onkeydown=e=>{
      if(!["Enter"," "].includes(e.key)||!e.target.closest("g[role=button]"))return;
      e.preventDefault();e.stopPropagation();host.onclick(e);
    };
  }
  return {draw,issueLabel,schedule};
})();
