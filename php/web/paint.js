// A clipped drawing surface. Coordinates are columns and physical lanes,
// independent of the display scale. Circuit shapes never become DOM nodes.
function circuitCanvas(canvas,world,view){
  const ctx=canvas.getContext("2d");
  const width=canvas.clientWidth,height=canvas.clientHeight;
  const ratio=Math.min(2,globalThis.devicePixelRatio||1);
  const labelsWidth=width<580?63:87,top=32;
  // The stationary instruction lines have a screen-space margin. They do
  // not consume stations on the (separately zoomable) local time axis.
  const left=labelsWidth+(world.controls?Math.min(166,Math.round(width*.27)):0);
  if(canvas.width!==Math.round(width*ratio))canvas.width=Math.round(width*ratio);
  if(canvas.height!==Math.round(height*ratio))canvas.height=Math.round(height*ratio);
  ctx.setTransform(ratio,0,0,ratio,0,0);
  ctx.fillStyle="#fff";
  ctx.fillRect(0,0,width,height);
  // Fit the complete hardware even for 2,401 leaves. Zoom restores
  // sensible gate proportions before magnifying individual symbols.
  const w=width-left,h=height-top;
  const dx=Math.min(world.maxDX??68,Math.max(w/world.width,w/world.width*view.z));
  const dy=Math.min(88,Math.max(h/world.height,h/world.height*(view.zy??view.z)));
  const lo=(mid,span,n)=>Math.max(0,Math.min(n-span,mid-span/2));
  const start=lo(view.y,h/dy,world.height),x0=lo(view.x,w/dx,world.width);
  const gates=[],labels=[];
  ctx.save();
  ctx.beginPath();ctx.rect(left,top,w,h);ctx.clip();
  const viewport={ctx,left,labelsWidth,top,width,height,w,h,dx,dy,x0,start,gates,labels};
  return circuitSurface(viewport);
}

// A stack of compiled ribbons shares the viewport and hit list. Each
// ribbon paints with lane numbers local to its own compiler output.
function circuitSurface(viewport,offset=0,count=Infinity){
  const {ctx,left,labelsWidth,top,width,height,w,h,dx,dy,x0,start,gates,labels}=viewport;
  const surface=(at,n)=>circuitSurface(viewport,at,n);
  const origin=start-offset,x1=x0+w/dx;
  const y0=offset?Math.max(0,origin):origin,y1=Math.min(count,origin+h/dy);
  const X=x=>left+(x-x0)*dx,Y=y=>top+(y-origin)*dy;
  const worldX=i=>x0+(i-left)/dx,worldY=j=>origin+(j-top)/dy;
  const cols=(l,r)=>r>=x0-1&&l<x1+1,rows=(a,b)=>b>=y0-1&&a<y1+1;
  const scale=Math.min(dx,dy*.6);
  const detail=scale>=3;
  const font='Arial,sans-serif';
  function textLabel(x,y,text,color,size=11,align="center",bold=550,max=Infinity){
    ctx.fillStyle=color;
    ctx.textAlign=align;
    ctx.textBaseline="middle";
    ctx.font=(bold>=600?"bold ":"")+size+"px "+font;
    if(Number.isFinite(max))ctx.fillText(text,x,y,max);
    else ctx.fillText(text,x,y);
  }
  function rect(x,y,w,h,c){
    ctx.fillStyle=c;ctx.fillRect(x,y,w,h);
  }
  function band(x,y,w,h,c){
    if(cols(x,x+w)&&rows(y,y+h))rect(X(x),Y(y),w*dx,Math.max(.5,h*dy),c);
  }
  function stroke(a,b,u,v,c,size=1,dash=false){
    ctx.beginPath();ctx.strokeStyle=c;ctx.lineWidth=size;
    if(dash)ctx.setLineDash([3.5,2.5]);
    ctx.moveTo(a,b);ctx.lineTo(u,v);ctx.stroke();
    if(dash)ctx.setLineDash([]);
  }
  function wire(x,y,u,v,c,size=1,classic=false){
    if(!cols(Math.min(x,u),Math.max(x,u))||!rows(Math.min(y,v),Math.max(y,v)))return;
    stroke(X(x),Y(y),X(u),Y(v),c,size,classic);
  }
  function q(x,y,u,v,color){
    wire(x,y,u,v,color,detail?1.18:.74);
  }
  function c(x,y,u,v,b){
    const col=wiring.classical(b);
    wire(x,y,u,v,col,b?(detail?1.55:1.1):(detail?1:.58),true);
  }
  function dot(a,b,size,color,border=null){
    ctx.beginPath();ctx.arc(a,b,size,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();
    if(border){ctx.strokeStyle=border;ctx.lineWidth=1.5;ctx.stroke()}
  }
  function hotspot(x,y,r,label,bit){
    if(!label)return;
    const hit={x:X(x),y:Y(y),r:Math.max(4,r),label,bit,u:x,v:y+offset};
    gates.push(hit);
    return hit;
  }
  function symbol(x,y,op,color,label,isBit,value){
    if(!cols(x,x)||!rows(y,y))return;
    const a=X(x),b=Y(y);
    const size=Math.max(1.05,Math.min(18,scale*.68));
    if(size<5){
      rect(a-size/2,b-size/2,size,size,color);
    }else{
      const length=op.length>1?Math.min(dx*.87,size*1.6):size;
      if(isBit&&op.length===1)dot(a,b,size/2,color);
      else rect(a-length/2,b-size/2,length,size,color);
      if(size>=10){
        const word=({"⊕":"+","∧":"&","∨":"OR","Σ":"+","⌀":"∅"})[op]??op;
        textLabel(a,b+.3,word,"white",Math.min(12,size*.78),"center",660,length*.94);
        if(isBit&&value!=null&&dx>30){
          const xpos=a+length/2+4;
          rect(xpos-4,b-14,9,12,"#fff");
          textLabel(xpos,b-8,value,color,10,"center",700);
        }
      }
    }
    return hotspot(x,y,size/2,label,isBit?value:undefined);
  }
  const qgate=(x,y,op,color,label)=>symbol(x,y,op,color,label,false);
  const logic=(x,y,op,b,label)=>symbol(x,y,op,wiring.classical(b),label,true,b);
  function cx(x,a,b,color,label){
    if(!cols(x,x)||!rows(Math.min(a,b),Math.max(a,b)))return;
    q(x,a,x,b,color);
    const r=Math.max(.8,Math.min(7,scale*.27));
    dot(X(x),Y(a),Math.max(.7,r*.64),color);
    if(r<2)dot(X(x),Y(b),r,color);
    else{
      dot(X(x),Y(b),r,"white",color);
      const u=X(x),v=Y(b);
      stroke(u-r+1,v,u+r-1,v,color,1.25);
      stroke(u,v-r+1,u,v+r-1,color,1.25);
    }
    hotspot(x,a,r,label);hotspot(x,b,r,label);
  }
  function alert(x,y,label,selected=false){
    if(!cols(x,x)||!rows(y,y))return;
    const u=X(x),v=Y(y),r=Math.max(4.5,Math.min(14,scale*.5));
    dot(u,v,r+2,"#fff9e5",selected?"#a83e0c":"#d97138");
    dot(u,v,r,"#c24a10");
    if(r>=6)textLabel(u,v,"!","white",Math.min(14,r*1.7),"center",700);
    const marker=hotspot(x,y,r,label);
    if(marker)marker.fault=true;
    return marker;
  }
  // For a range of regular groups, visit only groups intersecting the
  // viewport, including spanning connections from an offscreen control.
  function each(start,count,step,fn){
    const i=Math.max(0,Math.floor((y0-start-1)/step));
    const limit=Math.min(count,Math.ceil((y1-start+1)/step));
    for(let j=i;j<limit;j++)fn(j,start+step*j);
  }
  function row(y,n,title,sub,active){
    labels.push({y:y+offset,n,title,sub,active});
  }
  function aim(x,y){
    if(x<x0||x>x1||y<y0||y>y1)return;
    const u=X(x),v=Y(y),r=Math.min(18,Math.max(7,scale*.58));
    stroke(u,top,u,height,"#7e55bd80",1.2,true);
    ctx.beginPath();ctx.arc(u,v,r,0,2*Math.PI);ctx.strokeStyle=focusColor;ctx.lineWidth=1.8;ctx.stroke();
  }
  const focusColor="#5a37c5";
  function finish(title,headers){
    ctx.restore();
    rect(0,0,left,height,"#f8f9fe");
    let last=-50;
    // Idle and live rows can paint in separate passes. Suppress crowded
    // labels in screen order so an idle row can't hide a live one above.
    labels.sort((a,b)=>a.y-b.y);
    for(const {y,n,title,sub,active} of labels){
      const a=Math.max(top,Y(y)),b=Math.min(height,Y(y+n+.65));
      if(b<=a)continue;
      const center=(a+b)/2;
      if(active)rect(0,a,left,b-a,"#e8e1ff");
      if(center<last+10&&!active)continue;
      last=center;
      const two=b-a>30&&sub;
      const brief=two||!sub||sub==="—"?title:title+"  "+sub.split(" →")[0];
      textLabel(8,center-(two?7:0),brief,active?focusColor:"#343f60",11,"left",660,labelsWidth-12);
      if(two)textLabel(8,center+8,sub,"#5a6784",10,"left",500,labelsWidth-12);
    }
    stroke(left,0,left,height,"#d7dceb");
    rect(0,0,width,top,"#edf1f8");
    for(const [from,to,heading] of headers){
      const a=Math.max(left,X(from)),b=Math.min(width,X(to));
      if(b<=a)continue;
      stroke(a,0,a,top,"#cdd5e6");
      if(b-a>=26)textLabel((a+b)/2,top/2,heading,"#314269",11,"center",620,b-a-8);
    }
    rect(0,0,left,top,"#2b2a4b");
    textLabel(labelsWidth/2,top/2,title,"#ffffff",11,"center",620,labelsWidth-8);
    stroke(left,top,width,top,"#d3dbeb");
  }
  return {dx,dy,x0,x1,y0,y1,X,Y,worldX,worldY,w,h,width,height,top,left,labelsWidth,detail,scale,
    cols,rows,each,wire,q,c,band,qgate,logic,cx,alert,aim,row,finish,gates,textLabel,stroke,rect,dot,hotspot,surface};
}

