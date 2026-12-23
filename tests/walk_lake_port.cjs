// Follow a single two-reset stimulus from the quantum seam to the L1 sign.
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1020},colorScheme:"light"});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    const ready=prefix=>page.waitForFunction(p=>document.body.dataset.ready?.startsWith(p+"/"),prefix,{timeout:7000});
    const seek=n=>page.evaluate(n=>go(n,1),n);
    const stop=async label=>page.locator("#portStops").getByRole("button",{name:label,exact:true}).click();
    const scene=()=>page.evaluate(()=>{
      const {tracks,routes,joined,n,p,P,frame}=bellPort.scene;
      return {
        tracks:tracks.map(r=>[r.name,r.len]),joined,n,
        owners:routes.map(r=>r.owner.label),
        charge:routes.flatMap(r=>r.charges.map(q=>[q.k,sector(q.id),q.age])),
        footprints:space.scene.tiles.filter(v=>["W5","D5"].includes(v.slot)).map(v=>[v.row,v.start*P,v.stop*P]),
        gate:frame?.slice(1),
        masks:space.scene.events.filter(v=>v.n===n&&v.mask).map(v=>v.mask),
        pins:routes.map(r=>r.pins.map(v=>v.pin)),join:p.join
      };
    });
    await page.goto(pathToFileURL("build/walking-lake.html").href+"#lake=carry");
    await ready("carry/201383");
    assert.match(page.url(),/view=port/);
    for(const id of ["portMap","portZoom","portRoutes","portCircuit","portScope"])
      assert(await page.isVisible("#"+id));
    assert.equal(await page.inputValue("#depthScale"),"log");
    assert.deepEqual((await scene()).tracks,[["F",8],["W",8],["D",9],["V",9]]);
    assert.equal((await scene()).pins[0].length,2);
    assert.match(await page.innerText("#detail"),/Z · W5 RX/);
    if(process.argv.includes("--preview"))
      await page.locator("#portBoard").screenshot({path:"docs/bell-port.png"});
    await stop("Align");
    await ready("carry/201240");
    assert.match(await page.innerText("#portCaption"),/136 ticks/);
    assert(!(await scene()).joined);
    // The idle aperture still has a gold hardware marker. The blue gates
    // must disappear at the split without taking that marker with them.
    const marked=()=>page.evaluate(()=>{
      const canvas=$("portMap"),c=canvas.getContext("2d");
      const data=c.getImageData(0,0,canvas.width,canvas.height).data;
      let pixels=0;
      for(let i=0;i<data.length;i+=4)
        if(data[i]===255&&data[i+1]===205&&data[i+2]===112)pixels++;
      return pixels>25;
    });
    assert(await marked());
    assert.match(await page.getAttribute("#portMap","aria-label"),/Fixed port on panels 0 and 1. Quantum link off/);
    const used=new Set();
    for(let k=0;k<16;k++){
      await seek(201376+k);
      const a=await scene();
      assert(a.joined);
      assert.deepEqual(a.owners,["W[0]","D[0]"]);
      assert.deepEqual(a.footprints,[[1,k,k+16],[2,k,k+16]]);
      assert.deepEqual(a.gate[0],[0,3+k%2,3,7]);
      for(const edge of a.gate[1].flat())used.add(edge);
      assert(!a.masks.some(x=>x.includes("m·W5")));
    }
    assert.equal(used.size,28);
    assert(await marked());
    assert.match(await page.getAttribute("#portMap","aria-label"),/XX active/);
    assert.deepEqual((await scene()).charge,[[1,"X",0]]);
    await stop("Split");
    await ready("carry/201392");
    const split=await scene();
    assert(!split.joined&&!split.gate);
    assert(await marked());
    assert.deepEqual(split.owners,["W[1]","D[1]"]);
    assert.deepEqual(split.charge,[[1,"X",1]]);
    assert.match(await page.innerText("#portRoutes"),/X checks · 7 clocks/);
    await seek(201398);
    assert.deepEqual((await scene()).charge,[[1,"X",7]]);
    assert(!(await scene()).masks.some(x=>x.includes("m·W5")));
    await stop("L1 sign");
    await ready("carry/201399");
    assert((await scene()).masks.includes("m·W5 + Z·D5"));
    assert.match(await page.innerText("#portRoutes"),/L1 sign · age 7/);
    assert.match(await page.getAttribute("#portZoom","aria-label"),/toggled the XX sign/);
    const url=page.url();
    await page.reload();
    await ready("carry/201399");
    assert.equal(page.url(),url);
    await page.click("#portPlan");
    assert.match(await page.getAttribute("#portMap","aria-label"),/Four forward strips/);
    await stop("XX join");
    await ready("carry/201376");
    assert((await scene()).joined);
    await page.click("#portPlan");
    await stop("Links off");
    await ready("carry/201555");
    assert.match(await page.innerText("#portCaption"),/All transverse links/);
    await stop("Project");
    await ready("carry/201720");
    assert.match(await page.innerText("#heading"),/Bell projection/);
    await page.click("#portExample");
    await ready("retry/422560");
    assert.match(await page.getAttribute("#portCircuit","aria-label"),/16 ticks/);
    await page.click("#portNoise");
    await ready("busy/201537");
    assert.match(await page.innerText("#meta"),/logical failure/);
    await page.click("#portLive");
    await ready("carry/201383");
    for(const width of [990,768,390,320]){
      await page.setViewportSize({width,height:820});
      await seek(201391);
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      assert(await page.isVisible("#portMap"));
    }
    assert.deepEqual(errors,[]);
    console.log("Forward contact, measured gate layers, bank hop, resident sign, split guard and responsive replay passed");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
