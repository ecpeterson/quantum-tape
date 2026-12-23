// Follow the physical station, then check logical samples on the same dates.
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1020}});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    const ready=id=>page.waitForFunction(id=>document.body.dataset.ready?.startsWith(id+"/"),id,{timeout:7000});
    const seek=n=>page.evaluate(n=>go(n,1),n);
    const jump=async n=>{
      await page.click('#cultRoute [data-tick="'+n+'"]');
      await ready("tht/"+n);
    };
    const panel=()=>page.evaluate(()=>space.scene.fixedY.map(p=>[p.row,p.panel,p.mode,p.slot]));
    const text=id=>page.locator("#"+id).innerText();
    await page.goto(pathToFileURL("build/walking-lake.html").href);
    await ready("tht/6328");
    assert.match(await text("heading"),/V2 at V\[7\]/);
    assert.match(await text("circuit"),/V2/);
    assert.match(await text("packets"),/P5/);
    for(const [start,slot] of [[4576,"D3"],[6320,"V2"],[8032,"D3"]]){
      const expected=[2,3].map(i=>[i,7,"idle",null]);
      await seek(start-1);
      assert.deepEqual(await panel(),expected);
      const row=slot==="V2"?3:2;
      expected[row-2]=[row,7,"launch",slot];
      // The lab launch stays in one place as the corresponding slot arrives.
      let origin;
      for(const delta of [0,8,15]){
        await seek(start+delta);
        assert.deepEqual(await panel(),expected);
        const q=await page.evaluate(()=>space.scene.launches[0].q);
        if(!origin)origin=q;
        assert(Math.hypot(q[0]-origin[0],q[1]-origin[1])<0.01);
      }
      await seek(start+16);
      assert.equal(await page.evaluate(()=>space.scene.launches.length),0);
      assert.equal(await page.evaluate(row=>bankSlot(row,7),row),slot);
    }
    for(const n of [1440,11808]){
      await jump(n);
      assert.deepEqual(await page.evaluate(()=>[bellPort.scene.p.join,bankSlot(1,0),
        bankSlot(2,0),bellPort.scene.joined]),[n,"W5","D4",true]);
      assert.match(await text("heading"),/W5–D4/);
      await seek(n+16);
      assert.equal(await page.evaluate(()=>bellPort.scene.joined),false);
    }
    await page.click("#portPlan");
    await seek(6328);
    assert.equal(await page.evaluate(()=>bellPort.scene.fixedY[1].slot),"V2");
    await page.click("#portPlan");
    await jump(6664);
    assert.match(await text("heading"),/XX D2–V2/);
    await jump(9216);
    assert.match(await text("stationPhase"),/P6 · try 1/);
    assert.match(await text("stationResult"),/REJECT.*7 fired/);
    assert.match(await text("heading"),/D3 in X.*prefetch P6/);
    await jump(9344);
    assert.match(await text("stationResult"),/ACCEPT/);
    await seek(9345);
    assert.match(await text("heading"),/F0 buffered/);
    await jump(13792);
    assert.deepEqual(await panel(),[[2,7,"read","D4"],[3,7,"idle",null]]);
    await seek(13799);
    assert.match(await text("readBuffer"),/8\/16.*\n.*13,808/);
    assert.equal(await page.locator("#readBuffer b").count(),8);
    await page.click("#readBuffer");
    await ready("tht/13808");
    assert.match(await text("readBuffer"),/replayed/);
    await seek(14880);
    assert.match(await text("decision"),/Released/i);
    await page.selectOption("#run","train");
    await ready("train/3328");
    assert.match(await text("stationResult"),/REJECT/);
    await seek(3424);
    assert.match(await text("readBuffer"),/92 clocks later/);
    await seek(3808);
    assert.match(await text("decision"),/apply Z2/);
    await page.setViewportSize({width:390,height:870});
    await seek(10336);
    assert(await page.isVisible("#readBuffer"));
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.selectOption("#run","cult");
    await ready("cult");
    assert.equal(await page.isVisible("#readBuffer"),false);
    assert.deepEqual(errors,[]);
    console.log("Fixed Y windows, Bell phase, local H, concurrent retry, buffered MY and conditional Z passed");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
