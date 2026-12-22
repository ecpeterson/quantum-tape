// Capture the integrated replay, skipping waits and holding selected ticks.
// From the repo root run node examples/walk_lake_auto_movie.cjs after
// python -m php.walk_lake_view. Use --direct --mp4 for the gallery clip.
const {chromium}=require("playwright");
const {pathToFileURL}=require("node:url");
const fs=require("node:fs");
const direct=process.argv.includes("--direct");
const lab=direct;
const encode=process.argv.includes("--mp4");
const folder=fs.mkdtempSync(direct?"build/direct-frames-":"build/auto-frames-");
const run=direct?"dirRaw":"auto01";
const shots=[];
const hold=(n,count=16,slot="",sub=1)=>shots.push({n,count,slot,sub});
const sweep=(a,b,stride,count=1,slot="")=>{
  for(let i=a;i<b;i+=stride)hold(i,count,slot);
};
if(direct){
  // The X fault on the D4 measurement and the Z detector fire on the
  // same comparison. Hold the promotion and actual frame write separately.
  hold(0,18);hold(1344,18);hold(2352,18);
  sweep(2824,2935,2);hold(2935,24);sweep(2936,2942,1,3);
  hold(2942,20);hold(2944,28);hold(3008,18);hold(3336,18);hold(3664,18);
  // Capture every tick while the parked reader consumes the free pitch.
  sweep(3912,3983,2);hold(3983,15);hold(3984,16);hold(3985,16);
  hold(3992,20);sweep(3993,4008,1,3);hold(4008,26);
  hold(4012,16);hold(4336,22);hold(4368,18);hold(5024,20);
}else{
// Seed 1. The time of each shot is a physical comparison index.
hold(0,21);hold(200256,28);hold(401184,21);
hold(401512,23);sweep(401600,402976,160);
sweep(402976,402992,1,2);hold(402992,20);hold(403320,20);
hold(404656,26);hold(417200,21);sweep(417530,422120,222);
hold(422784,21);hold(423472,23);sweep(423876,431751,220);
hold(431752,21,"D4");sweep(431753,431759,1,3,"D4");
hold(431759,28,"D4");hold(431759,4,"D4",2);hold(431759,4,"D4",3);
hold(431761,30,"D4");sweep(431870,441280,315);
for(const start of [441280,442288]){
  sweep(start,start+328,40);
  hold(start+328,29);sweep(start+354,start+656,42);
  hold(start+656,24);sweep(start+675,start+(start===441280?1008:672),36);
  hold(start+(start===441280?1008:672),34);
}
hold(442960,33);hold(443616,30);
}

(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true,args:["--disable-background-networking","--no-first-run"]});
  try{
    console.log("Frames in "+folder);
    const p=await browser.newPage({viewport:{width:1344,height:896},deviceScaleFactor:1.25,colorScheme:"light"});
    const errors=[];
    p.on("pageerror",e=>errors.push(e.message));
    await p.emulateMedia({media:"print"});
    await p.goto(pathToFileURL("build/walking-lake.html").href+"#lake="+run+"&t=0&view=trail&scale=log&span="+(lab?"112&cam=lab":"1312"));
    await p.waitForFunction(id=>document.body.dataset.ready===id+"/0/1",run);
    // Use the viewer's own renderer and data, with playback controls hidden.
    await p.addStyleTag({content:`
      main{width:97%;padding:13px 0}
      #gatePanel,.tools,#tour,.title .group,#banks,aside,.local,#note,header>.row:not(.brand),.legend,#story button,body>main>details,#activity button{display:none!important}
      ${lab?"#activity{background:none;border:0;padding:0}#activity b{font-size:14px}":"#activity{display:none}"}
      header::after{content:"${direct?"Lab    /    raw seed 29":"Seed 1"}    /    selected ticks    /    d = 7";font:600 15px var(--mono);color:var(--a)}
      .program{padding-top:10px}.title{padding:12px 15px}.title>div{width:100%;display:flex;justify-content:space-between;align-items:center}
      #moment{font-size:14px}.title h2{font-size:18px}
      body.adaptive #space{height:545px}#scopebar{height:51px}
      #control{padding:16px 18px}#control h3{font-size:13px}
      #narration{font-size:15px;min-height:68px}
      #story select{font-size:14px;appearance:none}#story{padding-top:12px}
      #control #equations button{font-size:14px}#control #equations>div{font-size:12px}
      #control #registers button{font-size:15px}
      #control #circuit text{font-size:13px}
      #cause{margin-top:3px}#spaceHint{display:none}
    `});
    await p.evaluate(async({direct,lab})=>{
      await document.fonts.ready;
      document.querySelector("h1").textContent="Walking Lake · "+(direct?"Direct X/Y injection":"Autocorrected T");
      if(lab)document.querySelector("#scopebar").append(document.querySelector("#activity"));
    },{direct,lab});
    const name=n=>folder+"/"+String(n).padStart(4,"0")+".png";
    let index=0;
    for(const {n,count,slot,sub} of shots){
      const bottom=await p.evaluate(async({n,slot,sub,run})=>{
        pin=slot;
        document.getElementById("span").value=run==="auto01"?(slot?"40":"1312"):"112";
        await go(n,sub);
        redraw();
        if(!document.body.dataset.ready.startsWith(run+"/"+n+"/"))throw Error("seek failed");
        if(run==="dirRaw"){
          const {readers,faults,events}=space.scene;
          if(readers.length!==+(n>=3992&&n<4008))throw Error("incorrect MY window");
          if(n===2935&&!faults.some(f=>f.n===n&&f.pauli==="X"))throw Error("missing X fault");
          if(n===2944&&!events.some(e=>e.n===n&&e.mask==="X·D4"))throw Error("missing frame write");
        }
        return document.querySelector("figure").getBoundingClientRect().bottom;
      },{n,slot,sub,run});
      if(errors.length||bottom>896)throw Error("capture at "+n+" bottom "+bottom+" "+errors);
      const first=name(index++);
      await p.screenshot({path:first});
      for(let i=1;i<count;i++)fs.copyFileSync(first,name(index++));
    }
    if(encode){
      const {execFileSync}=require("node:child_process");
      const file=direct?"build/direct.mp4":"build/conditional.mp4";
      execFileSync(process.env.FFMPEG||"ffmpeg",["-hide_banner","-loglevel","error","-y",
        "-framerate","12","-i",folder+"/%04d.png","-frames:v",String(index),
        "-c:v","libx264","-pix_fmt","yuv420p","-crf","17","-movflags","+faststart",file],
        {stdio:"inherit"});
      const hash=name=>require("node:crypto").createHash("sha256").update(fs.readFileSync(name)).digest("hex");
      fs.writeFileSync(file+".json",JSON.stringify({
        recording:run,frames:index,fps:12,video:hash(file),viewer:hash("build/walking-lake.html"),
        script:hash(__filename),browser:browser.version(),node:process.version,
        encoder:execFileSync(process.env.FFMPEG||"ffmpeg",["-version"],{encoding:"utf8"}).split("\n")[0]
      })+"\n");
      console.log(file);
    }
    console.log(index+" frames at 12 fps, "+(index/12)+" s");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
