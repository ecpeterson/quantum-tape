// §§6.1–6.5. One bit of the two-bit word on each shared wire.
// The sampled execution supplies the gate values, including internal XORs.
// The drawing also carries the ideal values to distinguish a changed report
// from a changed correction when an even number of errors cancel.
const gridFeedback=(()=>{
  function circuit(run,event){
    const {tick,slot}=event,due=tick+run.slots;
    const reads=run.physical[tick].filter(g=>g.kind==="measure");
    const fixes=run.physical[due].filter(g=>g.kind==="fix");
    const side=run.side;
    const routes=[];
    for(const dir of ["primary","remote"])for(const axis of [0,1]){
      const word=event.feedback[dir],bit=w=>(w>>axis)&1;
      const basis=axis?"XX":"ZZ",op=axis?"Z":"X",cell=dir==="primary"?[0,0]:event.cell;
      const fix=fixes.find(g=>g.dir===dir),target="F"+(fixes.indexOf(fix)+1);
      const nodes=new Map();
      function add(node){
        nodes.set(node.key,node);
        for(const input of node.inputs??[])input.next=node.key;
        return node;
      }
      const reports=event["to_"+dir].map((m,hop)=>{
        const [x,y]=m.cell;
        const group=reads.find(g=>g.dir===dir&&g.hop===hop);
        const {ideal,decoded}=group.regs[1-axis].meter;
        const id="M"+(reads.indexOf(group)+1),bus=x===0&&event.cell[1]?"R"+y:"C"+x;
        if(decoded!==m[basis.toLowerCase()])throw Error("Inconsistent Bell report "+id);
        return {group,id,bus,cell:m.cell,hop,ideal,value:decoded};
      });
      function tree(layers,edge){
        let prev;
        const rows=layers.map((layer,d)=>{
          const next=layer.map((w,i)=>{
            const key=d?edge+d+"."+i:edge+i;
            const inputs=d?prev.slice(2*i,2*i+2):reports.filter(r=>r.bus===key);
            const value=bit(w),reduce=(a,b)=>d?a^b:a|b;
            if(value!==inputs.reduce((a,b)=>reduce(a,b.value),0))throw Error("Bad bus or XOR at "+key);
            const ideal=inputs.reduce((a,b)=>reduce(a,b.ideal),0);
            const label=d?(edge==="R"?"East":"North")+" XOR "+d:key+" wired OR";
            return add({key,label,value,ideal,inputs,edge,i,d,
              sources:d?inputs.flatMap(n=>n.sources):inputs});
          });
          prev=next;
          return next;
        });
        return rows;
      }
      const columns=tree(word.columns,"C"),rows=tree(word.rows,"R");
      const roots=[columns.at(-1)[0],rows.at(-1)[0]];
      const value=bit(word.word),ideal=event[dir+"_ideal"][axis];
      if((roots[0].value^roots[1].value)!==value||value!==fix.bits[axis]||
         (roots[0].ideal^roots[1].ideal)!==ideal)throw Error("Inconsistent grid correction");
      add({key:"final",label:"Final XOR",value,ideal,inputs:roots,sources:reports,next:"return"});
      const tail=[["return","Return broadcast"],["tap",target+" tap"]];
      if(run.levels)tail.push(["fan",run.broadcast?"Local broadcast":"Local copies"]);
      tail.push(["pulse",op+" gate"]);
      tail.forEach(([key,label],j)=>add({key,label,value,ideal,next:tail[j+1]?.[0]}));
      routes.push({dir,axis,cell,basis,op,tick,due,slot,side,fix,target,reports,
        nodes,columns,rows,value,ideal});
    }
    return {event,side,slots:run.slots,routes};
  }
  function trace(net,focus){
    const route=net.routes.find(a=>a.axis===focus.axis&&a.dir===focus.dir);
    const {nodes,reports}=route;
    const source=reports[focus.hop]??reports[0];
    const path=focus.empty?[]:[
      {key:"read",label:source.id+" meter",value:source.value},
      {key:"decoded",label:source.id+" decoded",value:source.value}
    ];
    for(let node=nodes.get(focus.empty??source.bus);node;node=nodes.get(node.next))path.push(node);
    const index=Math.max(0,path.findIndex(n=>n.key===focus.step));
    const node=path[index];
    return {route,source,path,index,node,prev:path[index-1],next:path[index+1]};
  }
  // Select the input branch containing the current report if possible.
  // A bus with no writers is a valid zero input and can be traced too.
  function choose(net,focus,key){
    const {route,source}=trace(net,focus);
    const target=route.nodes.get(key);
    const out={...focus,step:key};
    if(target?.sources){
      const report=target.sources.includes(source)?source:target.sources[0];
      if(report){out.hop=report.hop;delete out.empty}
      else out.empty=key;
    }
    return out;
  }
  function describe(t){
    const {node:n,route:r,source:s}=t;
    const word=n.value,cell="("+r.cell+")",axis=r.op;
    switch(n.key){
      case "read":return s.id+" at ("+s.cell+") measures "+r.basis+" at tick "+r.tick+".";
      case "decoded":return s.id+" reports "+s.value+" on "+s.bus+(s.ideal===s.value?".":" instead of "+s.ideal+".");
      case "return":return "Slot "+r.slot+" returns at tick "+r.due+". Only "+cell+" accepts this "+axis+" bit.";
      case "tap":return r.target+" in "+cell+" reads "+word+" into flag f0.";
      case "fan":return "The local controls copy "+word+" to the other flags in the block.";
      case "pulse":return "The "+axis+" gate on "+r.fix.regs[0].name+" d0 is "+(word?"enabled.":"disabled.");
    }
    const xor=n.d||n.key==="final";
    const values=xor?n.inputs.map(a=>a.value):sequence(r.side).map(i=>
      n.inputs.find(a=>a.cell[n.edge==="C"?1:0]===i)?.value??0);
    if(xor&&values.length===1)values.push("0 (pad)");
    if(!n.inputs.length)return n.key+" has no active writer and reads 0.";
    return n.label+" · "+values.join(xor?" ⊕ ":" ∨ ")+" = "+word+
      (n.ideal===word?"":"   (ideal "+n.ideal+")");
  }

  const color=v=>v?"#007b69":"#8291aa";
  const words=(x,y,s,a="middle",c=dim)=>txt(x,y,s,c,11,640,a);
  // The same directed edge can appear here and on the ribbon canvas.
  // Color the edge by its source, so two changed inputs can arrive at
  // an XOR without also highlighting the unchanged output.
  function highlights(run,tick){
    const tracking=!!run&&typeof faultTrail!=="undefined"&&faultTrail.tracking(run,tick);
    const affected=(route,key)=>tracking&&faultTrail.affected(run,tick,route,key);
    return {tracking,affected,amber:"#c44a0d",halo:"#ffcb5ee0"};
  }
  function diagram(t,run,tick){
    const {route:r,source,node}=t;
    const {tracking,affected,amber,halo}=highlights(run,tick);
    const changed=key=>affected(r,key);
    const n=r.side,h=Math.max(23,76/n),gap=19;
    const H=60+2*n*h+gap,mid=(H+26)/2;
    const tracked=new Set(tracking?[]:t.path.map(a=>a.key));
    const active=key=>node.key===key;
    const outline=key=>changed(key)?amber:tracking?"#a7b4c9":purple;
    const fill=key=>changed(key)?(active(key)?amber:"#ffebcc"):
      tracking?white:active(key)?purple:lilac;
    const selected=key=>active(key)&&(!tracking||changed(key));
    const number=v=>v?"#007966":"#62708d";
    const part=(id,title,body,kind="node")=>{
      const current=kind==="report"?id===source.hop&&(active("read")||active("decoded")):active(id);
      const key=kind==="report"?r.reports[id].id:id;
      const mark=changed(key)?' data-affected="true"':"";
      return `<g role="button" tabindex="0" aria-label="${xml(title)}" aria-current="${current}" data-fb-${kind}="${id}"${mark}><title>${xml(title)}</title>${body}</g>`;
    };
    const wire=(d,v,key,mark=tracked.has(key))=>key&&changed(key)?
      path(d,halo,6.2)+path(d,amber,2,"4 3"):
      (mark&&!tracking?path(d,"#dfd5ff",6.2):"")+path(d,color(v),v?2:1.6,"4 3");
    function gate(a,x,y,label){
      const hot=tracked.has(a.key)||changed(a.key),current=selected(a.key),bad=a.value!==a.ideal;
      const edge=hot?outline(a.key):bad?orange:"#c9d2e2";
      let result=box(x-20,y-10,40,20,6,hot?fill(a.key):white,edge,current||changed(a.key)?2:1)+
        txt(x-8,y,label,current?white:ink,label==="OR"?10:16,640)+
        txt(x+10,y,a.value,current?white:number(a.value),13,720);
      if(bad)result+=dot(x+19,y-8,3.4,orange,white,1);
      return part(a.key,a.label+" = "+a.value+(bad?" (ideal "+a.ideal+")":""),result);
    }
    let art=box(0,0,960,H,0,"#f9fbff")+
      box(0,0,278,H,0,"#f1f5fb")+box(612,0,348,H,0,"#f3f7fb")+
      words(14,18,r.basis+" reports · t "+r.tick,"start")+
      words(208,18,"Shared wires")+
      words(399,18,"Parity · "+(r.rows.length-1)+" layers")+
      words(568,18,"Combine")+words(663,18,"Return")+
      words(776,18,"Cell taps · t "+r.due)+words(908,18,r.target+" · "+r.op+" gates");
    // Each source line is a real row/column with one tap per cell.
    // The active leg of a legal path has at most one writer on each bus.
    function tree(layers,offset,label){
      const y0=43+offset;
      let art=path("M14 "+(y0-8)+" H523","#dce3ee",1);
      const X=d=>244+(d?235-(layers.length-1-d)*82:0);
      let prev=[];
      for(let d=0;d<layers.length;d++){
        const x=X(d),ys=[];
        for(const [i,a] of layers[d].entries()){
          const picked=tracked.has(a.key);
          if(!d){
            const y=y0+(i+.5)*h,s=a.sources[0];
            ys.push(y);
            const linked=s&&changed(s.id),hot=picked&&!!s;
            const current=(hot||linked)&&s===source&&(active("read")||active("decoded"));
            const cell=s?s.id+"  ("+s.cell+")":"idle";
            const input=s?cell+"   "+s.value:cell;
            const bg=linked?(current?amber:"#ffebcc"):current?purple:hot?lilac:s?white:"#f6f8fc";
            let entry=box(11,y-10,92,20,5,bg,
              linked?amber:hot?purple:s?"#d1dcea":"#e4eaf3",linked?2:1)+
              txt(57,y,input,current?white:s?ink:"#8290a7",11,640);
            if(s&&s.ideal!==s.value)entry+=dot(101,y-8,3.8,orange,white,1);
            art+=s?part(s.hop,s.id+" · "+r.basis+" at ("+s.cell+")",entry,"report"):entry;
            art+=words(125,y,a.key,"middle",linked?amber:picked?purple:dim);
            const writer=s?.cell[a.edge==="C"?1:0];
            const tap=j=>147+j*(57/(n-1));
            art+=wire("M141 "+y+" H224",a.value,s?.id,picked);
            for(let j=0;j<n;j++){
              const u=tap(j),on=j===writer;
              art+=dot(u,y,on?4.6:2.55,on?color(a.value):white,on?"#24355b":"#a2b0c5",1);
            }
          }else{
            const u=prev[2*i],v=prev[2*i+1];
            const y=v==null?u:(u+v)/2;
            ys.push(y);
            for(const [j,b] of a.inputs.entries()){
              const bx=X(d-1)+20,by=j?v:u,ex=x-20,ey=y+5*(j?1:-1);
              art+=wire(`M${bx} ${by} H${(bx+ex)/2} V${ey} H${ex}`,b.value,b.key);
            }
            if(v==null)art+=words(x-31,y+6,"0")+wire(`M${x-26} ${y+5} h6`,0);
          }
          art+=gate(a,x,ys.at(-1),d?"⊕":"OR");
        }
        prev=ys;
      }
      const root=layers.at(-1)[0],cy=prev[0];
      art+=words(478,cy-18,label)+wire(`M499 ${cy} H522 V${mid+(offset?5:-5)} H546`,root.value,root.key);
      return art;
    }
    art+=tree(r.columns,0,"North")+tree(r.rows,n*h+gap,"East");
    const final=r.nodes.get("final"),v=final.value;
    art+=gate(final,566,mid,"⊕");
    art+=wire(`M586 ${mid} H716`,v,"final");
    const addr="("+r.cell+")",pitch=Math.min(28,96/(n-1));
    const X=i=>772+(i-(n-1)/2)*pitch,Y=i=>mid+((n-1)/2-i)*pitch;
    const [tx,ty]=r.cell;
    let fan=box(620,mid-11,67,22,6,fill("return"),outline("return"))+
      txt(653,mid,"+"+(r.due-r.tick)+" ticks",selected("return")?white:tracking?ink:purple,12,650)+
      words(653,mid+24,"slot "+r.slot);
    fan+=wire(`M708 ${Y(0)} V${Y(n-1)}`,v,"return");
    for(let j=0;j<n;j++){
      const y=Y(j);
      fan+=wire(`M708 ${y} H${X(n-1)}`,v,"return",j===ty)+dot(708,y,2.9,color(v));
      for(let i=0;i<n;i++){
        if(i!==tx||j!==ty)fan+=dot(X(i),y,3.6,white,"#91a1ba",1.3);
      }
    }
    art+=part("return","Broadcast "+v+" to all cells, with the tap enabled at "+addr,fan);
    const y=Y(ty),x=X(tx);
    art+=wire(`M${x} ${y} v-10 H839 V${mid} H856`,v,"tap")+
      part("tap","Read "+v+" at "+addr,dot(x,y,8.5,fill("tap"),outline("tap"),2)+
        txt(x,y,v,selected("tap")?white:number(v),11,680)+
        txt(773,Y(0)+24,addr+" open",tracking?dim:purple,12,640));
    const local=r.nodes.has("fan");
    if(local)art+=part("fan",r.nodes.get("fan").label,
      box(856,mid-12,41,24,5,fill("fan"),outline("fan"))+
      txt(876,mid,"f0="+v,selected("fan")?white:number(v),12,680));
    art+=wire(`M${local?897:856} ${mid} H916`,v,local?"fan":"tap");
    art+=part("pulse",r.op+(v?" enabled":" disabled"),
      box(916,mid-13,27,26,6,changed("pulse")?amber:selected("pulse")?purple:v?color(v):"#dce2ec",
        selected("pulse")||changed("pulse")?outline("pulse"):color(v))+
      txt(929.5,mid,r.op,v||selected("pulse")||changed("pulse")?white:dim,14,700)+
      txt(904,mid+30,v?"Enabled":"Skipped",number(v),12,620));
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 ${H}" width="100%" role="group" aria-label="${r.basis} to ${r.op} correction at the ${r.dir} cell">${art}</svg>`;
  }
  return {circuit,trace,choose,diagram,describe,highlights};
})();
