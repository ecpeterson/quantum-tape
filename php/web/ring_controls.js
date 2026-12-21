// §5.3. The protected instruction delays belong to the ring clock.
// Each horizontal branch ends at the matching Tap on a local 1D line.
// The vertical lines are shift registers. Dd holds issue t−d at tick t.
const ringControls=(()=>{
  function layout(run,t,rows){
    const lines=[],stations=new Map(),taps=new Map();
    for(const row of rows){
      const {block}=row.g;
      for(const [j,b] of row.regs.entries()){
        if(b.path==="mem")stations.set(b.s,row.y+(j+.5)*block);
      }
      for(const part of row.g.parts){
        if(part.arm==null)continue;
        const b=row.regs[part.arm],line=fabric.line(b.path);
        const delay=b.s+Number(b.path==="CS.b"),source=t-delay;
        // Look up the value on this visit. Templates cache geometry only.
        const pulse=b.owner.switches.find(p=>p.line===line&&p.source===source);
        const receiver=row.regs[Math.floor(part.a/block)];
        const role=b.path==="meter"?"Read":(b.path.startsWith("CS.")?b.path.at(-1)+" ":"")+
          (b.open?"in":"out");
        taps.set(line+delay,{part,row,b,receiver,role,pulse});
      }
    }
    for(const name of ["MR","H","T","CS"]){
      const chain=run.routing[name];
      if(!chain)continue;
      const nodes=[];
      for(const [delay,history] of chain.entries()){
        const source=t-delay,tap=taps.get(name+delay);
        const value=history[source]==null?null:Number(history[source]);
        if(tap?.pulse&&Number(tap.pulse.active)!==value)throw Error("Mismatched "+name+" delay "+delay);
        const y=tap?tap.row.y+tap.part.a+.5:stations.get(delay);
        if(y==null)continue;
        const label=name+" · D"+delay+(value==null?" · empty":" · issue "+source+" · "+value)+
          (tap?" → "+tap.b.path+" "+tap.role+" · S"+tap.b.s+" · Tap "+fmt(tap.part.gate):"");
        nodes.push({name,delay,source,y,value,tap,label});
      }
      lines.push({name,nodes});
    }
    return lines;
  }
  const color=v=>v==null?"#ced5e2":v?"#007965":"#8993a9";
  const selected=(node,pick)=>pick&&node.name===pick.name&&node.source===pick.source;
  function mark(p,x,y,node,r){
    const hit=p.hotspot(p.worldX(x),p.worldY(y),r,node.label);
    hit.control=node;
  }
  // In the compressed view the local fanout can be smaller than one
  // pixel. Keep a visible lead and a contact at the actual input site.
  function leads(p,lines){
    for(const {nodes} of lines)for(const n of nodes){
      if(!n.tap)continue;
      const {part,row}=n.tap,s=part.gate,y=p.Y(n.y);
      if(y<p.top||y>p.height||s+.24<p.x0)continue;
      const end=p.X(ribbonDraw.site(s,0)),x=Math.min(end,p.width);
      const bit=n.value??0,c=color(bit);
      const size=bit?2.3:1.2;
      p.stroke(p.left,y,x,y,"#ffffffcf",size+2);
      p.stroke(p.left,y,x,y,c,size,true);
      if(end>p.width)continue;
      if(p.dy<8||p.dx<9){
        p.dot(end,y,bit?3.5:2.4,c,"white",1);
        // Follow the control to the first and last latches at bundle scale.
        const last=p.Y(n.y+row.g.block-row.g.pitch);
        if(p.dy<1.35&&last>y){
          const copies=row.g.parts.filter(a=>a.section===part.section&&a.op!=="Tap");
          const u=p.X((copies.at(-1)?.gate??s)+.24);
          p.stroke(end,y,u,last,c,size,true);
          p.dot(u,last,1.7,c);
        }
      }
      mark(p,end,y,n,5);
    }
  }
  function draw(p,lines,pick){
    const left=p.labelsWidth,width=p.left-left;
    const space=width>=130?51:width>=92?30:0;
    const pitch=(width-space)/lines.length;
    const col=i=>left+pitch*(i+.5);
    p.rect(left,p.top,width,p.height-p.top,"#f1f5fa");
    p.stroke(left,p.top,left,p.height,"#d8dfed");
    const nodes=[];
    for(const [i,line] of lines.entries()){
      const x=col(i);
      let start=p.top;
      for(const n of line.nodes){
        const y=p.Y(n.y),bit=n.value;
        if(y>=p.top&&start<=p.height){
          p.stroke(x,Math.max(p.top,start),x,Math.min(y,p.height),color(bit),bit?2.4:1.15,true);
        }
        start=y;
        if(y<p.top||y>p.height)continue;
        if(n.tap){
          const c=color(bit??0);
          p.stroke(x,y,p.left,y,"white",4);
          p.stroke(x,y,p.left,y,c,bit?2.3:1.2,true);
          if(space&&y>=p.top+5&&y<=p.height-5){
            const label=space>30?n.tap.role:n.tap.b.path==="meter"?"M":n.tap.b.open?"in":"out";
            p.rect(p.left-space+2,y-6,space-5,12,bit?"#d1f4e9":"#f1f5fa");
            p.textLabel(p.left-space/2,y,label,c,10,"center",650,space-6);
            mark(p,p.left-space/2,y,n,7);
          }
        }
        nodes.push({n,x,y,first:i===0});
      }
    }
    for(const {n,x,y} of nodes){
      const on=n.value===1,focus=selected(n,pick),large=on||n.tap||focus;
      const r=Math.min(pitch*.4,large?6.5:4.5);
      if(focus)p.dot(x,y,r+2,"white","#6141cb",1.5);
      p.dot(x,y,r,on?"#007965":"white",color(n.value),1.1);
      if(large&&r>4)p.textLabel(x,y+.4,n.value??"·",on?"white":"#69778d",9,"center",700);
      mark(p,x,y,n,r+2);
    }
    p.rect(left,0,width,p.top,"#293553");
    lines.forEach(({name},i)=>p.textLabel(col(i),p.top/2,name,"#fff",11,"center",650,pitch-2));
    if(space)p.textLabel(p.left-space/2,p.top/2,"Tap","#d1e5fa",10,"center",600);
  }
  const delays=name=>({MR:[1],H:[2,4],T:[5,7],CS:[8,9,12,13]})[name];
  function inspect(run,t,node){
    const {source,name,delay,value,tap}=node;
    if(value==null)return block(name+" · D"+delay,"<p>No instruction has arrived at this delay.</p>");
    const buttons=delays(name).map((d,i)=>{
      const label=name==="MR"?"Read":(name==="CS"?(i%2?"b ":"a "):"")+(i<delays(name).length/2?"in":"out");
      return `<button data-rb-delay="${d}" ${d===delay?'class="chosen"':""}>${label} · t ${source+d}</button>`;
    });
    const bits=run.routing[name].map(s=>s[source]);
    const jump=`<button data-rb-delay="0">Issue · t ${source}</button>`;
    const destination=tap?line("Tap at S"+tap.b.s,tap.b.path+" → "+tap.receiver.name+" f0"):"";
    return block("Instruction · "+name+" line",
      line("Issued at t "+source,xml(programView.issueLabel(run,source)))+
      line("D"+delay+" · tick "+t,value+" · "+(value?"on":"off"))+destination+
      '<div class="rb-bits" aria-label="The same issue at successive delays">'+
      bits.map((v,d)=>`<button data-rb-delay="${d}" title="D${d} · tick ${source+d}" class="v${v} ${d===delay?"now":""}">${v}</button>`).join("")+
      '</div><p>One bit advances one delay per tick. The switches steer the data through fixed gates.</p>'+
      '<div class="rb-actions">'+jump+buttons.join("")+'</div>');
  }
  return {layout,leads,draw,inspect};
})();
