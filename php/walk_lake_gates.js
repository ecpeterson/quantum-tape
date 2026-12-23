// Decode the recorded physical command bus, with no reconstruction from
// patch labels, shot outcomes, camera positions or syndrome data.
const gateDisplay=(()=>{
  const panel=$("gatePanel"), plot=$("gateCanvas");
  let layer=0, picked=null, sites=[];
  const labels=["0 · Reset","1","2","3","4","5 · Read"];
  const names=["off","idle","RZ","RX","MZ","MX","CX control","CX target",
    "raw T","H","C_XYZ","C_ZYX","√X","√X†","CZ"];
  const describe=code=>code===24?"T":code===25?"T†":names[code<6?code:code<10?6:code<14?7:Math.min(14,code-6)];
  const buttons=labels.map((name,k)=>{
    const b=document.createElement("button");
    b.textContent=name;
    b.onclick=()=>{cultivation.pause();layer=k;redraw()};
    $("gateLayers").append(b);
    return b;
  });
  function configure(link){
    panel.hidden=!R.gateBus;
    layer=clamp(Number(link.get("gates"))|0,0,5);
    panel.open=!!R.gateBus&&link.has("gates");
    picked=null;
  }
  function write(hash){
    if(panel.open&&!panel.hidden)hash.set("gates",layer);
  }
  panel.ontoggle=()=>{if(t!=null&&R.gateBus?.tape){draw();updateLink()}};
  async function bytes(s){
    const compressed=Uint8Array.from(atob(s),v=>v.charCodeAt(0));
    return new DataView(await new Response(new Blob([compressed]).stream()
      .pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
  }
  function load(bus){
    if(bus)return bus.ready??=Promise.all([bus.rows,bus.index,bus.panels].map(bytes)).then(data=>bus.tape=data);
  }
  plot.onclick=e=>{
    const bounds=plot.getBoundingClientRect(),dist=p=>Math.hypot(e.clientX-bounds.left-p.u,e.clientY-bounds.top-p.v);
    const near=sites.reduce((best,p)=>!best||dist(p)<dist(best)?p:best,null);
    picked=near&&dist(near)<15&&near.site!==picked?near.site:null;
    draw();
  };
  function draw(){
    if(!R.gateBus)return;
    const stopped=t>=R.terminal;
    $("gateRound").textContent=stopped?"Walking stopped":"RTL · 34 physical panels · round "+word(t)+" · six layers";
    if(!panel.open||!R.gateBus.tape)return;
    const [rows,ix,data]=R.gateBus.tape;
    const [c,w,h]=canvas("gateCanvas"),p=2*R.d+2,n=p*p/2;
    const lengths=R.gateBus.lengths;
    const width=Math.max(...lengths);
    const sx=(w-34)/(width*p), sy=(h-30)/(4*p);
    const r=Math.min(sx,sy)*.41;
    const X=x=>27+(x+.5)*sx, Y=y=>22+(y+.5)*sy;
    const frame=j=>stopped?0:rows.getUint16(2*(j*R.terminal+t),true);
    let crossings=0;
    const counts=new Map();
    sites=[];
    buttons.forEach((b,k)=>{
      b.textContent=cultivation.active()?String(k):labels[k];
      b.setAttribute("aria-pressed",k===layer);
    });
    for(let i=0;i<width;i++)text(c,String(i),X((i+.5)*p-.5),10,"#95bdd3",12);
    let a=0;
    for(let j=0;j<4;j++)for(let i=0;i<lengths[j];i++,a++){
      c.fillStyle=(i+j)%2?"#132b40":"#102639";
      c.fillRect(X(i*p-.5),Y(j*p-.5),p*sx,p*sy);
      if(j===2)
        line(c,X(i*p-.5),Y(2*p-.5),X((i+1)*p-.5),Y(2*p-.5),
             i<2?"#ffd48a9c":"#081421",i<2?2:4);
      if(!i)text(c,slots[j],10,Y((j+.5)*p-.5),"#95bdd3",12);
      if(stopped)continue;
      const block=ix.getUint16(2*((frame(j)*6+layer)*width+i),true);
      for(let q=0;q<n;q++){
        const code=data.getUint8(n*block+q);
        if(!code)continue;
        const y=j*p+Math.floor(q/(p/2)),x=i*p+2*(q%(p/2))+y%2;
        const u=X(x),v=Y(y),name=describe(code);
        const dir=code>=20&&code<=23?code-20:code>=6&&code<=13?(code-6)%4:-1;
        const dx=dir&1?1:-1,dy=dir>=2?1:-1;
        const peer=dir<0?"":" ↔ ("+mod(x+dx,lengths[j]*p)+", "+(y+dy)+")";
        sites.push({u,v,code,site:n*a+q,label:slots[j]+i+" · ("+x+", "+y+") · "+name+peer});
        if(code!==1&&!(code>=10&&code<=13)&&!(code>=20&&dir>=2)){
          const k=code>=6&&code<=9?"CX":name;
          counts.set(k,(counts.get(k)||0)+1);
        }
        const color=code===1?"#537083":code<=3?mint:code<=5?rose:code<=13?base[1]:base[0];
        // Only the two-panel W–D gap counts as an inter-module link.
        const across=dir>=0&&Math.max(y,y+dy)===2*p;
        if(across&&dy>0)crossings++;
        if(dir>=0)line(c,u,v,X(x+dx*.5),Y(y+dy*.5),across?"#ffd48a":color,across?3:1.3);
        if(code===1||code>=6&&code<=9){dot(c,u,v,code===1?1.1:r*.71,color);continue}
        c.save();c.translate(u,v);c.lineWidth=1.45;c.strokeStyle=color;c.fillStyle=color;
        if(code===4||code===5||code>=14)c.rotate(Math.PI/4);
        if(code>=14)c.fillRect(-r*.68,-r*.68,1.36*r,1.36*r);
        else if(code===4||code===5)c.strokeRect(-r*.74,-r*.74,1.48*r,1.48*r);
        else {c.beginPath();c.arc(0,0,r,0,Math.PI*2);c.stroke()}
        if(code===3||code===5||code>=10&&code<=13){
          line(c,-r,0,r,0,color,1.15);line(c,0,-r,0,r,color,1.15);
        }
        c.restore();
      }
    }
    if(R.pipeline){
      c.strokeStyle=fixedYInk;c.lineWidth=1.5;
      for(const j of [2,3])c.strokeRect(X(7*p-.5),Y(j*p-.5),p*sx,p*sy);
      text(c,"Y",X(7*p),10,fixedYInk,12);
    }
    panel.dataset.crossings=String(crossings);
    const pick=sites.find(s=>s.site===picked);
    if(pick){c.strokeStyle=fg;c.lineWidth=1.3;c.beginPath();c.arc(pick.u,pick.v,r+3,0,Math.PI*2);c.stroke()}
    $("gateCount").textContent=stopped?"No instructions":[...counts].map(([k,v])=>word(v)+" "+k).join(" · ")||"Idle";
    $("gateDetail").textContent=stopped?"Stationary diagnostic · no physical walk":pick?.label||
      (picked==null?"Lab frame · "+word(sites.length)+" active sites · "+word(sites.filter(s=>s.code===1).length)+" idle · "+crossings+" W–D CX":"Selected site is off");
  }
  return {configure,write,load,draw,describe,get layer(){return layer},set layer(k){layer=k}};
})();
