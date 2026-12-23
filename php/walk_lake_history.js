// Track a slot across the wire, detector and spatial views. Separate
// lifetimes within it keep distinct addresses when the slot is reused.
let timeOrigin=null, scope={}, track="", sight="", enlarged=false;
const spanTicks=()=>Math.min(+$("span").value,R.stop-R.start+1);
const shapes=(c,x,y,r,s,col)=>{
  if(s){
    c.beginPath();
    c.moveTo(x,y-r*1.17);c.lineTo(x+r*1.17,y);c.lineTo(x,y+r*1.17);c.lineTo(x-r*1.17,y);
    c.closePath();c.fillStyle=col;c.fill();
  }else dot(c,x,y,r,col);
};
const toneOf=slot=>"FW".includes(slot[0])?violet:mint;
const sectorIndex=id=>(id>>15)&1;
const endOf=p=>p.end??R.terminal+1;
const planeName=k=>k===R.timers.length?"Rx":plane(k);
function windowRange(n){
  const span=spanTicks();
  const a=timeOrigin??clamp(n-Math.floor(span*.71),R.start,R.stop+1-span);
  return [a,a+span];
}
function visibleWires(a,b){
  const pins=new Set([sight]);
  for(const v of R.contacts)if(v.start<b&&v.stop+deadline()>a){
    pins.add(siteName(v.a));pins.add(siteName(v.b));
  }
  for(const p of R.life)if(p.birth<b&&endOf(p)>a)pins.add(p.slot);
  // Keep the runway on screen during the instrument interval outside
  // the walking patch lifetime. Neighboring wires share a surgery.
  if(R.pipeline){
    for(const s of R.sources)if(s.t-s.rounds<b&&s.t>=a)pins.add(siteName(s.i));
    for(const s of R.readers||[])if(s.t<b&&s.t+s.rounds>a)pins.add(siteName(s.i));
    const order=["F0","W0","W6","W5","D4","D3","D2","V2","D1","D0"];
    return order.filter(q=>pins.has(q));
  }
  const path=["F5","F4","F3","F2","F1","F0","W0","W6","W5","D5","D4"];
  const rest=["W1","W2","W3","W4","D0","D1","D2","D3","V0","V1","V2","V3","V4"];
  const port=blocks[instruction].left==="PORT";
  const order=port?[...path,...rest]:["F0","F1","F2","F3","F4","F5","W0","W1","W2","W3","W4","W5","W6",
    "D0","D1","D2","D3","D4","D5","V0","V1","V2","V3","V4"];
  return unique([...pins].map(s=>order.indexOf(s))).filter(j=>j>=0).map(j=>order[j]);
}
function drawHistory(){
  if(enlarged)return;
  const [c,w,h]=canvas("evolution"),[a,b]=windowRange(t);
  const names=visibleWires(a,b);
  const compact=w<500, left=compact?64:91, right=w-12;
  const unit=(right-left)/(b-a);
  const X=n=>left+(n-a)*unit;
  const xx=n=>X(n+.5);
  const top=45, boundary=Math.max(h*.47,top+names.length*12.6+5);
  const dy=(boundary-top-4)/names.length, Y=s=>top+(names.indexOf(s)+.5)*dy;
  const d0=boundary+25, row=(h-d0-12)/(R.timers.length+2);
  const lane=(k,s=0)=>d0+(k+.5)*row+s;
  const first=R.timers.length, bottom=lane(first+1);
  scope={a,b,left,right,top,names,dy,lane,d0,row,unit,targets:[]};
  c.lineJoin=c.lineCap="round";
  const head=(name,y)=>text(c,name,11,y,dim,11,"left",600);
  head(compact?"WIRE":"WIRE · ROLE",13);
  const time=xx(t);
  const interval=[2,5,10,20,40,80,160,320,640].find(i=>i*unit>68)||1000;
  for(let n=interval*Math.ceil(a/interval);n<b;n+=interval){
    const x=xx(n);
    line(c,x,25,x,h-8,"#233c50",1);
    if(x>left+20&&x<right-22&&Math.abs(time-x)>59)text(c,word(n),x,13,dim,11);
  }
  // Quantum lifetimes. A read terminates the solid stroke. Classical
  // occupancy may persist to the right of that retirement.
  for(const s of names){
    const y=Y(s),tone=toneOf(s), hot=s===sight;
    if(hot)box(c,4,y-dy/2,w-8,dy,3,"#274356");
    line(c,left,y,right,y,"#2b4557",.8);
    const i=R.life.findIndex(p=>p.slot===s&&p.birth<=t&&endOf(p)>t);
    text(c,s,11,y,hot?fg:tone,11,"left",hot?750:600);
    const retired=hot&&R.life.some(p=>p.slot===s&&p.read&&p.end<=t);
    const value=i>=0?labelAt(i,t):retired?"read":"";
    const size=Math.min(11,Math.floor((left-33)/(.62*Math.max(1,value.length))));
    const ink=isTState(value)?tState:R.pipeline&&value==="Y+"?fixedYInk:hot?fg:dim;
    if(value!==s&&size>=9)text(c,value,left-7,y,ink,size,"right");
  }
  c.save();c.beginPath();c.rect(left,top-10,right-left,boundary-top+10);c.clip();
  for(const [i,p] of R.life.entries()){
    const end=endOf(p);
    if(end<a||p.birth>=b||!names.includes(p.slot))continue;
    const y=Y(p.slot),x=X(p.birth),z=X(end),tone=toneOf(p.slot);
    const hot=p.slot===sight;
    line(c,Math.max(left,x),y,Math.min(right,z),y,tone+(hot?"69":"3a"),Math.min(11,dy*.58));
    line(c,Math.max(left,x),y,Math.min(right,z),y,hot?fg:tone,hot?2:1.25);
    if(x>=left&&p.prep){
      box(c,x,y-6,15,12,2,tone);text(c,p.prep==="Z"?"0":"+",x+7,y,"#081d30",11,"center",700);
    }
    if(z<=right&&p.read){
      const key="M"+p.read;
      box(c,z-20,y-7,20,14,3,"#e791ae");text(c,key,z-10,y,"#29172a",11,"center",700);
    }
  }
  for(const s of R.sources){
    if(s.t-s.rounds>=b||s.t<a)continue;
    const y=Y(siteName(s.i));
    if(y<top)continue;
    if(s.kind==="accepted"){
      box(c,X(s.t)-6,y-6,12,12,2,tState);
      text(c,"T",X(s.t),y,"#122638",10,"center",700);
      continue;
    }
    if(R.pipeline&&s.kind==="Y"){
      const u=X(s.t-s.rounds),v=X(s.t);
      box(c,u,y-6,Math.max(2,v-u),12,2,fixedYInk);
      if(v-u>=19)text(c,"Y+",(u+v)/2,y,"#112628",11,"center",700);
      continue;
    }
    line(c,X(s.t-s.rounds),y,X(s.t),y,s.strike?rose:isTState(s.kind)?tState:base[0],7);
    if(X(s.t)-left>21)text(c,s.kind,X(s.t)-9,y,"#241e21",11,"center",700);
  }
  if(R.pipeline)for(const s of R.readers||[]){
    if(s.t>=b||s.t+s.rounds<=a)continue;
    const y=Y(siteName(s.i)),u=X(s.t),v=X(s.t+s.rounds);
    // The MY cap marks the input cut. The right edge of this bar
    // marks the arrival of the delayed instrument face.
    box(c,u,y-5,Math.max(2,v-u),10,2,"#653652",rose,1.25);
    if(v-u>=58)text(c,"Y result",(u+v)/2,y,fg,10,"center",650);
    line(c,v,y-7,v,y+7,rose,2);
  }
  for(const v of R.contacts){
    if(v.start>=b||v.stop<=a)continue;
    const l=Math.max(left,X(v.start)),r=Math.min(right,X(v.stop));
    const u=Y(siteName(v.a)),z=Y(siteName(v.b)),m=(l+r)/2,col=base[v.axis];
    for(const y of [u,z]){
      line(c,l,y,r,y,col+"56",Math.min(11,dy*.55));
      line(c,l,y,r,y,col,2);
    }
    const at=(v.a%2?.33:.67)*(r-l)+l;
    line(c,at,u,at,z,col,1.35);
    for(const y of [u,z])dot(c,at,y,2.8,col);
    if(r-l>33){
      box(c,at-11,(u+z)/2-7,22,14,3,col);
      text(c,v.axis?"XX":"ZZ",at,(u+z)/2,"#112739",11,"center",750);
    }
  }
  if(R.burst&&R.burst.t>=a&&R.burst.t<b){
    const {slot,t:n,sites,pauli}=R.burst;
    const x=xx(n),y=Y(slot),dx=x-left>30?-26:3;
    box(c,x+dx,y-6,24,12,2,rose);
    text(c,sites.length+"×"+pauli,x+dx+12,y,"#28172a",11,"center",700);
    dot(c,x,y,3,rose);
    scope.targets.push({n,x:x+dx+12,y,slot,k:0,sub:1});
  }
  c.restore();
  const watch=R.life.findLastIndex(p=>p.slot===sight&&p.birth<=t);
  const focused=R.life[watch], ends=focused&&endOf(focused);
  if(focused?.read&&ends>=a&&ends<b){
    const x=X(ends);
    c.setLineDash([3,3]);line(c,x,Y(sight),x,boundary,rose);c.setLineDash([]);
    text(c,"read",x<right-30?x+3:x-3,top-8,rose,11,x<right-30?"left":"right");
  }
  const label=sight+"   ·   "+(pin||track?"locked":"auto");
  head(compact?"Δ":"TTL / Δ",boundary+11);
  text(c,label,left,boundary+11,mint,11,"left",650);
  
  for(let k=0;k<=first+1;k++){
    const cy=lane(k), focus=k===active;
    box(c,5,cy-row*.47,right-5,row*.94,3,focus?"#294557":k%2?"#122a3c":"#102536");
    line(c,left,cy,right,cy,"#2b4254",1);
    text(c,k===first+1?"Frame":planeName(k),10,cy,focus?fg:k<first?violet:mint,11,"left",600);
    if(k<=first)text(c,(compact?"":(R.timers[k]||"–")+"/")+clockOf(k),left-6,cy,dim,10,"right");
    if(k>first)continue;
    // Exact seam and transverse link clocks for this plane. A temporal
    // wall covers only the sector opposite a preparation or read basis.
    const y=cy+row*.36;
    for(const v of R.contacts){
      if(v.start>=b||v.stop+deadline()<a||![siteName(v.a),siteName(v.b)].includes(sight))continue;
      const {start,stop,open,close}=windowOf(v,k);
      for(const [l,r,solid] of [[start,stop,true],[open,close,false]]){
        if(l>=b||r<=a||r<=l)continue;
        c.setLineDash(solid?[]:[2.5,3.5]);
        line(c,Math.max(left,X(l)),y-(solid?3:0),Math.min(right,X(r)),y-(solid?3:0),
          solid?base[v.axis]+"aa":purple,1.4);
        c.setLineDash([]);
      }
    }
    if(focused?.read){
      const u=ends+clockOf(k);
      if(u>=a&&u<b){
        const x=X(u);
        line(c,x,cy-row*.36,x,cy+row*.36,rose,1.4);
        if(right-x>32)text(c,"M"+focused.read,x+4,cy-8,rose,10,"left");
      }
    }
  }
  const lineEnd=paintPaths(c,{a,b,left,right,X,xx,Y,lane,bottom,row,unit});
  const end=Math.min(right,X(t+pass/3));
  c.fillStyle="#07132079";
  c.fillRect(end,25,right-end,h-32);
  line(c,end,25,end,h-7,"#d5fff4",1.1);
  const pos=clamp(end,38+left,right-36);
  box(c,pos-35,4,70,18,4,mint);
  text(c,word(t),pos,13,"#082238",12,"center",750);
  if(end!==pos)line(c,pos,22,end,25,mint,1.2);
  if(!compact)text(c,lineEnd,right,boundary+11,"#bdd3e2",11,"right");
  $("evolution").setAttribute("aria-label","Ticks "+a+" to "+(b-1)+", inspecting "+sight+". "+lineEnd+(scope.contribution?". Frame contribution "+scope.contribution:""));
}


function paintPaths(c,{a,b,left,right,X,xx,Y,lane,bottom,row,unit}){
  const wire=id=>mslot(id),show=id=>wire(id)===sight;
  // Project the site's longitudinal coordinate u onto the layer's
  // vertical axis. Keep the final move into a cancellation. The second
  // coordinate v is visible on the spatial maps.
  const level=(k,id)=>lane(k,row*(.48*(decode(id)[2]/R.d-.5)+(sectorIndex(id)?-.05:.05)));
  const crisp=Math.min(3.5,Math.max(2,unit*.45));
  const marks=[], signals=[], writes=[];
  const annotations=new Map();
  let ups=0;
  const target=(x,y,n,v,k,sub=1)=>scope.targets.push({x,y,n,slot:wire(v),k,sub:sub||1});
  function terminal(n,x,y,id,label,k,sub=1){
    marks.push({n,x,y,id,label,k});
    target(x,y,n,id,k,sub);
  }
  c.save();c.beginPath();c.rect(left,25,right-left,bottom+row*.45-25);c.clip();
  for(let n=a;n<b;n++){
    const r=rows.get(n);
    if(!r)continue;
    const [edges,states,taps]=r;
    const x=X(n+.08);
    const cut=n===t?pass:3;
    const seen=new Map();
    for(const [k,b,ids] of states){
      if(b!==cut)continue;
      let count=0;
      for(let j=0;j<ids.length;j+=3)if(ids[j+1]&&show(ids[j]))count++;
      if(count&&fields){
        const top=lane(k)-row*.4;
        const h=Math.min(row*.29,1+Math.log2(count+1)*1.7);
        c.fillStyle="#a399e5";
        c.globalAlpha=selected(k)?.72:.25;
        c.fillRect(X(n),top,Math.max(.8,unit-.2),h);
      }
    }
    for(const [k,sub,kind,src,dst,,mask] of edges){
      if(sub>cut)continue;
      const id=dst<0?src:dst;
      const hi=show(id),y=level(k,id);
      c.globalAlpha=(hi?1:.24)*(selected(k)?1:.35);
      const finish=sub?X(n+sub/3):x;
      if(kind==="move"||kind==="drift"||kind==="in"&&sub===1){
        const start=kind==="drift"?X(n):sub===1?x:X(n+(sub-1)/3);
        const from=src<0?y:level(k,src);
        line(c,start,from,finish,y,color(id),hi?2.6:1.55);
        if(hi)target(finish,y,n,id,k,sub);
      }
      if(kind==="in"&&k===0){
        const y0=Y(wire(id));
        if(y0>=scope.top){
          if(hi){
            c.globalAlpha=.39;
            line(c,x,y0,x,y,color(id),1);
          }
          c.globalAlpha=hi?1:.72;
          shapes(c,x,y0,hi?3.3:2,sectorIndex(id),color(id));
          target(x,y0,n,id,k);
        }
        terminal(n,x,y,id,"hit",k);
      }
      if(dst>=0&&kind!=="up"){
        const key=k+"/"+sub+"/"+(kind==="drift"?"d":"m")+"/"+dst;
        if(!seen.has(key))seen.set(key,{n:0,id:dst,k,sub,finish});
        seen.get(key).n++;
      }
      if(kind==="move"&&src!==dst&&wire(src)!==wire(dst)){
        const start=Y(wire(src)),finish=Y(wire(dst));
        if(start>=scope.top&&finish>=scope.top){
          c.globalAlpha=hi||show(src)?1:.5;
          arrow(c,x,start,x,finish,rose,1.5,4);
        }
      }
      if(kind==="up"){
        const next=level(k+1,id);
        if(hi)ups++;
        signals.push({x,y,next,hi,id,k,n});
        target(x,(y+next)/2,n,id,k+1);
      }
      if(dst<0){
        terminal(n,x,y,id,kind==="reject"?"reject":mask?"pay":"wall",k);
        if(mask){
          if(hi)writes.push([n,x,mask,id,k,sub]);
          if(hi)line(c,x,y,x,bottom,mint,1.5);
          terminal(n,x,bottom,id,"write",k);
        }
      }
    }
    for(const {n:count,id,k,sub,finish} of seen.values())if(count>1&&count%2===0)
      terminal(n,finish,level(k,id),id,"cancel",k,sub);
    for(const [,id,mask] of taps){
      terminal(n,x,bottom,id,"write",0);
      if(show(id))writes.push([n,x,mask,id]);
    }
    c.globalAlpha=1;
  }
  for(const {x,y,next,hi,id,k,n} of signals){
    const shift=sectorIndex(id)?-1.8:1.8;
    c.globalAlpha=hi?1:.35;
    arrow(c,x+shift,y,x+shift,next,purple,hi?2.1:1.2,4);
    if(hi){
      dot(c,x+shift,y,2.7,purple);
      if(!annotations.has(k)||Math.abs(t-n)<Math.abs(t-annotations.get(k).n))annotations.set(k,{n,x,id});
    }
    shapes(c,x+shift,next,hi?3.1:2,sectorIndex(id),color(id));
  }
  for(const {x,y,id,label,k} of marks){
    const hi=show(id),r=hi?3.4:crisp*.78;
    c.globalAlpha=hi?1:.32;
    if(label==="hit")shapes(c,x,y,r,sectorIndex(id),color(id));
    if(label==="cancel")cancelMark(c,x,y,Math.max(3,r+1));
    if(label==="reject")timeoutMark(c,x,y);
    if(label==="wall"||label==="pay"){
      dot(c,x,y,r+1,mint);dot(c,x,y,r-1,"#0f2334");
      if(label==="pay")dot(c,x,y,1.4,mint);
    }
    if(label==="write")shapes(c,x,y,r,1,mint);
  }
  c.globalAlpha=1;
  // Prefer an exit attached to a visible path over later entry taps.
  // This labels one contribution, before XOR with the other terms.
  const last=writes.findLast(w=>w[0]<=t&&w[4]!=null)??writes.findLast(w=>w[0]<=t);
  scope.contribution=last?word(last[0])+" ⊕ "+last[2]:"";
  if(unit>=1.4){
    for(const [k,{x,n,id}] of annotations){
      const value=word(n),y=lane(k+1)+row*.29;
      const edge=n<=t?X(t+pass/3):right;
      const px=x+value.length*6+12>edge&&x-left>value.length*6+12?x-value.length*6-11:x+6;
      box(c,px,y-6,value.length*6+4,12,2,"#15283de6");
      text(c,value,px+2,y,"#e3d8ff",10,"left",600);
      target(px+value.length*3,y,n,id,k+1);
    }
    if(last){
      const [n,x,mask,id,k,sub]=last;
      const label=(k==null?"In":planeName(k))+" ⊕ "+mask, size=label.length*6.7+5;
      const px=clamp(x-left>size+8?x-size-6:x+7,left,right-size);
      box(c,px,bottom-8,size,16,3,"#112937");
      text(c,label,px+2,bottom,mint,11,"left",600);
      target(px+size/2,bottom,n,id,k??0,sub);
    }
  }
  for(const d of R.decisions)if(d.t>=a&&d.t<b){
    const x=xx(d.t);
    c.setLineDash([3,4]);line(c,x,scope.top-13,x,bottom,"#e9f7ff91");c.setLineDash([]);
    const name=R.requests?feedback.short(d):d.kind==="CHECK"?(d.value?"Retry":"Pass"):d.value?"S":"Drop";
    text(c,name,clamp(x,left+17,right-17),scope.top-10,fg,11);
  }
  c.restore();
  return (ups?ups+" promotion"+(ups===1?"":"s")+" on "+sight:"No promotion on "+sight)+" in view";
}

function scrub(e){
  const {left,unit,top,names,dy,d0,row}=scope;
  if(e.offsetX<left){
    if(e.offsetY>=top&&e.offsetY<top+names.length*dy){
      const name=names[Math.floor((e.offsetY-top)/dy)];
      track=track===name?"":name;
      pin="";
    }else{
      const k=Math.floor((e.offsetY-d0)/row);
      if(k>=0&&k<=R.timers.length)active=active===k?-1:k;
    }
    redraw();
    return;
  }
  const n=scope.a+Math.floor((e.offsetX-left)/unit);
  let best=null,dist=6;
  for(const v of scope.targets){
    const d=Math.hypot(e.offsetX-v.x,e.offsetY-v.y);
    if(d<dist){dist=d;best=v}
  }
  if(best&&!e.shiftKey){
    track=best.slot;
    if(pin&&pin!==track)pin="";
  }
  go(best?.n??n,best?.sub||1);
}
$("evolution").onpointerdown=e=>{
  if(e.offsetX>=scope.left){
    timeOrigin=scope.a;
    $("evolution").setPointerCapture(e.pointerId);
  }
  scrub(e);
};
$("evolution").onpointermove=e=>{
  if(e.buttons&1&&e.offsetX>=scope.left&&$("evolution").hasPointerCapture(e.pointerId))scrub(e);
};
$("evolution").onlostpointercapture=()=>{timeOrigin=null};


function miniatures(edges,states,counts){
  const root=$("planes");
  if(root.children.length!==R.timers.length+1){
    root.replaceChildren();
    for(const [k,ttl] of [...R.timers,0].entries()){
      const cell=document.createElement("button");
      cell.onclick=()=>{active=active===k?-1:k;redraw()};
      cell.innerHTML='<span><b>'+planeName(k)+'</b><span class="delay">Δ'+clockOf(k)+'</span></span>'+
        '<canvas id="map'+k+'"></canvas><div class="tally"></div>';
      root.append(cell);
    }
  }
  $("which").textContent=sight+" · "+(pin||track?"locked":"auto")+"  →  decoder planes";
  $("timing").textContent="Δ in ticks · totals across tape";
  const idx=R.life.findLastIndex(p=>p.slot===sight&&p.birth<=t);
  const life=R.life[idx], seam=focusContact(sight), current=[];
  let tags=[];
  for(const [k,ttl] of [...R.timers,0].entries()){
    const cell=root.children[k],rec=!ttl;
    const events=edges.filter(e=>e[0]===k&&e[1]<=pass&&mslot(e[4]<0?e[3]:e[4])===sight);
    const arriving=events.some(e=>e[2]==="in");
    const exits=events.filter(e=>e[4]===-1);
    const all=counts[k];
    const values=states.find(a=>a[0]===k&&a[1]===pass)?.[2]||[];
    const size=R.d;
    const [c,w,h]=canvas("map"+k);
    const u=Math.min(w-5,h-5)/(size+1), step=u*(size+1);
    const x=(w-step)/2, y=(h-step)/2;
    const clock=clockOf(k);
    const retired=life?.read&&life.end<=t;
    const wall=retired&&life.end+clock<=t;
    const idle=!life||retired&&life.end+deadline()<t;
    const col=idle?"#274356":wall?rose:retired?purple:"#4a657a";
    if(retired&&!wall)c.setLineDash([3,3]);
    box(c,x,y,step,step,3,idle?"#112436":wall?"#352536":"#142e43",col,1.2);
    c.setLineDash([]);
    if(seam){
      const d=windowOf(seam,k), axis=seam.axis,side=seam.a===idx;
      const s=side?step:0;
      const joined=(s,a,b,col)=>axis?line(c,x+a,y+s,x+b,y+s,col,2):line(c,x+s,y+a,x+s,y+b,col,2);
      if(t>=d.start&&t<d.stop)joined(s,0,step,base[axis]);
      if(t>=d.open&&t<d.close){
        c.setLineDash([2,2]);
        joined(s+(side?-3:3),0,step,purple);c.setLineDash([]);
      }
    }
    if(!rec&&!idle){
      for(let a=1;a<=size;a++)for(let b=1;b<=size;b++)dot(c,x+a*u,y+b*u,Math.max(.45,.085*u),"#557792");
    }
    const xy=id=>{
      const [,s,a,v]=decode(id),b=2*v+(a+s)%2;
      return [x+((s?b:a)+.5)*u,y+((s?a:b)+.5)*u];
    };
    let signals=0;
    const charges=[];
    for(let j=0;j<values.length;j+=3){
      const id=values[j],f=values[j+1];
      if(mslot(id)!==sight)continue;
      if(!f){charges.push([id,values[j+2]]);continue}
      signals++;
      if(!fields)continue;
      const [X,Y]=xy(id),s=sectorIndex(id),r=u*.48;
      const a=(f===3?-1:1)*r,b=(f===2?-1:1)*r;
      line(c,X,Y,X+(s?b:a),Y+(s?a:b),["",purple,mint,rose][f],1.1);
    }
    for(const [id,age] of charges){
      const [X,Y]=xy(id);
      shapes(c,X,Y,clamp(u*.57,2.7,5),sectorIndex(id),color(id));
      current.push(planeName(k)+" "+sector(id)+" · "+age+"/"+ttl);
    }
    for(const e of exits){
      const [X,Y]=xy(e[3]);
      if(e[2]==="reject")timeoutMark(c,X,Y);
      else {dot(c,X,Y,5,mint);dot(c,X,Y,2,"#0b2033");}
      tags.push(e[2]==="reject"?"Receiver timeout":planeName(k)+" exits"+(e[6]?" ⊕ "+e[6]:" with no toggle"));
    }
    if((rec&&!wall||idle)&&!events.length)text(c,"–",w/2,h/2,dim,15);
    if(wall&&!idle&&!charges.length&&!exits.length)text(c,"M"+life.read,w/2,h/2,rose,12,"center",650);
    if(charges.length){
      const fraction=Math.max(...charges.map(a=>a[1]))/ttl;
      line(c,x,y+step,x+step*fraction,y+step,mint,2.5);
    }
    const lit=!!(charges.length||signals||events.length);
    cell.classList.toggle("lit",lit);
    cell.classList.toggle("up",k>0&&arriving);
    cell.setAttribute("aria-pressed",String(k===active));
    const tally=rec?(exits.length?(exits[0][2]==="reject"?"Reject":"Wall"):"Ready"):all[0]+"q "+all[1]+"m";
    cell.querySelector(".tally").textContent=tally;
    cell.setAttribute("aria-label","Isolate "+plane(k)+". Delay "+clock+" ticks. "+
      (rec?tally:all[0]+" charges and "+all[1]+" messages on tape."));
    if(k>0&&arriving)tags.push(planeName(k-1)+" → "+planeName(k));
  }
  if(life?.read&&life.end<=t&&t<=life.end+deadline()){
    const left=R.timers.map((_,k)=>life.end+clockOf(k)-t);
    const k=left.findIndex(v=>v>0);
    if(k!==-1)tags.unshift("M"+life.read+" at "+word(life.end)+" · "+planeName(k)+" sees it in "+left[k]+" ticks");
  }
  if(R.burst?.t===t&&R.burst.slot===sight)tags.unshift(R.burst.note);
  const info=[...new Set([...tags,...current])];
  $("context").innerHTML=info.length?info.slice(0,3).join(" &nbsp;·&nbsp; "):
    "No live charge on "+sight+". Click a wire to follow it. <span class='units'>q = charges · m = messages</span>";
}
