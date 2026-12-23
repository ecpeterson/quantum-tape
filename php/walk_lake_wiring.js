// The inset and the shared volume always show the same comparison.
// Gate lines are decoded from paired RTL control/target words. The calendar
// below them is the chart definition, overlaid with recorded sign commits.
function portDetail(s){
  const [c,w,h]=canvas("portZoom"),{p,P,n,frame}=s;
  const ink="#edf6ff",soft="#afcada",dark="#0b2031",grid="#395569",blue=base[1];
  const f=clamp(w/32,10,13),x0=16,cell=(w-2*x0)/(2*P);
  const tag=(v,x,y,color=ink,weight=600,align="left",size=f)=>text(c,v,x,y,color,size,align,weight);
  const edges=portEdges;
  const cx=frame?frame[2].flat():[];
  const commit=R.flyby.residents.find(([k])=>k===p.split+7);
  const step=n-p.join,lower=h*.55;
  const X=k=>x0+(k+.5)*cell;
  tag("FIXED PORT 0–1",x0,19,portGold);
  tag(frame?cx.length+" / "+edges.size+" CX links":"Quantum link off",w-x0,19,frame?blue:soft,600,"right");
  const seamY=lower*.48,th=Math.min(46,lower*.16),gap=lower*.084;
  const labels=p.ids.map(siteName);
  for(const i of [0,1]){
    const y=seamY+(i?gap:-gap-th),color=i?mint:purple;
    const x=s.origin(i+1,+labels[i][1]),len=P*s.lengths[i+1];
    for(const j of [0,1]){
      box(c,x0+j*P*cell,y,P*cell,th,2,"#162f45",grid);
      if(x>=2*P||x+P<=0||x+P<=j*P||x>=(j+1)*P)tag((i?"D":"W")+"["+j+"]",x0+(j+.5)*P*cell,y+th/2,soft,500,"center");
    }
    for(const u of [x,x-len]){
      const a=Math.max(0,u),b=Math.min(2*P,u+P);
      if(n<p.birth||n>=R.life[p.ids[i]].end||b-a<=0)continue;
      box(c,x0+cell*a,y,(b-a)*cell,th,3,i?"#19534e":"#4b3b72",color,1.5);
      const mid=x0+cell*(a+b)/2;
      if(b-a>5)tag(labels[i]+(b-a>10?" →":""),mid,y+th/2,color,750,"center");
    }
  }
  c.lineCap="round";
  for(const k of edges){
    const a=k|1,b=2*k+1-a,live=cx.includes(k);
    line(c,X(a),seamY-gap,X(b),seamY+gap,live?blue:grid,live?2.5:1.1);
    if(live)for(const [x,y] of [[a,-gap],[b,gap]])dot(c,X(x),seamY+y,2.4,ink);
  }
  const counts=frame?frame[1]:[0,0,0,0];
  tag("CX layers 1–4",x0,lower-15,soft);
  tag(counts.join("  ·  "),w-x0,lower-15,frame?blue:soft,700,"right");
  line(c,0,lower,w,lower,grid);
  const row=(h-lower)/7.1,origin=lower+row*1.98,L=58,right=w-23;
  // Every bar uses the same compressed clock. Empty seam intervals have
  // no solid bar, even while the corresponding message links are live.
  const Xtime=v=>L+(right-L)*Math.log1p(Math.max(v,0)/7)/Math.log1p((P+deadline())/7);
  tag("DECODER",x0,lower+row*.75);
  tag("Rounds from join · log",w-x0,lower+row*.75,soft,500,"right",f-1);
  for(const k of [0,1,2,3]){
    const y=origin+k*row;
    const d=windowOf({start:p.join,stop:p.split},k),A=v=>Xtime(v-p.join);
    const live=n>=d.open&&n<d.close;
    tag(plane(k),x0,y,live?ink:soft);
    line(c,L,y,right,y,grid,1);
    c.setLineDash([3,4]);
    line(c,A(d.open),y+2,A(d.close),y+2,live?mint:"#54867e",2.5);
    c.setLineDash([]);
    if(d.start<d.stop)line(c,A(d.start),y-3,A(d.stop),y-3,n>=d.start&&n<d.stop?base[0]:"#987c56",5);
    if(k===1&&commit&&n>=commit[0]){
      dot(c,A(commit[0]),y-3,6,base[0]);
      tag("⊕",A(commit[0]),y-3,dark,800,"center",12);
    }
  }
  for(const v of [0,16,55,179]){
    const x=Xtime(v);
    line(c,x,origin-row*.5,x,origin+row*3.55,"#8baabe55");
    tag("+"+v,x,origin+row*4,soft,500,"center",f-1);
  }
  if(step>=0&&step<=P+deadline()){
    const x=Xtime(step);
    line(c,x,origin-row*.5,x,origin+row*3.5,ink,1.5);
    dot(c,x,origin-row*.5,3.3,ink);
  }
  tag("━ seam",x0,h-13,base[0],600);
  tag("┄ messages",w*.31,h-13,mint,600);
  tag(commit&&n>=commit[0]?"⊕ XX sign":"",w-x0,h-13,base[0],650,"right");
  $("portZoom").setAttribute("aria-label","Round "+n+". "+cx.length+" active cross-module links. CX counts by layer "+counts.join(", ")+". "+(commit&&n>=commit[0]?"L1 toggled the XX sign at "+commit[0]+".":""));
}
