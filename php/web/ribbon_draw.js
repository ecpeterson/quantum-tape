// Fig. 7 drawn with travel to the right. Each station has an even row
// (gate sites) and an odd row (buffers). The second hop may be diagonal.
const ribbonDraw=(()=>{
  const colors=["#e0e5ef","#4675b5","#d05b13","#8f3cc5","#c83272","#8c97ac","#00816d"];
  const state=["spare","qubit · clean frame","qubit · X","qubit · Z","qubit · Y","bit 0","bit 1"];
  const hi="#6542ce",ink="#253358",gate=.24,buffer=.71;
  const site=(x,phase)=>x+[gate,buffer,1+gate][phase];
  const short={"Ready":"I","PREP":"0","Copy":"=","XOR":"⊕","AND":"∧","Clear":"0","Drop":"∅","Tap":"D"};
  const yOf=(line,x,h)=>line.column(x).map(h)+.5;
  function paths(p,x,y,u,v,code,marked=false){
    const a=p.X(x),b=p.Y(y),c=p.X(u),d=p.Y(v);
    if(marked)p.stroke(a,b,c,d,"#ad8cff77",7);
    p.stroke(a,b,c,d,colors[code],code===0?.9:code===1||code===5?1.45:2.3,code>=5);
  }
  function dot(p,x,y,v,held){
    const a=p.X(x),b=p.Y(y),r=Math.min(5,p.dx*.075,p.dy*.1);
    if(held)p.dot(a,b,r+3,"#ede6ff",hi);
    if(v>=5){
      p.rect(a-r,b-r,2*r,2*r,colors[v]);
    }else p.dot(a,b,r,v?colors[v]:"#fff",v?null:"#d6dce8");
  }
  // One vertical bus at the receiving station. Only marked taps read
  // the bit. Intermediate qubits stay in their lanes as the bit passes.
  function bus(p,g,part,s,first,last,code,tag){
    const u=first+.5,v=last+.5,bit=code-5;
    const x=p.X(s),y=p.Y(u),z=p.Y(v),color=colors[code];
    const fanout=part.op==="Broadcast";
    if(p.dx>10&&p.dy>9)p.stroke(x,y,x,z,"#ffffffd9",5);
    p.stroke(x,y,x,z,color,p.detail?2.2:.85,true);
    if(!p.detail)return;
    if(p.rows(u,u)){
      p.dot(x,y,Math.min(6,p.scale*.24),color,"white");
      p.hotspot(s,u,6,tag,bit);
    }
    function tap(target){
      const r=p.Y(target);
      if(p.dy>13&&p.dx>18){
        const dir=Math.sign(v-u),size=Math.min(1,p.dy/26);
        for(const dx of [-1,1])p.stroke(x,r-12*dir*size,x+dx*4*size,r-17*dir*size,color,1.8);
      }
      if(fanout){
        p.logic(s,target,"=",bit,"Broadcast · "+g.label(first)+" → "+g.label(target-.5));
        // At whole-block scale the standard gate is too small to label.
        if(p.scale*.68<10&&p.dy>=13&&p.dx>=42){
          p.rect(x+6,r-6,10,12,"#fff");
          p.textLabel(x+11,r,bit,color,10,"center",700);
        }
      }
    }
    if(fanout)p.each(u+g.pitch,(last-first)/g.pitch,g.pitch,(_,target)=>tap(target));
    else if(p.rows(v,v))tap(v);
  }
  // Quantum operands are physical neighbors even during the two-block
  // shuffle. Only classical sources can use a bus.
  function drawGate(p,g,c){
    const {pair,part,x}=c;
    if(!pair||part.op==="Out"||part.op==="Transfer")return;
    const {a,b,count,step}=pair,op=part.op,s=x+gate;
    const low=Math.min(a,b??a);
    p.each(low,count,step,j=>{
      const first=a+j*step,second=b==null?first:b+j*step;
      const u=first+.5,v=second+.5;
      const input=c.home(first),output=c.home(second);
      const old=g.value(input,x-1/3),after=g.value(output,x);
      const flag=part.flag==null?null:g.value(part.flag+g.pitch*j,x)-5;
      const tag=(part.bus&&op!=="Broadcast"?"Fast wire · ":"")+
        (op==="PREP"?"Prepare "+(j?"0":part.input):op)+
        (part.literal?" · "+part.literal:"")+" · "+g.label(input)+
        (op==="Broadcast"?" → "+((second-first)/g.pitch)+" flags":
          b!=null?" → "+g.label(output):"")+(flag==null?"":" · enable "+flag);
      if(op==="CX"||op==="If CX"){
        p.cx(s,u,v,flag===0?"#bfc8de":"#364f91",tag);
        if(flag!=null){
          const latch=c.map(part.flag+j*g.pitch)+.5;
          p.c(s,latch,s,Math.max(u,v),flag);
          p.logic(s,latch,"D",flag,tag);
        }
        return;
      }
      if(part.bus){
        bus(p,g,part,s,first,second,old,tag);
        if(op==="Broadcast")return;
      }else if(b!=null){
        p.c(s,u,s,v,old-5);
        p.dot(p.X(s),p.Y(u),Math.max(1,Math.min(4,p.scale*.18)),colors[old]);
      }
      if(after>=5)p.logic(s,v,short[op]??op,after-5,tag);
      else{
        const name=op==="PREP"&&!j?part.input:short[op]??op;
        p.qgate(s,v,name,b!=null&&old===5?"#a7b3cd":"#3b548c",
          tag+(b!=null?" · enable "+(old-5):""));
      }
    });
  }
  // Close-up. Draw no more than the visible rectangle of this enormous
  // array. Use the exact permutations into the next column for both rails.
  function detail(p,g,r){
    const start=Math.max(0,Math.floor(p.x0)-1),end=Math.min(g.width,Math.ceil(p.x1)+1);
    const first=Math.max(0,Math.floor(p.y0)-1),last=Math.min(g.height,Math.ceil(p.y1)+1);
    const dots=p.dx>=22&&p.dy>=11,labels=p.dx>65&&p.dy>27;
    const columns=[];
    for(let i=start;i<=end&&i<g.width;i++)columns.push(g.column(i));
    for(let x=start;x<end;x++){
      const c=columns[x-start],next=columns[x-start+1];
      const a=x+gate,m=x+buffer;
      if(dots){
        const shade=c.gate?"#eff3fb":"#f4f6fc";
        p.band(a-.08,p.y0,.16,p.y1-p.y0,shade);
        if(next)p.band(m-.06,p.y0,.12,p.y1-p.y0,"#f2f4f9");
      }
      for(let i=first;i<last;i++){
        const h=c.home(i),v=g.value(h,x),y=i+.5;
        const mark=h===r.wire;
        if(x===0)paths(p,0,y,a,y,g.value(h,-1),mark);
        if(!next){
          paths(p,a,y,x+1,y,v,mark);
        }else{
          const v1=g.value(h,x+1/3),v2=g.value(h,x+2/3);
          const z=next.map(h)+.5;
          paths(p,a,y,m,y,v,mark);
          paths(p,m,y,a+1,z,v1,mark);
          if(v2!==v1)paths(p,m+.25,(y+z)/2,a+1,z,v2,mark);
          if(dots){
            dot(p,m,y,v1,mark);
            p.hotspot(m,y,6,"Buffer "+x+" · "+g.label(h)+" · "+state[v1]);
            if(z!==y&&p.dx>35){
              const theta=Math.atan2((z-y)*p.dy,(a+1-m)*p.dx);
              const X=p.X(m+.37),Y=p.Y(y+.7*(z-y));
              for(const dir of [-1,1]){
                const t=theta+dir*.48;
                p.stroke(X,Y,X-5*Math.cos(t),Y-5*Math.sin(t),colors[v1],1.7);
              }
            }
            if(labels&&(mark||v1>1)){
              const name=(mark?g.label(h).split(" ").at(-1)+" ":"")+
                (v1>=5?String(v1-5):["","", "X","Z","Y"][v1]);
              p.textLabel(p.X(m),p.Y(y)-12,name,mark?hi:colors[v1],11,"center",650,p.dx*.44);
            }
          }
        }
        if(dots)dot(p,a,y,v,mark);
      }
    }
    for(const c of columns)drawGate(p,g,c);
  }

  // At low magnification draw stretches of unchanged wire together.
  // Narrow rows use bands. The selected route stays individually visible.
  function overview(p,g,r){
    const coarse=p.dy<1.35;
    if(coarse){
      for(let j=0;j<g.names.length;j++){
        p.band(0,j*g.block,g.width,g.block,j%2?"#eef1f9":"#f5f7fc");
      }
    }else{
      p.each(.5,g.height,1,(h,y)=>{
        const history=g.history[h];
        let last=0,value=0;
        function span(x){
          if(x>last&&value&&p.cols(last,x)){
            p.stroke(p.X(last),p.Y(y),p.X(x),p.Y(y),colors[value],value===1?.8:1.35,value>=5);
          }
          last=x;
        }
        for(let j=0;j<history.length;j+=2){
          span(Math.max(0,history[j]+gate));value=history[j+1];
        }
        span(g.width);
      });
    }
    for(const part of g.parts){
      const {start,end,step,count,a,b}=part;
      if(!p.cols(start,end))continue;
      if(part.zip){
        const mid=part.base+g.block;
        const sep=Math.max(1,Math.ceil(2/p.dy));
        for(let j=0;j<g.block;j+=sep){
          for(const [u,v] of [[part.base+j,part.base+2*j],[mid+j,part.base+2*j+1]]){
            const y=(part.undo?v:u)+.5,z=(part.undo?u:v)+.5;
            p.stroke(p.X(start),p.Y(y),p.X(end),p.Y(z),"#6485b69c",.9);
          }
        }
      }else if(!part.hold){
        const stride=coarse?Math.max(1,Math.ceil(1/(step*p.dy))):1;
        const col=part.gate+gate;
        const low=Math.min(a,b??a);
        if(coarse&&step*p.dy<1){
          p.band(start,low,end-start,step*count,part.size?"#b1c0dc":"#7790bd");
        }else p.each(low,Math.ceil(count/stride),step*stride,j=>{
          const u=a+j*step*stride,v=(b??a)+j*step*stride;
          const val=g.value(u,part.gate-1/3),color=colors[val];
          if(part.bus){
            p.stroke(p.X(col),p.Y(u+.5),p.X(col),p.Y(v+.5),color,coarse?.78:1.2,true);
          }else if(part.size){
            const y=p.Y(u+.5),z=p.Y(v+.5-Math.sign(v-u));
            p.stroke(p.X(start),y,p.X(col),z,color,coarse?.8:1.2);
            p.stroke(p.X(col),z,p.X(end),y,color,coarse?.8:1.2);
          }
          if(part.op!=="Out"){
            const size=Math.min(4,Math.max(1,p.dx));
            p.rect(p.X(col)-size/2,p.Y(v+.5)-size/2,size,size,
              colors[g.value(v,part.gate)]||ink);
          }
        });
      }
    }
    if(r.wire!=null)track(p,g,r.wire);
  }
  // Connect the selected identity at all permutation breakpoints.
  function track(p,g,wire,span=null,stroke=null,parts=g.parts){
    let x0,y0;
    const first=Math.floor(span?.from??0);
    const phase=span?Math.round(3*(span.from-first)):0;
    const from=Math.max(0,Math.floor(p.x0)-1,first+Number(phase===2));
    const to=Math.min(g.width-1,Math.ceil(p.x1)+1,span?.to??Infinity);
    if(from>to)return;
    const connect=stroke??((x,y,u,v)=>p.stroke(p.X(x),p.Y(y),p.X(u),p.Y(v),hi,2.2));
    function add(x){
      if(x<from||x>to||x<=x0)return;
      const y=yOf(g,x,wire);
      if(x0!=null)connect(x0+(x0===first&&phase===1?buffer:gate),y0,x+gate,y);
      x0=x;y0=y;
    }
    add(from);
    if(span&&first<0&&from===0)connect(0,y0,gate,y0);
    let begin=0,last=parts.length;
    while(begin<last){
      const mid=(begin+last)>>1;
      if(parts[mid].end<from)begin=mid+1;
      else last=mid;
    }
    for(let i=begin;i<parts.length;i++){
      const part=parts[i];
      if(part.start>to+1)break;
      // Parallel batches restore order. A lane outside every routed
      // interval stays straight until the next relevant breakpoint.
      if(!part.zip&&!part.hold&&part.start>0&&part.end<g.width){
        const {a,b,size,step,count}=part;
        if(!size)continue;
        const delta=wire-Math.min(a,b);
        if(delta<0||delta>=step*count||delta%step>size+1)continue;
      }
      if(part.start)add(part.start-1);
      if(part.zip){
        const d=wire-part.base,m=g.block;
        if(d>=0&&d<2*m){
          const rest=d<m?m-d-1:d-m;
          add(part.undo?part.end-1-rest:part.start+Math.max(0,rest-1));
        }
      }else if(part.gate!=null)add(part.gate);
      add(part.end-1);
    }
    add(to);
    if(span&&span.to===g.width&&to===g.width-1)connect(to+gate,y0,g.width,y0);
  }
  function draw(p,g,r){
    const x=r.x,phase=r.phase,active=site(x,phase),current=Math.min(g.width-1,x+Number(phase===2));
    const c=g.column(current),y=c.map(r.wire)+.5;
    const zoomed=p.dx>=3.2&&p.dy>=3.5;
    const labels=[];
    for(const [k,stage] of g.sections.entries()){
      if(!p.cols(stage.start,stage.end))continue;
      if(k%2)p.band(stage.start,p.y0,stage.end-stage.start,p.y1-p.y0,"#f7f9fd");
      const length=(stage.end-stage.start)*p.dx;
      if(p.dx<34&&length>=30){
        const s=stage.name.split(" · ");
        labels.push([stage.start,stage.end,length>125?stage.name:s.at(-1)]);
      }
    }
    if(zoomed)detail(p,g,r);else overview(p,g,r);
    if(p.dx>=34){
      for(let j=Math.max(0,Math.floor(p.x0));j<Math.min(g.width,Math.ceil(p.x1));j++){
        const space=Math.min(p.width,p.X(j+1))-Math.max(p.left,p.X(j));
        const text=space>=104&&j<g.width-1?j+"    ·    buffer":""+j;
        labels.push([j,j+1,text]);
      }
    }
    for(const f of g.faults){
      const at=site(f.x,f.phase);
      if(p.cols(at,at))p.alert(at,yOf(g,f.x+Number(f.phase===2),f.wire),f.raw,f.wire===r.wire&&x===f.x);
    }
    if(r.fade&&zoomed){
      const edge=p.X(active)+(phase===2?-1:1)*Math.min(p.dx*.19,18);
      if(edge<p.width)p.rect(edge,p.top,p.width-edge,p.h,"#f7f9ffae");
    }
    if(p.dx>=40&&phase===2){
      p.stroke(p.X(x+buffer),p.Y(yOf(g,x,r.wire)),p.X(active),p.Y(y),hi,3);
    }
    p.aim(active,y);
    if(p.dy>=11){
      p.each(.5,g.height,1,(i,v)=>{
        const h=c.home(i);
        p.row(v-.5,.35,"#"+i,g.label(h),h===r.wire);
      });
    }else for(const [i,name] of g.names.entries()){
      p.row(g.block*i,g.block-.65,name,"",Math.floor(r.wire/g.block)===i);
    }
    p.finish(p.dx>=34?"Lane":"Ribbon",labels);
    return zoomed?"Gate site → buffer → next station · click a path to track it":
      "Overview · routes and operations grouped at this scale · Sites opens the selected wire";
  }
  return {draw,state,site,detail,overview,track};
})();

