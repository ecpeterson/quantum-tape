// §5.3, Figure 12, unrolled at the station clock. A row is a physical
// register, NOT a slot. The same hardware accepts a new word every tick.
// Columns order dependencies; they aren't equal-duration hardware layers.
const fabric = (()=>{
  const pitch=21, depth=19;
  const tile={H:[2,3,4],T:[5,6,7],"CS.a":[8,10,12],"CS.b":[8,9,12],meter:[1,1,1]};
  const line=path=>path==="meter"?"MR":path.split(".")[0];
  const stem=reg=>reg==="mem"?"q":reg;
  const isTick=(r,t,s)=>t>=s&&t-s<r.ticks;
  function layout(run){
    const {lanes:n,levels:L}=run;
    const rows=[],stations=[];
    let y=0;
    for(let s=0;s<run.width;s++){
      const station={s,top:y,rows:[]};
      const add=(path,open=false,gate=false,exit=false)=>{
        const row={s,path,open,gate,exit,y,idx:rows.length};
        rows.push(row);
        station.rows.push(row);
        y+=n+1;
      };
      add("mem");
      for(const [path,[start,act,stop]] of Object.entries(tile)){
        if(path==="T"&&run.pins!==17) continue;
        if(s>=start&&s<=stop)add(path,s===start,s===act,s===stop);
      }
      station.end=y;
      stations.push(station);
    }
    const enc=pitch*L,dec=depth*L;
    const init=7,move=init+enc+2,sw=move+3,op=sw+8;
    const round=x=>({x,cx:x+enc+2,m:x+enc+3,d:x+enc+4,out:x+enc+dec+6});
    const magic=round(op),cx1=magic.out+2,dagger=round(cx1+2),cx2=dagger.out+2;
    const X=round(cx2+3),Z=round(X.out+2);
    const output=L?Z.out+3:cx2+4, width=output+14;
    const headers=[[0,init,"Taps"],[init,move,"Prepare"],[move,op,"Route"],
      [op,cx1,"Operation · H / T / CS / MR"],[cx1,X.x,"CS · parity phase"]];
    for(const [p,label] of L?[[X,"X"],[Z,"Z"]]:[]){
      headers.push([p.x,p.d,label+" · Extract"],[p.d,p.out+2,label+" · Decode & repair"]);
    }
    headers.push([output,width,"Shift →"]);
    // Matching ports are the same physical net one clock later. H, T and
    // CS channels terminate at their exit switches. Memory closes the lap.
    for(const row of rows){
      if(!row.exit)row.next=stations[(row.s+1)%run.width].rows.find(b=>b.path===row.path).idx;
    }
    return {run,n,L,rows,stations,init,move,sw,op,magic,cx1,dagger,cx2,X,Z,
            output,width,height:y,headers};
  }

  function tick(grid,t){
    const run=grid.run;
    const used=grid.rows.map(row=>{
      const {s,path}=row, q=mod(t-s,run.width),owner=run.tracks[q]?.[t-q];
      const name=path==="meter"?"meter":stem(path)+q;
      const event=path==="meter"?owner?.meter:owner?.register===name?owner:owner?.parallel?.[name];
      return {...row,q,owner,name,event,live:!!owner};
    });
    // The missing arm of the very first and last controlled-S is a
    // freshly prepared edge register. It never survives to extraction.
    for(const [s,path,other] of [[10,"CS.a",9],[9,"CS.b",10]]){
      if(isTick(run,t,s)||!isTick(run,t,other))continue;
      const buddy=used[grid.stations[other].rows[0].idx];
      const row=used[grid.stations[s].rows.find(r=>r.path===path).idx];
      if(buddy.owner?.edge)Object.assign(row,{owner:buddy.owner,live:true,open:true,exit:true,
        q:buddy.q,name:"edge",event:buddy.owner.edge});
    }
    return used;
  }

  // Gate addresses within one 36-output decoder. Each output is an
  // independent fault location even when the drawing shares a column.
  function logicPoint(g,d,y,index){
    let node=Math.floor(index/36),k=index%36,level=0;
    for(let span=1;span<g.n;span*=7,level++){
      const count=g.n/(7*span);
      if(node>=count){node-=count;continue;}
      const base=d+depth*level, child=k<9?3*Math.floor(k/3):k<23?Math.floor((k-9)/2):
        k<30?k-23:k-29;
      const x=base+(k<9?1+k%3:k<23?6+(k-9)%2*2:k<30?10:11+(k-29));
      return {x,y:y+(node*7+child)*span+.69};
    }
  }
  function sitePoint(g,row,info){
    const {site,index,lane}=info;
    const bit=/^[xz]\./.test(site),magic=site.startsWith("tdg.")?g.dagger:g.magic;
    const p=bit?(site[0]==="x"?g.X:g.Z):magic;
    const task=site.replace(/^(x|z|t|tdg)\./,"");
    const anc=task==="magic"||task==="magic.encode"||task==="ancilla"||
      (task==="measure"&&row.path!=="meter")||(bit&&task.startsWith("prepare"));
    const y=row.y+.28+(lane??0)+(anc ? .41 : 0);
    if(task==="logic")return logicPoint(g,p.d,row.y-(row.path==="meter" ? .41 : 0),index);
    if(task.endsWith(".encode")){
      const start=anc?p.x:g.init;
      if(index<g.n) return {x:start,y};
      let offset=index-g.n;
      const gates=recordings.microscope.encoder;
      for(let stride=g.n/7,l=0;stride>=1;stride/=7,l++){
        const per=gates.reduce((a,b)=>a+b.length-1,0),num=per*g.n/(7*stride);
        if(offset>=num){offset-=num;continue}
        let out=offset%per;
        for(const [j,gate] of gates.entries()){
          out-=gate.length-1;
          if(out<0)return {x:start+pitch*l+1+j,y};
        }
      }
    }
    const sw=/^(mr|(?:enter|exit)\.(H|T|CS\.[ab]))(?:\.([12]))?$/.exec(site);
    if(sw)return {x:g.sw+(sw[2]==="CS.b"?3:0)+Number(sw[3]||3)-1,y};
    const xs={move1:g.move,move2:g.move+1,gate:row.path==="H"?g.op:p.out,
      prepare:bit?p.cx-1:g.move-1,magic:p.cx-1,cx1:g.cx1,cx2:g.cx2,
      ancilla:p.cx,couple:p.cx,extract:p.cx,measure:p.m,correct:p.out};
    return {x:xs[task]??g.op,y};
  }
  function cursor(g,row,step,hit){
    if(hit){
      const point=sitePoint(g,row,hit.info);
      if(point)return point;
    }
    const p=step?.k?g.Z:g.X, y=row.y+(step?.group??0)*7;
    const i=step?.i??0;
    switch(step?.stage){
      case "prepare":return {x:p.x+(g.L-1)*pitch+i,y:y+(step.gate?.[1]??0)+.69};
      case "couple":return {x:p.cx,y:y+i+.28};
      case "measure":return {x:p.m,y:y+i+.69};
      case "xor":return {x:p.d+1+i,y:y+3*step.row+.69};
      case "locate":{
        const node=step.nodes[step.level],span=7**step.level;
        const lane=(node.group*7+Math.max(0,node.syndrome-1))*span;
        return {x:p.d+step.level*depth+8,y:row.y+lane+.69};
      }
      case "repair":return {x:p.out,y:y+3.28};
      case "result":return {x:g.output-1,y:y+3.28};
      default:return {x:g.L?g.X.x-1:g.op,y:y+(g.L?3.28:.28)};
    }
  }
  return {layout,tick,line,pitch,depth,sitePoint,cursor,logicPoint};
})();
