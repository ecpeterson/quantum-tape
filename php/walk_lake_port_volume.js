// Physical chart for the shared spacetime renderer. Only the envelopes
// interpolate. Check positions, gates, charges and faults use dated samples.
function portVolume(s,{c,info,project,nx,ny,unit,extent,poly,badge,note,seg,dash}){
  const {P,tracks}=s, byAge=new Map([[0,s]]);
  const geom=z=>{
    if(!byAge.has(z))byAge.set(z,bellPort.geometry(t-z));
    return byAge.get(z);
  };
  const point=(r,x,y,z)=>project(x-nx/2,r+y-ny/2,z);

  const col=r=>r<2?purple:mint;
  const pair=new Set(R.flyby.apertures.flatMap(p=>p.ids));
  const small=unit<44, font=clamp(unit*.21,9,13);
  // A message glyph or motion arrow can point past a physical edge.
  // Project its tip as a displacement on the originating row.
  function site(i,x,y,z,dx=0,dy=0){
    const [r,u,v]=geom(z).address(i,x,y);
    const q=point(r,(u+.5+dx)/P,(v+.5+dy)/P,z);
    q.row=r;q.period=tracks[r].len;q.lab=(u+.5+dx)/P-nx/2;
    q.at=[r,u,v];
    return q;
  }
  function feedbackPoint(x,y,z){
    // Feedback annotations refer to long-strip logical slot centers.
    const r=Math.round(y+1.5),j=Math.round(x+3);
    const g=geom(z),u=g.origin(r,j)/P+.5+x+3-j;
    return point(r,mod(u,g.lengths[r]),y+2-r,z);
  }

  // A slice is a list of intervals [row, left, right]. Use the unrolled
  // pitch containing 'sample' to choose both endpoints. This keeps the
  // two faces on the same side of a periodic cut even at an exact wrap.
  function slice(i,z,sample=z){
    const {n,origin}=geom(z),r=stripRow(i),j=+siteName(i)[1];
    const mid=clamp(t-sample,0,R.terminal);
    const N=s.lengths[r];
    const a=origin(r,j)/P, center=mod(a+(mid-n)/P,N);
    const left=center+(n-mid)/P;
    return center<=N-1?[[r,left,left+1]]:
      [[r,left,N],[r,0,left+1-N]];
  }
  const quad=([r,a,b],z,y=.09)=>[
    point(r,a,y,z),point(r,b,y,z),point(r,b,1-y,z),point(r,a,1-y,z)
  ];
  function sweep(i,lo,hi,draw){
    while(lo<hi){
      const n=t-lo,step=n>R.terminal?n-R.terminal:mod(n-1,P)+1;
      const z=Math.min(hi,lo+step,lo+1+Math.floor(lo/3));
      const mid=(lo+z)/2;
      const a=slice(i,lo,mid),b=slice(i,z,mid);
      a.forEach((p,j)=>draw(p,b[j],lo,z));
      lo=z;
    }
  }
  function tubes(lives){
    for(const {i,p} of lives){
      const lo=Math.max(0,t-endOf(p)),hi=Math.min(extent,t-p.birth);
      const bell=pair.has(i),lit=bell||p.slot===sight,color=col(stripRow(i));
      sweep(i,lo,hi,(a,b,u,v)=>{
        const q=quad(a,u),Q=quad(b,v);
        const fade=v>144&&!lit;
        for(let j=0;j<4;j++){
          const k=(j+1)%4;
          if(lit&&j%2===0)poly([q[j],q[k],Q[k],Q[j]],color+(bell?"0a":"06"));
          seg(q[j],Q[j],color+(bell?"87":lit?"55":fade?"0c":"26"),lit?1.12:.8);
        }
      });
      const faces=[];
      if(hi>lo)faces.push([hi,p.birth===t-hi&&p.prep?mint:color+"55"]);
      if(p.read&&p.end<=t){
        faces.push([lo,rose]);
        const [r,a,b]=largest(slice(i,lo));
        note(point(r,(a+b)/2,.5,lo),p.slot+" · M"+p.read,word(p.end),rose,p.end,65);
      }
      for(const [z,ink] of faces)for(const v of slice(i,z))poly(quad(v,z),ink.slice(0,7)+"10",ink);
    }
  }
  function largest(parts){return parts.reduce((u,v)=>v[2]-v[1]>u[2]-u[1]?v:u)}
  function seam(a,[r,x,y],z){
    return a.axis?[point(r,x,1,z),point(r,y,1,z)]:
      [point(r,y,.08,z),point(r,y,.92,z)];
  }
  function joins(live){
    for(const a of R.contacts){
      if(a.start>t||a.stop<t-extent)continue;
      const ink=base[a.axis];
      if(live){
        if(t>=a.stop)continue;
        info.seams.push({a,k:0,z:0,quantum:true});
        const parts=slice(a.a,0);
        for(const part of a.axis?parts:parts.slice(-1)){
          const [u,v]=seam(a,part,0);
          seg(u,v,ink,4);
          if(pair.has(a.a)&&pair.has(a.b)&&unit>49)
            badge([(u[0]+v[0])/2,(u[1]+v[1])/2],"XX","#112238",10,ink);
        }
      }else{
        const lo=Math.max(t-a.stop,0),hi=Math.min(t-a.start,extent);
        sweep(a.a,lo,hi,(p,q,u,v)=>{
          // A wrapped ZZ boundary is the leading edge only.
          if(!a.axis&&p[2]===tracks[p[0]].len&&q[2]===p[2])return;
          const [l,r]=seam(a,p,u),[L,U]=seam(a,q,v);
          poly([l,r,U,L],ink+"13");
          seg(l,L,ink+"75");seg(r,U,ink+"75");
          if(u===lo&&t>=a.stop)seg(l,r,ink,2.2);
        });
      }
    }
  }
  function skin(){
    for(const [r,tr] of tracks.entries()){
      for(let j=0;j<tr.len;j++){
        const edge=(r===1||r===2)&&j<2;
        poly(quad([r,j,j+1],0,.025),edge?"#245071":"#17334ad9",edge?"#6293b0":"#52758d",edge?1.6:.8);
        if(!r||r===3&&!(R.pipeline&&j===7)){
          const q=point(r,j+.5,r===3?1.28:-.28,0);
          text(c,j,...q,"#b5cddb",font);
        }
      }
      const q=point(r,0,.5,0);
      badge([q[0]-12,q[1]],tr.name,col(r),font);
    }
    for(const [r,tr] of tracks.entries())for(const tile of tr.tiles||[]){
      const {id,x}=tile;
      if(id==null){
        c.setLineDash([3,3]);
        for(const y of [x,x-tr.len]){
          const a=Math.max(0,y),b=Math.min(tr.len,y+1);
          if(b-a>.05)poly(quad([r,a,b],0),null,"#53748b",1.15);
        }
        c.setLineDash([]);
      }
    }
    // A patch is named just once, on its largest component.
    for(const tr of tracks)for(const {id,slot} of tr.tiles||[]){
      if(id==null)continue;
      const parts=slice(id,0),big=largest(parts),bell=pair.has(id);
      for(const p of parts){
        const [r,a,b]=p;
        if(b<=a)continue;
        const ink=col(r),m=Math.min(.024,(b-a)/5);
        const face=quad([r,a+m,b-m],0);
        poly(face,bell?r<2?"#654e94":"#206359":r<2?"#36375c":"#194744",ink+(bell?"ff":"b3"),bell?1.9:1.15);
        info.tiles.push({slot,row:r,start:a,stop:b,points:face});
        if(!small)for(let j=1;j<P-1;j+=2){
          const [lane,x]=s.address(id,j,1);
          if(lane!==r||x/P<a||x/P>=b)continue;
          for(let k=1;k<P-1;k+=2)dot(c,...point(r,(x+.5)/P,(k+s.n%2+.5)/P,0),.7,"#b5e8ff80");
        }
      }
      const [r,a,b]=big;
      const value=labelAt(id,t);
      const yState=R.pipeline&&value==="Y+";
      const label=(value==="T"||yState)&&unit>58&&b-a>.72?slot+"·"+value:slot;
      const q=point(r,(a+b)/2,.5,0);
      if(unit>=30)badge(q,label,isTState(value)?tState:yState?fixedYInk:bell?fg:col(r),font);
      else text(c,slot,...q,fg,Math.min(9,unit*.47),"center",650);
    }
    const at=(x,y)=>project(x-nx/2,y-ny/2,0);
    info.bridges=drawBridges(c,at,unit,true);
    if(R.pipeline) cultivation.overlay(c,at,unit);
    drawFixedY(c,at,unit,info);
    // A reader may have kind "Y" too. Determine direction by the cut,
    // then keep its physical footprint still until the result arrives.
    const stations=[...R.sources.filter(a=>a.t-a.rounds<=t&&t<a.t),...parkedReaders()];
    for(const {i,t:n,kind,rounds} of stations){
      const parts=slice(i,t-n),[r,a,b]=largest(parts),q=point(r,(a+b)/2,.5,0);
      const read=t>=n, fixed=R.pipeline&&kind==="Y";
      const ink=read?rose:fixed?fixedYInk:purple,leftTicks=n+(read?rounds:0)-t;
      const name=read?"MY":kind==="Y"?"Y+":kind;
      for(const p of parts)poly(quad(p,0),read?"#532d46":fixed?"#2d503b":"#493962",ink,2);
      (read?info.readers:info.launches).push({i,n,leftTicks,q});
      if(R.pipeline){
        const fraction=read?leftTicks/rounds:1-leftTicks/rounds;
        seg(point(r,a+.06,.84,0),point(r,a+.06+.88*fraction,.84,0),ink,3);
        note(q,siteName(i)+(read?" · MY":" launch"),tickCount(leftTicks),ink,read?n:n-rounds,105);
      }
      badge(q,R.pipeline&&unit>=58?siteName(i)+"·"+name:name,isTState(kind)?tState:ink,font);
    }
  }
  function banks(){
    info.banks=s.routes.filter(route=>R.life[route.id].birth<=t&&t<endOf(R.life[route.id])+deadline()).map(({owner,id})=>{
      const {r,col:x,label}=owner,ink=col(r);
      const upper=r===1;
      const y=upper ? .04 : .96,j=upper ? .15 : -.15;
      const ps=[[.08,y+j],[.08,y],[.92,y],[.92,y+j]].map(([u,v])=>point(r,x+u,v,0));
      for(const [color,width] of [["#091e30",5],[ink,2.6]])
        for(let k=1;k<4;k++)seg(ps[k-1],ps[k],color,width);
      return {r,x,label,slot:siteName(id)};
    });
  }
  function draw(lives){
    info.lab.lengths=tracks.map(a=>a.len);
    tubes(lives);
    joins(false);
    skin();
    joins(true);
    banks();
  }
  // Space here is hardware address. Use recorded ownership and handoff
  // times rather than rounding a patch center to the nearest panel.
  function owners(w,top,h){
    const tiny=w<470,f=tiny?10:12;
    box(c,0,top,w,h,0,"#0a1d2f");
    if(!info.banks.length){
      text(c,"No active Bell transfer",w/2,top+h/2,dim,f);
      return;
    }
    const left=tiny?57:90,width=Math.min(36,(w-left-(tiny?49:146))/10);
    for(const {owner,side:i,last,id} of s.routes){
      const name=siteName(id),ink=i?mint:purple,y=top+h*(.28+.44*i);
      if(!info.banks.some(a=>a.slot===name))continue;
      const labels=Array.from({length:s.lengths[i+1]},(_,j)=>j);
      text(c,name+" bank",8,y,ink,f,"left",700);
      const k=owner.col;
      labels.forEach((label,j)=>{
        const x=left+width*j,on=k===j;
        box(c,x,y-10,width-2,20,3,on?ink:"#1b394e");
        text(c,label,x+width/2-1,y,on?"#082435":dim,f,"center",on?800:550);
      });
      const move=s.n<R.terminal?[s.n+P-s.n%P]:null;
      const just=last&&last[0]===s.n&&last[2]!==last[3];
      const status=just?"Moved":move?(tiny?"+":"Moves in ")+(move[0]-s.n)+(tiny?"":move[0]-s.n===1?" tick":" ticks"):"";
      text(c,status,Math.min(w-6,left+width*10+131),y,just?ink:dim,f,"right",600);
    }
  }
  return {site,draw,feedbackPoint,owners};
}
