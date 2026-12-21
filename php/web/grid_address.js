// §§6.3–6.4. Show the serial word as it arrives and the unary rails
// that it will drive at the latch. The trace includes the sentinel 0.
function gridAddressDiagram(run,e,tick){
  const n=run.side,half=e.bits.length/2,latch=e.tick+e.duration;
  const loading=tick<latch,h=226+22*Math.max(0,n-3);
  const off="#8791aa",color=b=>+b?aqua:off;
  const lead=(d,b)=>path(d,color(b),+b?2:1.55,"4 4");
  const pin=(x,y,b)=>dot(x,y,9,+b?aqua:"#eef1f8",color(b),1)+
    txt(x,y,b,+b?white:ink,12,650,"middle",true);
  const title=(x,s)=>txt(x,17,s,ink,13,650,"start");
  const gate=(x,y,s,w=40,d=18)=>box(x-w/2,y-d/2,w,d,4,"#f6f8fc","#c6cde0")+
    txt(x,y,s,ink,11.5,600);
  const bus=d=>path(d,purple,1.7,"4 4");
  const [x,y]=e.cell,changed=e.requested?.some((v,i)=>v!==e.cell[i]);
  const state=loading?"Latch at":"Latched at";
  let g=title(18,loading?"Loading address":"Address received")+title(160,state+" t"+latch)+
    title(302,loading?"Broadcast at t"+latch:"Column and row broadcasts")+
    title(762,"Cell ("+e.cell+") · taps");
  const X=i=>406+310*i/n,Y=j=>h-36-j*(h-141)/n;
  const center=k=>k?h-76:77;

  // Tick labels and pin values are the received, decoded stream. Faint
  // pins have not yet arrived. A bad word makes both comparisons use 0.
  for(let k=0;k<2;k++){
    const cy=center(k),size=half*26+12,word=e.bits.slice(k*half,(k+1)*half);
    for(let j=0;j<half;j++){
      const t=e.tick+k*half+j,b=word[j],v=cy+26*(j-(half-1)/2);
      g+=`<g opacity="${t>tick ? .36 : 1}">`+
        (t===tick?box(12,v-12,95,24,6,lilac,"#bcaef0"):"")+
        txt(22,v,"t"+t,t===tick?purple:dim,12,650,"start",true)+
        lead(`M96 ${v} H157`,b)+pin(87,v,b)+"</g>";
    }
    g+=box(157,cy-size/2,88,size,7,e.invalid?"#fff2eb":lilac,e.invalid?orange:"#b8a7f5")+
      txt(201,cy-9,word,e.invalid?orange:purple,13,600,"middle",true)+
      txt(201,cy+9,"xy"[k]+" = "+e.cell[k],ink,14,650);
  }
  g+=bus(`M245 ${center(0)} H266 V36 H${X(n)}`)+
    bus(`M245 ${center(1)} H294 M294 ${Y(n)} V${Y(0)}`);

  // One comparison per boundary. Crossing row and column broadcasts
  // stay independent. Highlight the unique cell bracketed by 10 twice.
  g+=box(X(x)+3,Y(y+1)+3,310/n-6,Y(0)-Y(1)-6,4,lilac,"#bbaef2");
  for(let j=0;j<=n;j++){
    const u=X(j),v=Y(j),c=e.columns[j],r=e.rows[j];
    g+=bus(`M${u} 36 V49 M294 ${v} H309`)+dot(u,36,2.6,purple)+dot(294,v,2.6,purple)+
      gate(u,57,j+" ≤ x")+gate(328,v,j+" ≤ y")+
      lead(`M${u} 66 V${Y(0)+6}`,c)+lead(`M348 ${v} H724`,r)+
      pin(u,82,c)+txt(u-13,82,"C"+j,dim,11,600,"end")+
      pin(375,v,r)+txt(364,v-7,"R"+j,dim,10,600,"end");
  }
  for(let i=0;i<n;i++)for(let j=0;j<n;j++){
    const selected=i===x&&j===y;
    g+=txt((X(i)+X(i+1))/2,(Y(j)+Y(j+1))/2,i+","+j,selected?purple:dim,12,selected?700:500);
  }

  // A cell can determine its role using just the four adjacent rails.
  const mid=h/2;
  for(const [k,bits] of [e.columns,e.rows].entries()){
    const cy=mid+(k?37:-37),i=e.cell[k],pair=bits.slice(i,i+2);
    for(let j=0;j<2;j++){
      const v=cy+(j?14:-14);
      g+=txt(757,v,"CR"[k]+(i+j),dim,12,600,"start")+
        lead(`M789 ${v} H811`,pair[j])+pin(789,v,pair[j]);
    }
    g+=gate(829,cy,"10?",36,42)+lead(`M847 ${cy} H857 V${mid+(k?7:-7)} H867`,pair==="10");
  }
  g+=gate(876,mid,"∧",19,34)+lead(`M886 ${mid} H904`,1)+pin(904,mid,1);
  const caption=e.invalid?"Invalid word · fallback to (0,0) · no remote access":
    changed?"Requested ("+e.requested+") · decoded ("+e.cell+")":
    `Sentinel wires C${n} and R${n} are fixed at 0.`;
  g+=txt(18,h-13,loading?"Later bits are faint.":"Complete word held.",dim,12,550,"start")+
    txt(485,h-13,caption,e.invalid||changed?orange:dim,12,550)+
    txt(832,h-13,x||y?"Address match":"Primary only",purple,12,650);
  return `<svg xmlns="http://www.w3.org/2000/svg" width="100%" viewBox="0 0 920 ${h}" role="img" `+
    `aria-label="Serial address ${e.bits}, latch at tick ${latch}. ${caption} Cell ${e.cell}.">${g}</svg>`;
}
