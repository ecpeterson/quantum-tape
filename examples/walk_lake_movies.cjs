// Render the actual local replay canvases. The movie adds captions and holds
// at transitions. Every frame names the recorded physical tick on screen.
// From the repository root after building walking-lake.html, run
// node examples/walk_lake_movies.cjs handoff bell-wide-frames
// node examples/walk_lake_movies.cjs compare bell-compare-frames
// Omit the last argument for stills. Encode the numbered PNGs at 20 fps.
const {chromium}=require('playwright');
const {pathToFileURL}=require('node:url');
const fs=require('node:fs');
const mode=process.argv[2]||'handoff', output=process.argv[3], movie=!!output;
if(!['handoff','compare'].includes(mode)||movie&&!/^[a-z0-9_-]+$/i.test(output))
  throw Error('Expected handoff or compare and an optional new build directory name');
const compare=mode==='compare',W=1152,H=compare?1488:720, height=compare?613:558;
const scale=movie?(compare?1.25:5/3):1;
const chapters=[
 [200256,200584,9,'Open the port','F0 holds the accepted T state. The two rings prepare the Bell path.'],
 [200584,200681,3,'Prepare two Bell pairs','ZZ on W6–W0 and XX on W5–D5 run alongside the computer’s D0–V0 joint.'],
 [200681,200689,1,'Watch the inter-ring seam','Two Z-check charges appear on opposite sides of the W5–D5 seam.'],
 [200689,200696,1,'A crossing on Fine','One charge crosses from W5 to D5. The pair cancels there.'],
 [200696,200912,6,'Prepare two Bell pairs','The factory and computer stay joined at W5–D5 through tick 200,911.'],
 [200912,201240,7,'Split and wait','The quantum seams close. The delayed links remain open briefly.'],
 [201240,201568,6,'Project onto the Bell basis','XX joins F0–W0 while ZZ joins W5–W6. Both Bell projections run on the factory ring.'],
 [201568,202224,13,'Split the projection seams','The two projections have finished. Both rings keep walking.'],
 [202224,202552,13,'Continue the computer operation','The computer reads D0 in Z as its parity computation proceeds.'],
 [202552,203109,17,'Prepare the final readouts','D0 returns. Four factory patches await destructive readout.'],
 [203109,203113,1,'Follow W5','Now advancing one tick per frame. Watch the W5 column.'],
 [203113,203114,1,'Three added X faults','The orange hexagons mark three deliberate errors on adjacent W5 data sites.'],
 [203114,203121,1,'A single detection','The three errors leave one Z-check charge on W5.'],
 [203121,203133,1,'Promotion to L1','The charge outlives Fine. Directional messages spread on L1.'],
 [203133,203169,1,'Promotion to L2','The local age restarts. The readout delay on L2 is 19 ticks.'],
 [203169,203208,1,'Promotion to L3','The charge reaches the final stored layer, 55 ticks behind the tape.'],
 [203208,203263,1,'T arrives on D5','F0 and W0 are read in Z, W5 and W6 in X. The W5 charge remains on L3.'],
 [203263,203264,1,'The readout reaches L3','The W5 charge exits at the readout boundary with no frame toggle.'],
 [203264,203536,8,'Drain the remaining history','D5 holds T. The controller waits for the Bell signs before using them.'],
 [203536,203537,1,'Handoff complete','The Bell signs are consumed. The computer continues its parity operation.'],
];
const pause={200256:28,200584:12,200688:18,200689:23,200912:10,201240:12,201568:8,202224:12,202552:10,203109:18,203113:23,203114:20,203121:13,203133:9,203169:12,203208:25,203263:35,203536:29};
const frames=[];
if(compare){
  for(const run of ['pass','busy']){
    for(let n=200823;n<=200958;n++)frames.push([n,n===200889?45:n===200958?18:1,run]);
  }
}else for(const [start,end,stride] of chapters)for(let n=start;n<end;n+=stride)frames.push([n,pause[n]||1,'burst']);
const proof=compare?[[200889,1,'pass'],[200889,1,'busy'],[200878,1,'busy']]:
  [200256,200584,200688,200689,201390,203113,203169,203208,203235,203263,203536].map(t=>[t,1,'burst']);
(async()=>{
 const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true,args:['--disable-background-networking','--no-first-run']});
 try{
   if(movie && fs.existsSync('build/'+output))throw Error('Choose a new frame folder to keep older captures intact');
   if(movie)fs.mkdirSync('build/'+output);
   const p=await browser.newPage({deviceScaleFactor:scale,viewport:{width:1200,height:850},colorScheme:'light'});
   await p.emulateMedia({media:'print'});
   const errors=[];p.on('pageerror',e=>errors.push(e.message));
   await p.goto(pathToFileURL('build/walking-lake.html').href+'#lake=burst&t=200256&view=layers&pin=');
   await p.waitForFunction(()=>document.body.dataset.ready==='burst/200256/1');
   await p.addStyleTag({content:'#space{width:'+W+'px!important;height:'+height+'px!important}'});
   await p.evaluate(async({W,H,height,compare,scale,chapters,pause})=>{
     await document.fonts.ready;
     const out=document.createElement('canvas');out.width=W*scale;out.height=H*scale;
     const ctx=out.getContext('2d');ctx.scale(scale,scale);
     const type=(value,x,y,col,size=15,bold=550,align='left',mono=false)=>{
       ctx.font=bold+' '+size+'px '+(mono?'ui-monospace, Menlo, monospace':'-apple-system, system-ui, sans-serif');
       ctx.textAlign=align;ctx.textBaseline='middle';ctx.fillStyle=col;
       ctx.fillText(value,x,y);
     };
     const fill=(x,y,w,h,color)=>{ctx.fillStyle=color;ctx.fillRect(x,y,w,h)};
     const slab=y=>ctx.drawImage($('space'),0,y,W,height);
     const navy='#0b1e2e',teal='#92eedc',ice='#bfd9e7',gold='#ffce7d',white='#f0f8ff';
     const stamp=(y,n)=>type('TICK  '+word(n)+'   ·   PASS 1',W-25,y,ice,15,630,'right',true);
     window.frameAt=async (n,run)=>{
       if(R.id!==run||window.runKey!==run){
         await load(new URLSearchParams({lake:run,t:n,pass:1,pin:"",track:compare?"D0":"W5",view:compare?"trail":"layers",span:163,yaw:11,tilt:6}));
         window.runKey=run;
       }
       running=true;
       await go(n,1,true);
       if(t!==n||pin||space.scene.tiles.length!==28)throw Error("Unexpected tape layout");
       fill(0,0,W,H,navy);
       if(!compare){
         const j=chapters.findLastIndex(ch=>n>=ch[0]);
         const [first,end,stride,title,caption]=chapters[j];
         type('BELL HANDOFF',25,23,teal,15,700,'left',true);
         type('F / W   Factory',219,23,'#ccb5ff',15,620);
         type('D / V   Computer',361,23,teal,15,620);
         type('d = 7    ·    three added X faults on W5',570,23,ice,14,500);
         stamp(23,n);
         type(title,25,61,white,26,680);
         const stats=space.scene.registers;
         const q=stats.filter(v=>!v.field).length;
         type(q+' charge'+(q===1?'':'s')+'   /   '+(stats.length-q)+' message'+(stats.length-q===1?'':'s'),W-24,61,ice,15,600,'right',true);
         slab(85);
         fill(0,85+height,W,1,'#35546e');
         type(caption,25,H-52,white,18,550);
         const xs=[200256,200584,200912,201240,201568,203113,203208,203263,203536];
         const x=n=>25+890*(n-xs[0])/(xs.at(-1)-xs[0]);
         for(let i=1;i<xs.length;i++)fill(x(xs[i-1]),H-24,x(xs[i])-x(xs[i-1])-2,6,([2,4].includes(i)?'#c5abf7':i===6?gold:'#405b71'));
         fill(x(n)-2,H-29,4,16,white);
         const held=pause[n]>1;
         type(held?'Paused at event':stride+' tick'+(stride>1?'s':'')+' / frame',W-25,H-21,ice,14,610,'right',true);
       }else{
         type('BELL PAIR PREPARATION',23,25,teal,16,650,'left',true);
         stamp(25,n);
         const busy=run==='busy';
         type(busy?'20× noise during surgery':'Original circuit noise',23,63,white,27,660);
         const hits=space.scene.events.filter(v=>v.kind==="in").length;
         const ups=space.scene.events.filter(v=>v.kind==="up").length;
         type(hits+' detections    ·    '+ups+' promotion'+(ups===1?'':'s'),W-22,63,gold,18,650,'right',true);
         for(const [index,scale] of ['linear','log'].entries()){
           $('depthScale').value=scale;draw();
           const y=93+index*(height+41);
           type(index?'Logarithmic':'Linear',23,y+17,teal,19,660);
           type(index?'Recent events spread out. Older events compress.':'Equal distance per tick.',W-22,y+17,ice,16,540,'right');
           slab(y+38);
         }
         type('Both views show the same 163-tick span. The present is at the top.',24,H-58,white,18,590);
         type(busy?'Selected stress shot    ·    p = 0.0006 during the window    ·    logical failure':'Direct handoff    ·    p = 0.00003    ·    correct output',24,H-25,busy?gold:ice,16,580);
       }
       return out.toDataURL('image/png').split(',')[1];
     };
   },{W,H,height,compare,scale,chapters,pause});
   let idx=0;
   for(const [n,repeats,run] of (movie?frames:proof)){
     const data=await p.evaluate(([n,run])=>window.frameAt(n,run),[n,run]);
     const file='build/'+(movie?output+'/'+idx:'proof-'+mode+'-'+run+'-'+n)+'.png';
     fs.writeFileSync(file,Buffer.from(data,'base64'));
     if(movie)for(let j=1;j<repeats;j++)fs.copyFileSync(file,'build/'+output+'/'+(idx+j)+'.png');
     idx+=repeats;
   }
   if(errors.length)throw Error(errors[0]);
   console.log(movie?idx+' frames at 20 fps, '+frames.length+' sampled ticks':idx+' stills');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)})
