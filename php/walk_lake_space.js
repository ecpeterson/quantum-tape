// The fixed-Y profile has one instrument on each computer lane. Their
// physical panel addresses stay put even when no launch or read is due.
const fixedYInk="#aadc72";
function drawFixedY(c,at,scale,info){
  if(!R.pipeline||!lab)return [];
  const launch=R.sources.find(v=>v.kind==="Y"&&v.t-v.rounds<=t&&t<v.t);
  const read=parkedReaders()[0],active=launch||read;
  const panels=[];
  c.save();
  c.lineJoin="round";c.lineCap="round";
  for(const row of [2,3]){
    const busy=active&&stripRow(active.i)===row;
    const mode=busy?(launch?"launch":"read"):"idle";
    const points=[[7,row],[8,row],[8,row+1],[7,row+1]].map(p=>at(...p));
    panels.push({row,panel:7,points,mode,slot:busy?siteName(active.i):null});
    c.beginPath();for(const p of points)c.lineTo(...p);c.closePath();
    c.fillStyle=busy?"#9ddb6822":"#9ddb680c";c.fill();
    c.strokeStyle="#091f30";c.lineWidth=3;c.stroke();
    c.strokeStyle=busy?fixedYInk:"#aadc72a6";c.lineWidth=busy?2:1.25;c.stroke();
    for(const x of [7,8])for(const y of [row,row+1]){
      c.beginPath();
      c.moveTo(...at(x+(x===7?.18:-.18),y));c.lineTo(...at(x,y));
      c.lineTo(...at(x,y+(y===row?.24:-.24)));
      c.lineWidth=scale<38?1.65:2.6;c.strokeStyle=fixedYInk;c.stroke();
    }
  }
  const [x,y]=at(7.5,4),[u,v]=at(7.5,3);
  const d=Math.max(.01,Math.hypot(x-u,y-v));
  const X=x+10*(x-u)/d,Y=y+10*(y-v)/d;
  const label=scale<37?"Y7":scale<68?"Y · 7":"Y SITE · 7";
  const font=scale<43?9:11,w=label.length*font*.62+7;
  // Leave the near edge clear when it would cover the receding MY face.
  if(!read||info?.tracks){
    box(c,X-w/2,Y-7,w,14,3,"#1c352b",fixedYInk,1);
    text(c,label,X,Y+.2,fixedYInk,font,"center",750);
  }
  c.restore();
  if(info)info.fixedY=panels;
  return panels;
}

// Axonometric projection of x, y and time. Physical tubes are shared by two
// clocks. Never add the layer delay to a historical event's timestamp.
const space=(()=>{
  let mode="layers", yaw=0, tilt=0, dragStart=null, scene=null;
  const buttons=[...$("projection").children];
  const layers=()=>mode==="layers";
  const on=()=>mode!=="tracks";
  const reset=()=>{yaw=tilt=0};
  const setMode=v=>{
    mode=buttons.some(b=>!b.hidden&&b.dataset.view===v)?v:"layers";
    if(mode==="port"){scene=null;lab=true;track=pin="";active=-1}
    document.body.dataset.view=mode;
    for(const b of buttons)b.setAttribute("aria-pressed",String(b.dataset.view===mode));
  };
  function configure(link){
    const camera=link.get("view")||(link.has("large")||link.get("cam")==="lab"?"tracks":"layers");
    setMode(camera);
    $("depthScale").value=(link.get("scale")||(mode==="port"?"log":"linear"))==="log"?"log":"linear";
    yaw=clamp(Number(link.get("yaw"))||0,-360,360);
    tilt=clamp(Number(link.get("tilt"))||0,-60,60);
  }
  function write(h){
    h.set("view",mode);
    if($("depthScale").value==="log")h.set("scale","log");
    if(mode==="port"){
      if(bellPort.plan)h.set("plan",1);
      h.set("scale",$("depthScale").value);
    }
    if(yaw)h.set("yaw",yaw);
    if(tilt)h.set("tilt",tilt);
  }
  for(const b of buttons)b.onclick=()=>{
    setMode(b.dataset.view);
    timeOrigin=null;
    go(t);
  };
  $("depthScale").onchange=redraw;
  $("resetAngle").onclick=()=>{reset();redraw()};
  function isolate(k){active=k===active?-1:k;redraw()}
  function zoom(slot){
    pin=slot===pin?"":slot; track=""; lab=false;reset();redraw();
  }
  for(const face of [$("space"),$("portMap")]){
    face.onpointerdown=e=>{
      if(e.button!==0||!scene||bellPort.on()&&bellPort.plan)return;
      face.setPointerCapture(e.pointerId);
      dragStart={x:e.offsetX,y:e.offsetY,yaw,tilt,moved:false};
    };
    face.onpointermove=e=>{
      const d=dragStart;
      if(!d||!face.hasPointerCapture(e.pointerId))return;
      const dx=e.offsetX-d.x,dy=e.offsetY-d.y;
      if(!d.moved&&Math.hypot(dx,dy)<4)return;
      d.moved=true;
      yaw=mod(Math.round(d.yaw+dx*.4)+180,360)-180;
      tilt=clamp(Math.round(d.tilt-dy*.18),-45,45);
      draw();
    };
    face.onpointerup=e=>{
      if(!dragStart)return;
      const {moved}=dragStart;dragStart=null;
      if(moved){updateLink();return}
      const x=e.offsetX,y=e.offsetY;
      const hit=scene.targets.findLast(v=>Math.abs(x-v.x)<v.w&&Math.abs(y-v.y)<v.h);
      if(hit){
        if(hit.n!=null)go(hit.n,hit.sub||1);
        else if(hit.k!=null)isolate(hit.k);
        return;
      }
      if(mode==="port")return;
      for(const {points,slot} of scene.tiles.slice().reverse()){
        const sides=points.map(([a,b],j)=>{
          const [u,v]=points[(j+1)%points.length];
          return (x-a)*(v-b)-(y-b)*(u-a);
        });
        if(sides.every(s=>s>=0)||sides.every(s=>s<=0)){zoom(slot);return}
      }
      if(pin)zoom(pin);
    };
    face.onlostpointercapture=()=>{dragStart=null};
  }

  // Unwrap a horizontal period. Keep both ends of a surgery in frame, even
  // at the 6/0 cut. A pin shows the selected patch and its partner.
  function layout(){
    const all=new Map(), put=(slot,x,y)=>all.set(slot,[x,y]);
    const nr=R.attempts?4:2;
    if(!pin){
      // Lab always cuts between fixed columns 6 and 0, even during PORT.
      const center=lab?3:blocks[instruction].left==="PORT"?6:2;
      // In Follow, align the virtual slots on the actual joint. For
      // W5–D4 this leaves W5,W6,W0 and D2,D3,D4 contiguous as well.
      for(let i=0;i<nr;i++)for(let j=-3;j<=3;j++){
        const mid=R.pipeline&&!lab?(i<2?4:3):center;
        put(slots[i]+mod(mid+j,7),lab?homePanel(i,j+3)-3:j,i-(nr-1)/2);
      }
      return {all,nx:stripWidth(),ny:nr};
    }
    const port=R.attempts&&blocks[instruction].left==="PORT";
    let partner;
    for(const r of parkedReaders()){
      const pair=runway(r.i);
      if(pair.includes(pin))partner=pair.find(q=>q!==pin);
    }
    if(R.pipeline){
      const launch=R.sources.find(s=>s.kind==="Y"&&s.t-s.rounds<=t&&t<s.t);
      if(launch){
        const slot=siteName(launch.i),next=slot[0]+(+slot[1]+1);
        if(pin===slot||pin===next)partner=pin===slot?next:slot;
      }
      if(["W5","D4"].includes(pin)&&R.flyby.apertures.some(p=>p.birth<=t&&t<p.guard))
        partner=pin==="W5"?"D4":"W5";
    }else if(port&&["W5","D5"].includes(pin))partner=pin==="W5"?"D5":"W5";
    const joint=focusContact(pin);
    if(joint&&(!partner||t<joint.stop)){
      partner=siteName(joint.a)===pin?siteName(joint.b):siteName(joint.a);
    }
    if(!partner){put(pin,0,0);return {all,nx:1,ny:1}}
    const dx=partner[0]!==pin[0]?0:mod(+partner[1]-pin[1]+3,7)-3;
    const dy=slots.indexOf(partner[0])-slots.indexOf(pin[0]);
    put(pin,-dx/2,-dy/2);
    put(partner,dx/2,dy/2);
    return {all,nx:1+Math.abs(dx),ny:1+Math.abs(dy)};
  }

  const levels=["#8cead8","#82c2ff","#c9a6ff","#ffbdd9","#85d8d3"];
  function render(edges,states,port=null){
    const face=$(port?"portMap":"space"),[c,w,total]=canvas(face.id);
    const h=total-(port?62:0);
    const live=layers(),small=w<710,narrow=w<440;
    const grid=layout(),all=grid.all;
    const nx=port?Math.max(...port.lengths):grid.nx,ny=port?port.tracks.length:grid.ny;
    const timers=R.timers,last=timers.length;
    const delays=[...timers,0].map((_,k)=>clockOf(k));
    const extent=live?deadline():Math.min(spanTicks(),Math.max(1,R.stop-R.start));
    const start=Math.max(t-extent,R.start);
    const info=scene={targets:[],tiles:[],events:[],faults:[],readers:[],launches:[],registers:[],seams:[],start,extent};
    const targets=info.targets,tiles=info.tiles;
    const charges=[],crosses=[],notes=[];
    const alive=timers.map(()=>[0,0]);
    const radius=R.d+1,angle=((lab?-10:ny>nx?67:-21)+yaw)*Math.PI/180;
    const C=Math.cos(angle),S=Math.sin(angle);
    const low=port?27:pin?25:19;
    const elevation=Math.sin(clamp(low+tilt,9,68)*Math.PI/180);
    const dx=Math.abs(nx*C)+Math.abs(ny*S),dy=(Math.abs(ny*C)+Math.abs(nx*S))*elevation;
    const left=port?(narrow?37:62):narrow?51:small?76:106;
    const right=port?(narrow?69:small?102:135):narrow?70:small?108:Math.min(w*.22,190);
    const room=w-left-right,lean=room*(pin ? .115 : .063);
    const unit=Math.min((room-lean-5)/dx,h*(port ? .43 : pin ? .31 : .39)/dy,h*(pin ? .53 : .29));
    const tall=unit*dy,top=(lab?58:42)+tall/2,bottom=h-(lab?48:37)-tall/2,H=bottom-top;
    const center=left+room/2;
    // Equal intervals between delay milestones keep Fine and L1 apart.
    // The history maps true elapsed time, with a soft log origin one
    // Fine dwell wide. The same transform applies to every x,y coordinate.
    const log=!live&&$("depthScale").value==="log";
    const logSpan=Math.log1p(extent/timers[0]);
    function depth(z){
      if(!live)return log?Math.log1p(z/timers[0])/logSpan:z/extent;
      const k=clamp(delays.findLastIndex(d=>d<=z),0,last-1);
      return (k+(z-delays[k])/timers[k])/last;
    }
    const guides=live?delays:log&&extent===deadline()?delays:
      Array.from({length:5},(_,k)=>Math.round(log?timers[0]*Math.expm1(k*logSpan/4):k*extent/4));
    info.guides=guides.map(z=>[z,depth(z)]);
    const project=(x,y,z)=>{
      const f=depth(z);
      return [center+(x*C-y*S)*unit+lean*(.5-f),top+(x*S+y*C)*elevation*unit+f*H];
    };
    // A historical event lives where the associated comparison ran. In
    // Live layers all levels are current registers: z only dates the
    // delayed geometry. Draw them on today's patch axes. Physical bank
    // ownership is shown in the separate bank strip and shifts by pitch.
    const pitch=2*radius;
    const quantum=n=>clamp(n,0,R.terminal);
    const now=quantum(t);
    const walk=z=>live?now:quantum(t-z);
    // Home columns include the gap between W4 and W5. In Lab the
    // physical cuts share their left edge but each row has its own period.
    const rowOf=y=>clamp(Math.floor(y+ny/2),0,ny-1);
    const X=(x,z,row)=>mod(x+3.5+stripPosition(row,walk(z))/pitch,stripLength(row))-nx/2;
    const P=lab?(x,y,z,row=rowOf(y))=>{
      const u=X(x,z,row),q=project(u,y+stripPosition(row,walk(z))%2/pitch,z);
      q.lab=u;q.period=stripLength(row);q.row=row;
      return q;
    }:project;
    if(lab){
      info.lab={pitch,now,origin:project(0,0,0),axis:[C*unit,S*unit*elevation],cuts:0,boundaries:[]};
      info.lab.strips=R.flyby.lengths.map((_,r)=>stripCounter(r,now));
    }
    // Split a line or convex face at the periodic edge in LAB space.
    // Clipping to a rectangle on screen would lose time and row position
    // when the camera turns. All inputs span < 3.5 columns on one lift.
    const lift=(q,n)=>[q[0]+n*unit*C,q[1]+n*unit*S*elevation];
    const meet=(a,b,f)=>[a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f];
    function pieces(points){
      if(!lab||points[0].lab==null)return [points];
      const {lab:x,period:len,row}=points[0];
      if(points.some(p=>p.row!==row))return [points];
      const other=points.find(p=>Math.abs(p.lab-x)>len/2);
      if(!other){
        // A ZZ joint on the exact cut belongs on both outer rails.
        if(points.length===2&&x===-nx/2&&points[1].lab===x)
          return [points,points.map(p=>lift(p,len))];
        return [points];
      }
      info.lab.cuts++;
      const period=x<(len-nx)/2?-len:len, edge=period<0?-nx/2:len-nx/2;
      const cross=(a,b)=>meet(a,lift(b,period),(edge-a.lab)/(b.lab+period-a.lab));
      if(points.length===2){
        const [a,b]=points,p=cross(a,b);
        return [[a,p],[lift(p,-period),b]];
      }
      const fragments=[[],[]];
      const side=p=>+(Math.abs(p.lab-x)>len/2);
      let prev=points.at(-1);
      for(const next of points){
        const j=side(next);
        if(j!==side(prev)){
          const p=j?cross(prev,next):cross(next,prev);
          fragments[0].push(p);
          fragments[1].push(lift(p,-period));
        }
        fragments[j].push(next);
        prev=next;
      }
      return fragments;
    }
    // Tessellate long histories before taking a shortest lift. Sample at
    // most two pitches apart, more finely near a logarithmic time origin.
    // The probe and drain extend vertically from the last physical cut.
    function sweep(a,b,draw){
      if(!lab||live){draw(a,b);return}
      while(a<b){
        const stride=log?clamp(1+Math.floor(a/4),1,2*pitch):2*pitch;
        const end=Math.min(b,a<t-now?t-now:a+stride);
        draw(a,end);
        a=end;
      }
    }
    const coord=i=>all.get(siteName(i));
    function pt(id,z,da=0,db=0){
      const [i,s,u,v]=decode(id),[x,y]=coord(i);
      const a=u===R.d?u+.5:u, b=2*v+(u+s)%2;
      if(port)return portLab.site(i,2*(s?b:u),2*(s?u:b),z,2*da,2*db);
      return P(x+(.5+(s?b:a)+da)/radius-.5,y+(.5+(s?a:b)+db)/radius-.5,z,stripRow(i));
    }
    const quad=(x,y,z,r=.465,row=rowOf(y))=>[
      P(x-r,y-r,z,row),P(x+r,y-r,z,row),P(x+r,y+r,z,row),P(x-r,y+r,z,row)];
    const seg=(a,b,col,width=1)=>{
      for(const [u,v] of pieces([a,b]))line(c,...u,...v,col,width);
    };
    function vector(a,b,col,width,size){
      const parts=pieces([a,b]);
      if(parts.length>1)line(c,...parts[0][0],...parts[0][1],col,width);
      const [u,v]=parts.at(-1);
      arrow(c,...u,...v,col,width,size);
    }
    const dash=(a,b,col,width=1,d=4)=>{
      c.setLineDash([d,d]);seg(a,b,col,width);c.setLineDash([]);
    };
    function poly(q,fill,stroke,weight=1){
      const parts=pieces(q);
      for(const polygon of parts){
        c.beginPath();
        for(const [x,y] of polygon)c.lineTo(x,y);
        c.closePath();
        if(fill){c.fillStyle=fill;c.fill()}
        if(stroke){c.strokeStyle=stroke;c.lineWidth=weight;c.stroke()}
      }
      return parts;
    }
    function ring(q,r,col,width=1.6){
      c.beginPath();c.arc(...q,r,0,Math.PI*2);c.strokeStyle=col;c.lineWidth=width;c.stroke();
    }
    function badge([x,y],label,col,size=11,background="#0a1d30ed"){
      const a=label.length*size*.625+8;
      box(c,x-a/2,y-size*.73,a,size*1.46,3,background);
      text(c,label,x,y+.3,col,size,"center",650);
    }
    // Keep the caption on the larger piece when a patch crosses the
    // periodic cut. Give its far fragment the same short slot label.
    function caption(x,y,z,slot,label,col,size,background){
      if(lab){
        const row=rowOf(y),len=stripLength(row),mid=(len-nx)/2;
        const center=X(x,z,row),off=Math.max(0,Math.abs(center-mid)+.465-len/2);
        if(off){
          const side=Math.sign(center-mid);
          const w=Math.abs(C)*unit;
          const primary=center-side*off/2;
          const mirror=mid+side*(off-len)/2;
          const centerAt=u=>project(u,y+stripPosition(row,walk(z))%2/pitch,z);
          const fits=s=>s.length*size*.625+7<(.93-off)*w;
          if(fits(label)||(.93-off)*w>=23)badge(centerAt(primary),fits(label)?label:slot,col,size,background);
          if(off*w>=23)badge(centerAt(mirror),slot,col,size,background);
          return;
        }
      }
      badge(P(x,y,z),label,col,size,background);
    }
    function note(q,title,detail,col,n,priority,sub=1){
      notes.push({q,title,detail,col,n,priority,sub});
    }
    function target(q,n,sub=1){targets.push({x:q[0],y:q[1],w:7,h:7,n,sub})}
    const portLab=port&&portVolume(port,{c,info,project,nx,ny,unit,extent,poly,badge,note,seg,dash});
    const bg=c.createLinearGradient(0,0,0,h);
    bg.addColorStop(0,"#132e45");bg.addColorStop(1,"#081928");
    c.fillStyle=bg;c.fillRect(0,0,w,h);
    c.lineJoin=c.lineCap="round";
    const font=narrow?10:small?11:12;
    text(c,live?"Δ TICKS":"TICKS AGO",12,17,dim,font,"left",650);
    const still=matchMedia("print").matches;
    const hint=port?(still?"Recorded RTL":"Drag to rotate"):still?(live?"LIVE LAYERS":log?"LOG TIME":"LINEAR TIME"):small?"Drag to rotate":"Drag to rotate   ·   Click a patch to focus";
    text(c,hint,w-14,17,dim,font,"right",500);
    if(!narrow)text(c,port?"LAB  ·  TWO-PANEL PORT":lab?"LAB":pin?skinTitle():R.attempts?"BOTH RINGS":"TAPE",center,17,fg,font,"center",700);
    function skinTitle(){return [...all.keys()].sort((a,b)=>P(...all.get(a),0)[0]-P(...all.get(b),0)[0]).join("   /   ")}

    // A guide at a physical depth identifies the cut through every tube.
    function guide(z,k){
      const f=depth(z),y=top+f*H;
      const edge=center+lean*(.5-f)-unit*dx/2;
      const col=k==null?dim:levels[k];
      const caption=k==null?z?"−"+word(z):"Now":planeName(k);
      const subtitle=k==null?(t-z<R.start?"":word(t-z)):z?"−"+z:"Now";
      dash([left-6,y],[edge+3,y],"#64859c75",1,3);
      dot(c,left-6,y,2.4,col);
      if(live&&!small&&t>=z)text(c,word(t-z),11,y+25,"#94b3c5",11,"left");
      text(c,caption,narrow&&lab?7:11,y-7,col,narrow&&lab?10:font+1,"left",700);
      if((!narrow||live)&&(!port||w>=620))text(c,subtitle,11,y+9,dim,font,"left");
      if(k!=null)targets.push({x:left/2,y,w:left/2,h:17,k});
      else if(t-z>=R.start)targets.push({x:left/2,y,w:left/2,h:17,n:t-z});
    }
    line(c,left-6,top,left-6,bottom,"#4a657b",1);
    guides.forEach((z,k)=>{if(Math.abs(H)>135||!k)guide(z,live?k:null)});
    if(lab&&!port){
      // An anchored ruler, independent of the arrival of a patch or
      // station instruction. The diamond follows the slot-zero origin.
      const x0=left+4,x1=w-right-4,y=40,p=(x1-x0)/nx;
      line(c,x0,y,x1,y,"#6e8fa9",1);
      for(let j=0;j<=nx;j++){
        const x=x0+j*p;
        line(c,x,y-3,x,y+4,"#7798ab");
        if(j<nx)text(c,j,x+p/2,y-6,R.pipeline&&j===7?fixedYInk:dim,font);
      }
      text(c,narrow?"PITCH":"LAB PITCH",10,y,dim,font,"left",600);
      {
        const counters=info.lab.strips;
        for(const r of [0,2]){
          const x=x0+p*counters[r].offset/pitch;
          shapes(c,x,y+(r?4:0),4,true,r?mint:purple);
        }
        // Show the full fabricated area, including the extra empty panels.
        for(const [r,len] of R.flyby.lengths.entries()){
          const x=-nx/2,y=-ny/2+r;
          for(let j=0;j<len;j++){
            const face=[[0,0],[1,0],[1,1],[0,1]].map(([dx,dy])=>project(x+j+dx,y+dy,0));
            poly(face,(r+j)%2?"#14304766":"#15364f66","#6085a155");
          }
          for(const cut of [x,x+len])seg(project(cut,y,0),project(cut,y+1,0),"#84e3c8bb",1.6);
        }
      }
    }
    if(!port&&!pin&&R.attempts&&unit>34){
      // W and D face one another at the inter-ring port.
      const edge=-nx/2;
      for(let i=0;i<4;i++){
        const p=project(edge,i-1.5,0);
        const col=toneOf(slots[i]);
        badge([p[0]-12,p[1]],slots[i],col,11);
      }
      seg(project(edge,0,0),project(lab?edge+2:-edge,0,0),"#aecadd9c",1.4);
    }


    const lives=R.life.map((p,i)=>({p,i})).filter(({p})=>
      all.has(p.slot)&&p.birth<=t&&endOf(p)>=t-extent);
    const hot=i=>siteName(i)===sight;
    const resourceInk=(name,ink)=>isTState(name)?tState:R.pipeline&&name==="Y+"?fixedYInk:ink;
    const snapshot=states.filter(([,s])=>s===pass);
    const occupied=new Set();
    for(const [k,,vs] of snapshot)for(let j=0;j<vs.length;j+=3){
      const id=vs[j],field=vs[j+1],age=vs[j+2];
      alive[k][+!!field]++;
      occupied.add(k+"/"+(id>>16));
      if(!coord(id>>16))continue;
      const z=live?delays[k]:0;
      info.registers.push({id,k,field,age,z});
      if(!field&&selected(k))charges.push([...pt(id,z),id,k,age]);
    }
    if(port)portLab.draw(lives);
    else drawGrid();

    // Original virtual camera and the four-strip lab camera.
    function drawGrid(){
      const order=([,[x,y]])=>(lab?X(x,0,rowOf(y)):x)*S+y*C;
      const skin=[...all.entries()].sort((a,b)=>order(a)-order(b));
      const faces=[];
      info.faces=faces;
      for(const {i,p} of lives){
        const [x,y]=coord(i),a=Math.max(0,t-endOf(p)),b=Math.min(extent,t-p.birth);
        const col=hot(i)?"#76e3d9":toneOf(p.slot);
        if(b>a){
          let near=quad(x,y,a),far;
          const wound=lab&&!live,lap=stripLength(stripRow(i))*pitch;
          sweep(a,b,(_,z)=>{
            far=quad(x,y,z);
            if(wound)c.globalAlpha=fade(z,lap);
            const faint=wound&&z>lap&&!hot(i);
            for(let j=0;j<4;j++){
              const k=(j+1)%4;
              if(!faint)poly([near[j],near[k],far[k],far[j]],col+(hot(i)?"07":"02"));
              seg(near[j],far[j],col+(hot(i)?"66":pin?"40":faint?"08":"1c"),hot(i)?1.15:.8);
            }
            near=far;
          });
          c.globalAlpha=1;
          poly(far,col+"06",col+"45");
        }
        if(p.birth>=t-extent&&p.birth<t&&p.prep)faces.push([i,b,false]);
        if(p.read&&p.end<=t)faces.push([i,a,true]);
      }


      // The physical seam is a wall in spacetime. The colored line on a
      // decoder cut uses both the join and split clocks, including grace.
      const contacts=R.contacts.filter(a=>a.start<=t&&a.stop+extent>=t&&
        (coord(a.a)||coord(a.b)));
      // Repeated laps can occupy almost the same pixels under log time.
      // Thin only background guides. Every marked event stays fully lit.
      function fade(z,lap){
        if(!lab||live)return 1;
        const gap=H*(depth(z)-depth(Math.max(0,z-lap)));
        return z<=lap?1:clamp(gap/36,.16,1);
      }
      function seamAt(a,z){
        const [x,y]=coord(a.a)||coord(a.b),off=coord(a.a) ? .5 : -.5;
        const row=rowOf(y);
        const at=r=>a.axis?P(x+r,y+off,z,row):P(x+off,y+r,z,row);
        return [at(-.45),at(.45),at(0)];
      }
      for(const a of contacts){
        const z0=Math.max(t-a.stop,0),z1=Math.min(t-a.start,extent);
        if(z1<=z0)continue;
        const [u,v]=seamAt(a,z0),col=base[a.axis];
        sweep(z0,z1,(lo,hi)=>{
          const [x,y]=seamAt(a,lo),[X,Y]=seamAt(a,hi);
          c.globalAlpha=fade(hi,stripLength(stripRow(a.a))*pitch);
          poly([x,y,Y,X],col+"11");
          seg(x,X,col+"54");seg(y,Y,col+"54");
        });
        c.globalAlpha=1;
        const [U,V]=seamAt(a,z1);
        seg(U,V,col+"54");
        seg(u,v,col+"54");
        if(t>=a.stop)seg(u,v,col,1.7);
      }
      function seamCut(a,k,z){
        const d=windowOf(a,k),solid=t>=d.start&&t<d.stop,link=t>=d.open&&t<d.close;
        const quantum=k===0&&t>=a.start&&t<a.stop;
        if(!(solid||link||quantum))return;
        info.seams.push({k,z,a,solid,link,quantum});
        const [u,v,q]=seamAt(a,z),col=base[a.axis];
        if(solid||quantum)seg(u,v,col,quantum?5:2.4);
        if(link&&(k!==0||!quantum)){
          c.save();c.translate(0,3);dash(u,v,purple,2,3);c.restore();
        }
        if(quantum&&unit>=47)badge(q,a.axis?"XX":"ZZ","#112238",11,col);
        if(!quantum&&link&&t>=a.stop&&(hot(a.a)||hot(a.b))&&selected(k)){
          note(q,planeName(k)+" link","Split +"+(t-a.stop),purple,a.stop,58);
        }
      }
      function siteGrid(x,y,z,col,full){
        if(unit/radius<(full?3.4:6))return;
        const r=clamp(unit/radius*.078,.65,1.75);
        for(let a=1;a<radius;a++)for(let b=1;b<radius;b++)
          dot(c,...P(x+a/radius-.5,y+b/radius-.5,z),r,col);
      }
      function card(i,x,y,z,k){
        const p=R.life[i],q=quad(x,y,z),hotSlot=hot(i);
        const col=hotSlot?"#93f6df":toneOf(p.slot);
        if(k>0){
          const lit=occupied.has(k+"/"+i);
          if(!selected(k))return;
          const tint=levels[k];
          poly(q,tint+(lit?"25":hotSlot?"12":"05"),tint+(lit?"d0":hotSlot?"95":"37"),lit?1.6:1);
          if(hotSlot||lit)siteGrid(x,y,z,lit?"#8fb9cb82":"#83a8c156",false);
          if(p.prep&&t<p.birth+2*z){
            dash(q[0],q[1],mint,1.65,3);
            if(hotSlot)note(q[1],planeName(k)+" prep",p.prep+" basis",mint,p.birth,51);
          }
          return;
        }
        const lift=clamp(unit*.035,1.5,7);
        c.save();c.translate(0,lift);poly(q,"#0d1c2d",col+"7a");c.restore();
        poly(q,hotSlot?"#1d515a":"#1e4056",col+(hotSlot?"ff":"bf"),hotSlot?2:1.25);
        siteGrid(x,y,0,"#a5c7d376",true);
        const role=labelAt(i,t);
        const fresh=p.prep==="Z"&&t>=p.birth&&blocks[instruction]?.layers?.some(l=>
          l.start<=p.birth&&p.birth<l.stop&&t<l.stop&&l.ops.some(o=>o[0]==="read"&&o[2]===p.slot&&o[3]==="Z"));
        const value=fresh?"Z+":role&&role!==p.slot?role:"";
        if(fresh&&unit>=38)note(P(x-.27,y-.32,0),p.slot+" · Z+","V"+p.slot[1]+" decoder",mint,p.birth,79);
        const label=p.slot+(value&&value.length<unit/10-2?" · "+value:"");
        if(lab&&unit>=22&&unit<36){
          caption(x,y,0,p.slot,p.slot,col,9);
        }else if(unit>=36){
          const mid=P(x,y,0);
          if(pin&&unit>118){
            badge(P(x-.29,y-.30,0),p.slot,fg,font+1);
            if(value)badge(mid,value,resourceInk(value,col),clamp(unit*.07,12,16));
          }else if(value==="T"&&unit>=50)caption(x,y,0,p.slot,p.slot+" · T","#122638",clamp(unit*.15,10,14),tState);
          else if(R.pipeline&&value==="Y+"&&unit>=50)
            caption(x,y,0,p.slot,p.slot+"·Y+","#122638",clamp(unit*.15,10,14),fixedYInk);
          else caption(x,y,0,p.slot,label,resourceInk(value,col),clamp(unit*.137,10,13));
        }
      }

      // A sliding read face really cuts off the corresponding physical tube.
      // Do not replace it with a persistent patch on the live tape.
      function boundary(i,z,read){
        const p=R.life[i], [x,y]=coord(i),col=read?rose:mint;
        const key=read?"M"+p.read:p.prep==="Z"?"|0⟩":"|+⟩",q=quad(x,y,z);
        poly(q,col+(hot(i)?"30":"1a"),col+(hot(i)?"f1":"ad"),hot(i)?1.9:1.1);
        if(hot(i)||pin){
          for(let a=-.36;a<.46;a+=.12)seg(P(x+a,y-.456,z),P(x+a,y+.456,z),col+"55",1.1);
        }
        const metered=read&&R.circuit==="parity"&&p.end===R.decisions.find(d=>d.kind==="PARITY")?.samples[R.direct?0:1];
        if(unit>45&&!(metered&&R.direct&&z===0))
          caption(x,y+(pin&&unit>90 ? .24 : 0),z,p.slot,p.slot+" "+key,col,font);
        if(hot(i)&&!metered)note(lab?P(x,y,z):q.reduce((a,b)=>a[0]>b[0]?a:b),p.slot+" "+key,word(t-z),col,t-z,91);
      }
      for(const [i,z,read] of faces)if(z>0)boundary(i,z,read);
      if(live){
        for(let k=last-1;k>0;k--){
          const z=delays[k];
          for(const {i,p} of lives){
            if(!(p.birth<=t-z&&t-z<endOf(p))&&!occupied.has(k+"/"+i))continue;
            card(i,...coord(i),z,k);
          }
          if(selected(k))for(const a of contacts)seamCut(a,k,z);
        }
      }
      for(const [slot,[x,y]] of skin){
        const points=quad(x,y,0);
        for(const fragment of pieces(points))tiles.push({slot,points:fragment});
        const now=lives.find(({p})=>p.slot===slot&&t<endOf(p));
        if(now)card(now.i,x,y,0,0);
        else{
          poly(points,"#1a384547","#7697b346");
          const px=lab?X(x,0,rowOf(y))+nx/2:0;
          if(unit>53&&(!lab||px>.25&&px<stripLength(rowOf(y))-.25))
            text(c,slot,...P(x,y,0),"#7d9aac",11);
        }
      }
      drawFixedY(c,(x,y)=>project(x-nx/2,y-ny/2,0),unit,info);
      for(const s of R.sources)if(s.t-s.rounds<=t&&t<s.t&&coord(s.i)){
        let [x,y]=coord(s.i);
        const fixed=R.pipeline&&s.kind==="Y",ink=fixed?fixedYInk:purple;
        // In Follow the Y site moves from the empty downstream runway
        // to the helper slot during the 16-round preparation.
        if(lab||fixed){const [dx,dy]=parkedAt(s.t,s.i);x+=dx/radius;y+=dy/radius}
        poly(quad(x,y,0,.465,stripRow(s.i)),fixed?"#2d503b":"#433960",ink,2);
        const label=s.kind==="Y"?"Y+":"T",q=P(x,y,0);
        info.launches.push({i:s.i,n:s.t,leftTicks:s.t-t,q});
        if(fixed)seg(P(x-.44,y+.38,0),P(x+.44-.88*(s.t-t)/s.rounds,y+.38,0),ink,3);
        const name=fixed&&unit>=58?siteName(s.i)+"·Y+":label;
        caption(x,y,0,label,name,resourceInk(label,fg),unit<36?10:12);
        note(q,siteName(s.i)+" launch",tickCount(s.t-t),ink,s.t-s.rounds,fixed?105:75);
      }
      for(const [i,z,read] of faces)if(z===0&&read)boundary(i,0,read);
      cultivation.overlay(c,(x,y)=>project(x-nx/2,y-ny/2,0),unit);
      info.bridges=drawBridges(c,(x,y)=>project(x-nx/2,y-ny/2,0),unit);
      for(const a of contacts)seamCut(a,0,0);
      // A Y reader occupies the patch at the capture cut and stays there
      // while the two vacated slots move past. Its station has no walking
      // checks of its own. Keep its display separate from live CA cells.
      for(const {i,t:n,rounds} of parkedReaders()){
        if(!coord(i))continue;
        const [u,v]=coord(i),[dx,dy]=parkedAt(n,i);
        const x=u+dx/radius,y=v+dy/radius,q=P(x,y,0),leftTicks=n+rounds-t;
        info.readers.push({i,n,leftTicks,q});
        const station=quad(x,y,0,.465,stripRow(i));
        if(!live&&t>n){
          const cut=quad(u,v,t-n);
          for(const j of [0,1,2,3]){
            const k=(j+1)%4;
            poly([station[j],station[k],cut[k],cut[j]],"#ff99c20d");
            seg(station[j],cut[j],"#ff99c29c");
          }
        }
        poly(station,"#4e2843",rose,2);
        seg(P(x-.44,y+.38,0),P(x-.44+.88*leftTicks/rounds,y+.38,0),rose,3);
        caption(x,y,0,"MY","MY",rose,font,"#351728");
        note(q,siteName(i)+" · MY",tickCount(leftTicks),rose,n,105);
        target(q,n);
      }
    }
    // Only recorded non-identity components of gate faults belong on the
    // tape. One gate fault can give several hits, or none at all.
    const ground=showFaults?faultWindow(live?t:start):[];
    const sparse=live||find(nav.hit,t+1)-find(nav.hit,start)<45;
    function drawFault(row){
      const [n,i,layer,op,,pauli]=row;
      const origin=coord(i);
      if(!origin)return;
      const [x,y]=origin,z=t-n,slot=siteName(i);
      const marks=faultSites(row).map(({u,v,pauli})=>({
        n,i,layer,op,pauli,q:port?portLab.site(i,u*2-1,v*2-1,z):P(x+u/radius-.5,y+v/radius-.5,z,stripRow(i))
      }));
      if(!marks.length)return;
      if(marks.length===2)seg(marks[0].q,marks[1].q,"#ffab74",2);
      const highlight=n===t||pin||sparse;
      const r=highlight?clamp(unit/radius*.53,5.7,9):3;
      for(const mark of marks){
        const q=mark.q;
        faultMark(c,...q,r,mark.pauli,n===t||sparse&&lab);
        target(q,n);
        info.faults.push(mark);
      }
      const burst=R.burst&&n===R.burst.t&&slot===R.burst.slot;
      const title=burst?"3 X faults · W5":pauli+(narrow?" · ":" fault · ")+faultRegion(row);
      const detail=word(n)+(narrow?"":" · "+op+"["+layer+"]");
      if(highlight||burst||hot(i))note(marks[0].q,title,detail,"#ffab74",n,
        n===t?106:burst?82:sparse&&slot===R.path?.slot?71:51);
    }

    function message(id,z,field,age,k,historic=false){
      if(!fields)return;
      const du=field===3?-1:1,dv=field===2?-1:1;
      const [u,v]=sectorIndex(id)?[dv,du]:[du,dv];
      const from=pt(id,z),to=pt(id,z,.52*u,.52*v);
      c.globalAlpha=historic ? .24 : .94-.32*age/timers[k];
      const col=["",purple,mint,rose][field];
      const split=lab&&Math.abs(to.lab-from.lab)>from.period/2;
      const dest=split?lift(to,Math.sign(from.lab-to.lab)*from.period):to;
      const len=Math.hypot(dest[0]-from[0],dest[1]-from[1]);
      if(len<3.5)seg(from,to,col,1.35);
      else vector(from,to,col,historic?1:1.65,Math.min(4.5,len*.52));
      c.globalAlpha=1;
    }
    function mark(id,q,kind,k,n,sub,mask){
      const col=color(id),s=sectorIndex(id),hotSlot=hot(id>>16);
      const fresh=n===t;
      const traced=id===R.path?.site&&n>=R.path.hit&&n<=R.path.exit;
      const r=fresh?5:pin||hotSlot||lab&&sparse?4:2.5;
      const when=word(n);
      if(kind==="in"){
        shapes(c,...q,r+1.5,s,"#081928");
        shapes(c,...q,r,s,col);
        // A charge may disappear on the same pass as its detection.
        // Retain the outline even if a cancellation lands on the hit.
        if(fresh||lab&&sparse)ring(q,r+(fresh?6:3),col+"ba",1.5);
        if(hotSlot||fresh||traced||lab&&sparse)
          note(q,sector(id)+" hit · "+mslot(id),when,col,n,fresh?103:traced?90:50,sub);
      }else if(kind==="up"){
        ring(q,r+2,purple,2);
        dot(c,...q,r-1,col);
        note(q,"↑ "+planeName(k+1),when,purple,n,fresh?103:traced?91:hotSlot?86:45,sub);
      }else if(kind==="cancel"||kind==="reject"){
        if(kind==="reject")timeoutMark(c,...q);
        else cancelMark(c,...q,r+1.5);
        note(q,kind==="reject"?"Timeout":"Cancel",when,rose,n,kind==="reject"?110:fresh?96:hotSlot?45:11,sub);
      }else{
        const exit=kind!=="tap";
        const radius=mask&&(fresh||sparse)?7:r+1.5;
        dot(c,...q,radius,"#092635");ring(q,radius,mint,mask?2:1.5);
        if(mask){
          for(const [u,v] of [[radius*.62,0],[0,radius*.62]])
            line(c,q[0]-u,q[1]-v,q[0]+u,q[1]+v,mint,1.7);
          if(fresh)ring(q,radius+4,mint+"a0");
        }
        const title=mask?"⊕ "+mask:planeName(k)+" exit";
        note(q,title,when,mint,n,mask?(fresh?112:traced?102:hotSlot?101:80):exit?44:17,sub);
      }
      if(hotSlot||kind!=="in"||lab)target(q,n,sub);
    }


    // History is the trace of actual execution, in tick order. All three
    // motion passes happen at the same tick. Only real post-pass charges
    // connect that tick to the next, so cancellations leave no ghost lines.
    const events=[],strands=[];
    info.crossings=[];
    for(let n=live?t:start;n<=t;n++){
      const row=rows.get(n);
      if(!row)continue;
      const [moves,registers,taps]=row,cut=n===t?pass:3;
      const counts=new Map(),z=t-n;
      if(!live&&n<t){
        for(const [k,b,vs] of registers)if(b===3&&selected(k)){
          for(let j=0;j<vs.length;j+=3){
            const id=vs[j],f=vs[j+1];
            if(!coord(id>>16))continue;
            if(!f)strands.push([id,pt(id,z),pt(id,z-1),k,n]);
            // Sample old message slices for legibility, but never thin
            // motion edges or the selected pass's registers.
            else if(hot(id>>16)&&n%Math.ceil(extent/7)===0)
              message(id,z,f,vs[j+2],k,true);
          }
        }
      }
      for(const [k,b,kind,src,dst,,mask] of moves){
        if(b>cut||!selected(k))continue;
        const id=dst<0?src:dst,where=live?delays[k]:z;
        if(!coord(id>>16))continue;
        const q=pt(id,where);
        if(dst>=0&&kind!=="up"){
          const key=[k,b,kind==="drift"?"d":"m",dst].join("/");
          if(!counts.has(key))counts.set(key,{id,k,b,q,count:0});
          counts.get(key).count++;
        }
        if(kind==="up"){
          if(live){
            const next=pt(id,delays[k+1]);
            vector(q,next,purple,2.4,6);
          }
          events.push([id,q,kind,k,n,b,mask]);
        }else if(kind==="in"&&k===0)events.push([id,q,kind,k,n,b,mask]);
        else if(dst<0){
          if(kind==="low"||kind==="high"){
            const d=kind==="low"?-1:1;
            const end=pt(src,where,sectorIndex(src)?0:d,sectorIndex(src)?d:0);
            vector(q,end,mint,2,4);
            events.push([id,end,kind,k,n,b,mask]);
          }else events.push([id,q,kind,k,n,b,mask]);
        }else if(src>=0&&src!==dst&&coord(src>>16)){
          const a=pt(src,where);
          if((src>>16)!==(dst>>16))info.crossings.push({src,dst,k,n,b});
          // At the edge of an unwrapped tape do not draw across six slots.
          if(lab||Math.hypot(a[0]-q[0],a[1]-q[1])<unit*1.6)
            strands.push([id,a,q,k,n,b||1]);
        }
      }
      for(const {id,k,b,q,count} of counts.values())if(count%2===0){
        events.push([id,q,"cancel",k,n,b,""]);
        if(n===t)crosses.push(id);
      }
      if(selected(0))for(const [,id,mask] of taps)if(coord(id>>16))
        events.push([id,pt(id,z),"tap",0,n,1,mask]);
    }
    for(const [id,a,b,k,n,sub] of strands){
      const focus=hot(id>>16),col=color(id);
      const weight=focus?3:1.7;
      c.globalAlpha=focus||n===t?1:.57;
      if(sub)vector(a,b,col,weight-1,Math.min(5,unit/radius*.35));
      else{
        seg(a,b,levels[k]+"65",weight+3);
        seg(a,b,col,weight);
      }
      c.globalAlpha=1;
      if(focus)target(b,n,sub||3);
    }
    for(const {id,k,field,age,z} of info.registers)
      if(field&&selected(k))message(id,z,field,age,k);
    info.events=events.map(([id,q,kind,k,n,sub,mask])=>({id,n,sub,kind,k,mask,q}));
    for(const row of ground)drawFault(row);
    if(lab&&(!port||R.pipeline))for(const m of cultivation.historyMarks(live?t:start)){
      const q=project(m.x-nx/2,m.y-ny/2,t-m.n);
      faultMark(c,...q,6,m.pauli,m.n===t);
      target(q,m.n);
      info.faults.push({...m,q});
      if(m.n===t||sparse)note(q,m.pauli+" fault · F"+m.panel,word(m.n)+" · layer "+m.k,"#ffab74",m.n,m.n===t?109:58);
    }
    for(const args of events)if(!args[6])mark(...args);
    for(const [x,y,id,k,age] of charges){
      const pt0=[x,y],s=sectorIndex(id),r=clamp(unit/radius*.38,5,10);
      const col=color(id);
      c.save();c.shadowBlur=14;c.shadowColor=col;
      shapes(c,x,y,r+2,s,"#0b1d2f");shapes(c,x,y,r,s,col);c.restore();
      ring(pt0,r+4,col+"b0",1.2);
      const title=planeName(k)+" · "+sector(id)+(narrow?"":" · "+mslot(id));
      note(pt0,title,(narrow?"":"age ")+age+"/"+timers[k],col,t,hot(id>>16)?105:60,pass);
    }
    // Committed writes must remain visible above a charge at the same
    // position. Only draw changes through the selected motion pass.
    for(const args of events)if(args[6])mark(...args);
    if(R.requests)feedback.annotate(note,port?portLab.feedbackPoint:P,all,extent);
    // Route direct labels outside the projection. Locations never move
    // during deconfliction, just the free ends of their leaders.
    const used=new Set(), labels=[];
    const gap=narrow?35:39,margin=35;
    for(const a of notes.sort((a,b)=>b.priority-a.priority||b.n-a.n)){
      const key=a.title+(a.n===t?"/"+a.detail:"");
      if(used.has(key)||a.priority<40&&labels.length>=3)continue;
      const capacity=Math.floor((h-margin-(lab?43:27))/gap)+1;
      if(labels.length>=Math.min(capacity,narrow?5:7))break;
      used.add(key);labels.push(a);
    }
    info.labels=labels;
    labels.sort((a,b)=>a.q[1]-b.q[1]);
    let prev=margin;
    for(let i=0;i<labels.length;i++){
      const a=labels[i],x=w-right+(narrow?1:6);
      const y=clamp(a.q[1],prev,h-(lab?43:27)-(labels.length-1-i)*gap);
      prev=y+gap;
      const bend=Math.max(a.q[0],x-18);
      seg(a.q,[bend,y],a.col+"9c",1);
      seg([bend,y],[x-5,y],a.col+"9c",1);
      if(a.col==="#ffab74")faultMark(c,x-5,y,4,"");
      else dot(c,x-5,y,2,a.col);
      const room=w-x-6;
      const size=Math.max(9,Math.min(font+1,room/(a.title.length*.62)));
      const caption=a.title.length*.61*size>room?a.title.slice(0,Math.floor(room/(size*.62))-1)+"…":a.title;
      text(c,caption,x,y-7,a.col,size,"left",680);
      const detailSize=Math.min(font,room/(a.detail.length*.62));
      text(c,a.detail,x,y+9,dim,detailSize,"left",550);
      targets.push({x:x+room/2,y,w:room/2+5,h:15,n:a.n,sub:a.sub});
    }
    const foot=port?(log?"Log":"Linear")+" · "+word(extent)+" ticks":
      live?(narrow?"Expanded delays":"One instant  ·  spacing expands short delays"):
      (log?"Log time":"Linear time")+(narrow?"":"  ·  "+word(extent)+" ticks");
    text(c,foot,12,h-15,dim,font,"left",500);
    const watch=port?("Round "+word(t)+"."+pass):sight+(pin?" · focus":"");
    text(c,watch,w-12,h-15,mint,font,"right",650);
    if(port)portLab.owners(w,h,total-h);
    const levelsBar=$("levels");
    if(levelsBar.children.length!==last+1){
      levelsBar.replaceChildren();
      for(let k=0;k<=last;k++){
        const b=document.createElement("button");
        b.onclick=()=>isolate(k);
        levelsBar.append(b);
      }
    }
    for(let k=0;k<=last;k++){
      const b=levelsBar.children[k];
      const busy=k<last?alive[k].some(Boolean):edges.some(e=>e[0]===k&&e[1]<=pass);
      b.textContent=planeName(k)+(busy&&k<last?" "+alive[k].join("/"):busy?" •":"");
      b.classList.toggle("alive",busy);
      b.setAttribute("aria-pressed",String(active===k));
      b.setAttribute("aria-label","Isolate "+plane(k)+(k<last?", "+alive[k][0]+" charges and "+alive[k][1]+" messages":""));
    }
    const idle=live&&!alive.some(a=>a.some(Boolean))&&!events.length&&!info.faults.length;
    $("spaceHint").textContent=R.pipeline&&lab?"Gold port · lime Y site":port?"Gold marks the fixed port · blue shows XX":idle?"No live charges or messages":lab?"F/W · 128 rounds per lap     D/V · 144":
      live||still?"Charges / messages across tape":"Click an event to rewind";
    face.setAttribute("aria-label",[$("heading").textContent,word(t),live?"Live layers":log?"History, log time":"History, linear time",
      port?"Four forward strips. Fixed port on panels 0 and 1. "+(port.joined?"XX active. ":"Quantum link off. ")+info.banks.map(a=>a.slot+" bank "+a.label).join(". "):lab?"Lab frame, independent strips":"Moving frame",
      ...(info.fixedY||[]).map(a=>"Y station "+slots[a.row]+"[7] "+a.mode),
      ...labels.map(a=>a.title+" "+a.detail)].join(". "));
    return {charges,crosses};
  }
  return {render,on,reset,write,configure,mode:()=>mode,get scene(){return scene}};
})();
