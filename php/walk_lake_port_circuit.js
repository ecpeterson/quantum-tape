// A seekable circuit for the logical operations at the forward port. W0,
// W6 and W5 are consecutive on the path, even when their banks wrap.
// Readouts end quantum wires. They do not imply a decoded sign is ready.
const portCircuit=(()=>{
  const face=$("portCircuit"), path=["F0","W0","W6","W5","D5"];
  let seek,stops=[];
  face.tabIndex=0;
  face.title="Select a gate to seek to it. Left and right step between operations. "+
    "During handoff each column is one stage. The tick counts give its actual duration.";
  face.onclick=e=>go(seek(e.offsetX,e.offsetY),1);
  face.onkeydown=e=>{
    if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;
    e.preventDefault();
    e.stopPropagation();
    const i=e.key==="Home"?0:e.key==="End"?stops.length-1:
      e.key==="ArrowRight"?find(stops,t+1):find(stops,t)-1;
    go(stops[clamp(i,0,stops.length-1)],1);
  };

  function interval(p){
    const H=p?p.guard-p.split:2*(deadline()+1);
    const end=p&&R.life.find(a=>a.slot==="W5"&&a.birth===p.birth)?.end;
    // The concurrent consumer can continue for many more rounds. Keep
    // the Bell path on screen through its four readouts and settling time.
    if(end!=null&&t>=p.birth&&t<end+H){
      const start=p.birth,stop=end+H;
      // The first local pair can share a layer with the consumer. The
      // W5–D5 merge has its own 1-pitch duration and variable approach.
      const stages=[
        [start,"Prepare"],[start+H,"Local pair"],[start+2*H,"Local guard"],
        [start+3*H,"Align"],[p.join,"Port XX"],[p.split,"Split guard"],
        [p.guard,"Project"],[p.guard+H,"Split guard"],[p.guard+2*H,"Hold"],
        [end-H,"Readout"],[end,"Settle"]
      ].filter(([n],i,a)=>n<(a[i+1]?.[0]??stop));
      return {start,stop,end,H,stages};
    }
    // Otherwise show a few operations inside the current instruction.
    // Don't preview a later conditional instruction or a future attempt.
    const block=blocks[instruction];
    const a=t>=R.terminal?R.terminal:Math.max(block.start,end!=null&&t>=end+H?end+H:0);
    const start=a+Math.floor((t-a)/(4*H))*4*H;
    const stop=Math.min(start+4*H,t>=R.terminal?R.stop+1:Math.max(t+1,block.stop));
    return {start,stop,H};
  }
  // Display the actual B controller intervals. Each column gets enough
  // room for a 16-round station visit, even beside a long alignment wait.
  function fixedCircuit(){
    const [c,w,h]=canvas("portCircuit");
    const a=pipeline.current(),spans=a.spans;
    const near=Math.max(0,spans.findLastIndex(s=>s.start<=t));
    const left=34,right=w-6,top=41;
    const count=Math.min(spans.length,Math.max(5,Math.floor((right-left)/32)));
    const first=clamp(near-Math.floor(count/2),0,spans.length-count);
    const panel=spans.slice(first,first+count);
    const tick=[...panel.map(s=>s.start),panel.at(-1).stop],start=tick[0],stop=tick.at(-1);
    const dx=(right-left)/count;
    function x(n){
      const k=clamp(find(tick,n+1)-1,0,count-1);
      return left+dx*(k+clamp((n-tick[k])/(tick[k+1]-tick[k]),0,1));
    }
    const wires=a.h?["F0","D4","D3","D2","V2"]:["F0","W0","W6","W5","D4","D3","D2"];
    const dy=(h-top-4)/wires.length,y=q=>top+(wires.indexOf(q)+.5)*dy;
    const now=x(t+(pass-1)/3),marks=[],notes=[];
    const caption=a.h?"Local H · D2":"F0 → D4 · "+a.op;
    const s=spans[near];
    const tag=t>=R.terminal?"Drain":s.stage.replace("H_","").replace("_"," ");
    box(c,0,0,w,h,0,"#0c2133");
    text(c,caption,9,14,fg,12,"left",650);
    text(c,tag+" · "+word(t),w-9,14,mint,12,"right",600);
    text(c,"Δt",16,31,dim,10);
    for(const [j,v] of panel.entries()){
      const hot=running(v),col=v.stage==="BELL"?base[1]:v.stage==="H_LAUNCH"?"#aadc72":hot?fg:dim;
      const pos=left+j*dx;
      if(hot)box(c,pos,top,dx,h-top-4,2,"#21465a");
      line(c,pos,top,pos,h-4,"#365368");
      text(c,String(v.stop-v.start),pos+dx/2,31,col,11,"center",hot?700:500);
    }
    line(c,right,top,right,h-4,"#365368");
    function running(v){return v.start<=t&&t<v.stop}
    for(const q of wires)text(c,q,15,y(q),groupColor(q),12,"center",670);
    function groupColor(q){return "FW".includes(q[0])?purple:mint}
    function chip(u,v,label,col,n,on){
      const half=Math.min(12,dx*.4),r=Math.min(9,dy*.38);
      box(c,u-half,v-r,2*half,2*r,3,on?col:"#10283c",col,1);
      text(c,label,u,v,on?"#0c2133":col,11,"center",700);
      marks.push({u,v,tick:n});
    }
    for(const q of R.life){
      if(!wires.includes(q.slot)||q.birth>=stop||q.end!=null&&q.end<=start)continue;
      const v=y(q.slot),lo=x(q.birth),hi=x(q.end??stop),col=groupColor(q.slot);
      line(c,lo,v,hi,v,col+"8a",1.6);
      if(now>lo)line(c,lo,v,Math.min(hi,now),v,col,2);
    }
    for(const l of R.attempts){
      if(l.start>=stop||l.stop<=start)continue;
      const u=x(l.start),width=x(l.stop)-u;
      const col=t<l.stop?purple:l.accepted?tState:rose;
      box(c,u,y("F0")-6,width,12,2,col+"77",col);
      if(width>=28)text(c,"T?",u+width/2,y("F0"),fg,10);
      notes.push("Cultivation at "+word(l.start));
    }
    // Put each event inside the column that issues it. Old reads
    // and new preparations can be separated by just one clock edge.
    for(const [j,v] of panel.entries()){
      const u=left+(j+.5)*dx;
      for(const q of R.life){
        if(!wires.includes(q.slot))continue;
        if(v.start===q.birth&&q.prep)chip(u,y(q.slot),q.prep==="Z"?"0":"+",groupColor(q.slot),v.start,t>=v.start);
        if(v.stop===q.end&&q.read&&q.read!=="Y"){
          const hide=!a.h&&q.slot==="D4"&&v.stage==="READ"&&t<a.basis.t;
          chip(u,y(q.slot),"M"+(hide?"?":q.read),rose,v.stop-1,t>=v.stop-1);
        }
      }
      if(v.stage==="H_LAUNCH"){
        const q=v.leg===1?"V2":"D3";
        chip(u,y(q),"Y+","#aadc72",v.start,running(v));
        notes.push(q+" launch at "+word(v.start));
      }
      if(v.stage==="MY")chip(u,y("D4"),t<a.basis.t?"M?":"MY",rose,v.start,running(v));
      for(const joint of R.contacts.filter(item=>item.start===v.start)){
        const lo=y(siteName(joint.a)),hi=y(siteName(joint.b)),col=base[joint.axis];
        line(c,u,lo,u,hi,col,running(v)?3:1.5);
        for(const z of [lo,hi])dot(c,u,z,3,col);
        chip(u,(lo+hi)/2,joint.axis?"XX":"ZZ",col,v.start,running(v));
        notes.push(jointName(joint)+" at "+word(v.start));
      }
    }
    line(c,now,top,now,h-5,"#ffffff95",1.1);
    dot(c,now,top,3,fg);
    face.setAttribute("aria-label",[caption,tag,"Tick "+word(t),...notes].join(". "));
    stops=unique([...R.pipeline.stages.map(v=>v.start),R.terminal,R.stop,...R.attempts.flatMap(v=>[v.start,v.stop])]);
    seek=(u,v)=>{
      const mark=marks.find(m=>Math.abs(u-m.u)<13&&Math.abs(v-m.v)<9);
      const k=clamp((u-left)/dx,0,count-.00001),entry=panel[Math.floor(k)];
      return mark?.tick??entry.start+Math.floor((k%1)*(entry.stop-entry.start));
    };
  }
  function render({p}){
    if(R.pipeline)return fixedCircuit();
    const {start,stop,H,end,stages}=interval(p);
    const bell=!!stages;
    const contacts=R.contacts.filter(a=>a.start<stop&&a.stop>start);
    const wires=new Set(bell?path:[]);
    const sources=R.sources.filter(a=>a.t>=start&&a.t<stop);
    for(const {a,b} of contacts){wires.add(siteName(a));wires.add(siteName(b))}
    for(const a of sources)wires.add(siteName(a.i));
    for(const a of R.life)if((a.prep&&a.birth>=start&&a.birth<stop)||
        (a.read&&a.end>start&&a.end<=stop))wires.add(a.slot);
    const [c,w,h]=canvas("portCircuit");
    const compact=w<525, size=clamp(w/40,11,15);
    const left=compact?44:65,right=w-(compact?18:27);
    // An unexpanded port merge is often only one pixel wide. Use equal
    // stage widths in the Bell circuit and the same inverse for seeking.
    const ticks=bell?[...stages.map(a=>a[0]),stop]:[start,stop];
    const step=(right-left)/(ticks.length-1);
    const index=n=>clamp(find(ticks,Math.floor(n)+1)-1,0,ticks.length-2);
    const x=n=>{
      const i=index(n);
      return left+step*(i+(n-ticks[i])/(ticks[i+1]-ticks[i]));
    };
    const at=x(t+(pass-1)/3);
    const top=bell?42:29,dy=Math.min(34,(h-top-6)/Math.max(1,wires.size));
    const gap=(h-top-6-dy*wires.size)/2;
    const lanes=[...wires],y=q=>top+gap+dy*(lanes.indexOf(q)+.5);
    const rad=Math.min(size*.71,dy*.41), half=rad+size*.43;
    const tint=q=>q[0]==="F"||q[0]==="W"?purple:mint;
    const marks=[],notes=[];
    const textSize=Math.min(size,dy*.65);
    const k=index(t);
    const phase=bell?stages[k][1]:t>=R.terminal?"Drain":"";
    const title="Logical circuit"+(bell?" · F0 → D5":"");
    box(c,0,0,w,h,0,"#0c2133");
    text(c,w<345?"Logical circuit":title,10,14,fg,size,"left",650);
    text(c,(phase?phase+"  ·  ":"")+word(t),w-10,14,mint,size,"right",600);
    const cell=bell?ticks[k]:start+Math.floor((t-start)/H)*H;
    const next=bell?ticks[k+1]:Math.min(stop,cell+H);
    box(c,x(cell),top,x(next)-x(cell),h-top-4,3,"#21465a");
    if(bell){
      text(c,"ticks",left*.46,31,dim,10);
      stages.forEach(([n],i)=>{
        const port=n===p.join;
        const span=ticks[i+1]-n;
        if(port)box(c,x(n),top,step,h-top-4,3,base[1]+"1e");
        line(c,x(n),top,x(n),h-4,port?base[1]:"#365368");
        text(c,String(span),x(n)+step/2,31,port?base[1]:i===k?fg:dim,
          Math.min(11,step/(String(span).length*.66)), "center",port||i===k?700:500);
      });
      notes.push("Port XX lasts "+tickCount(p.split-p.join)+" then "+tickCount(H)+" of split guard");
    }else for(let n=start;n<stop;n+=H)line(c,x(n),top,x(n),h-4,"#365368");
    line(c,right,top,right,h-4,"#365368");
    if(bell&&wires.size>path.length){
      const cut=y("D5")+dy/2;
      line(c,6,cut,w-6,cut,"#527287",.8);
    }
    // The cursor runs continuously across the gates, independent of
    // whether a decoder bank happens to hop at the same comparison.
    line(c,at,top-2,at,h-4,fg,1.4);
    dot(c,at,top,3,fg);
    if(!wires.size){
      box(c,w/2-8*size,h/2-size,16*size,2*size,4,"#0c2133");
      text(c,t>=R.terminal?"Walking stopped":"Walking memory",w/2,h/2,dim,size);
    }
    const chip=(u,v,s,col,tick,on)=>{
      const fill=on?col:"#0e2739";
      const ink=on?"#0d2536":col;
      box(c,u-half,v-rad,2*half,2*rad,3,fill,col,1);
      text(c,s,u,v,ink,textSize,"center",700);
      marks.push({u,v,tick});
    };
    for(const q of wires)text(c,q,left*.33,y(q),tint(q),size,"center",680);
    for(const [i,a] of R.life.entries()){
      if(!wires.has(a.slot)||a.birth>=stop||endOf(a)<=start)continue;
      const q=a.slot,v=y(q),col=tint(q),l=Math.max(start,a.birth),r=Math.min(stop,endOf(a));
      line(c,x(l),v,x(r),v,col+"79",1.4);
      if(t>=l)line(c,x(l),v,Math.min(at,x(r)),v,col,2);
      const source=sources.find(s=>s.i===i);
      const input=bell&&q==="F0"?"T":source?.kind||(a.birth>=start&&a.prep?(a.prep==="Z"?"0":"+"):null);
      if(input){
        chip(x(l),v,"|"+input+"⟩",isTState(input)?tState:col,source?l-source.rounds:l,l<=t);
        notes.push(q+" input "+input);
      }
      if(a.read&&a.end<=stop){
        // A controller can select the basis after an earlier measurement.
        // Hide adaptive choices until that read operation has begun.
        const pending=R.decisions.some(d=>
          d.kind==="MR"&&d.old===i&&d.when!=null&&t<d.start||
          d.kind==="BASIS"&&q===(R.direct?"D4":"V4")&&t<d.t&&d.t===a.end-H);
        const label="M"+(pending?"?":a.read);
        // The fresh lifetime may start just a Y readout later on the
        // same wire. Put the two symbols on opposite sides of the cut.
        const fresh=R.life.find(b=>b.slot===q&&b.birth>=a.end&&b.birth<stop);
        const u=fresh?Math.min(x(a.end),x(fresh.birth)-2*half-3):x(a.end);
        chip(u,v,label,rose,a.end-1,t>=a.end-1);
        notes.push(label+" "+q+" at "+word(a.end-1));
      }
    }
    for(const {a,b,start:n,stop:m,axis} of contacts){
      const u=(x(Math.max(n,start))+x(Math.min(m,stop)))/2;
      const v=y(siteName(a)),z=y(siteName(b)),col=base[axis];
      const open=n<=t&&t<m,label=axis?"XX":"ZZ";
      line(c,u,v,u,z,col,open?2.6:1.7);
      for(const row of [v,z]){
        line(c,x(Math.max(n,start)),row,x(Math.min(m,stop)),row,col+(open?"86":"38"),rad*.9);
        dot(c,u,row,open?4:3,col);
      }
      chip(u,(v+z)/2,label,col,n,open);
      notes.push(label+" "+siteName(a)+"–"+siteName(b)+" at "+word(n));
    }
    if(bell&&t>=end){
      chip(x(stop),y("D5"),"|T⟩",tState,end,true);
      notes.push("D5 carries T up to frame");
    }
    face.setAttribute("aria-label",[title,phase,"Tick "+word(t),...notes].filter(Boolean).join(". "));
    stops=unique([...ticks.slice(0,-1),stop-1,...marks.map(m=>m.tick),...contacts.map(a=>a.stop)]);
    seek=(u,v)=>{
      const hit=marks.find(m=>Math.abs(m.u-u)<=half+3&&Math.abs(m.v-v)<=rad+2);
      const j=(u-left)/step,i=clamp(Math.floor(j),0,ticks.length-2);
      const n=ticks[i]+Math.floor((j-i)*(ticks[i+1]-ticks[i]));
      return hit?.tick??clamp(n,start,stop-1);
    };
  }
  return {render};
})();
