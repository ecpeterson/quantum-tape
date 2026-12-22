// After python -m php.walk_lake_view, with Playwright and Chromium.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");

(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true,args:["--disable-background-networking","--no-first-run"]});
  try{
    const page=await browser.newPage({viewport:{width:1392,height:940}});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    const ready=prefix=>page.waitForFunction(p=>document.body.dataset.ready?.startsWith(p),prefix,{timeout:6000});
    await page.goto(pathToFileURL("build/walking-lake.html").href+"#lake=dirRaw&cam=lab&span=112");
    await ready("dirRaw/2944/");
    await page.evaluate(()=>load(new URLSearchParams("lake=auto01&t=431759")));
    await ready("auto01/431759/1");
    assert.equal(await page.inputValue("#speed"),"story");
    assert.equal(await page.locator("#packets button").count(),7);
    assert.equal(await page.locator("#circuit button").count(),8);
    assert.match(await page.innerText('#packets [aria-current="step"]'),/62 0B 0C A0/);
    assert.match(await page.innerText("#detail"),/D4 X .* → L1/);
    await page.click("#play");
    await ready("auto01/431761/1");
    await page.click("#play");
    assert.match(await page.innerText("#readouts"),/Exit ⊕ Z·D4/);
    await page.click("#storyNext");
    await ready("auto01/441280/1");
    assert.match(await page.innerText("#narration"),/CX24.*(?:D4|Z4)/);
    const read=()=>page.locator("#registers b").allTextContents();
    for(const id of ["auto01","reuse"]){
      if(id!=="auto01"){await page.selectOption("#run",id);await ready(id+"/")}
      const state=await page.evaluate(()=>({
        path:R.path, ops:R.decisions.filter(d=>d.kind==="MR"), when:R.decisions.find(d=>d.kind==="WHEN"),
        terminal:R.terminal,stop:R.stop,wire:R.wire
      }));
      const [scratch,a,b]=state.ops;
      // The same compiled conditional executes the two opposite branches.
      assert.deepEqual([a.value,b.basis,b.value],id==="auto01"?[0,"X",1]:[1,"Z",0]);
      await page.click('#cause [data-kind="hit"]');
      await ready(id+"/"+state.path.hit+"/");
      assert.match(await page.innerText("#detail"),/Hit on/);
      await page.click('#cause [data-kind="up"]');
      await ready(id+"/"+state.path.up+"/");
      assert.match(await page.innerText("#detail"),/→ L1/);
      await page.click('#cause [data-kind="exit"]');
      await ready(id+"/"+state.path.exit+"/");
      assert((await page.innerText("#readouts")).includes(state.path.axis+"·"+state.path.slot));
      await page.evaluate(()=>document.querySelector("#encoding").open=true);
      assert.equal((await page.innerText("#wire")).replace(/[ ·\n]/g,"").toLowerCase(),state.wire);
      const seek=(n,s=1)=>page.evaluate(([n,s])=>go(n,s),[n,s]);
      await seek(scratch.t-1,3);
      assert.deepEqual(await read(),["—","—","—","—"]);
      for(const d of [a,b]){
        await seek(d.start);
        const row=page.locator('#equations button[data-index="'+d.dest+'"] span');
        const values=()=>row.allTextContents();
        assert.equal((await values())[1],"·");
        assert.equal((await read())[d.dest],"—");
        await page.locator("#stages button").nth(0).click();
        await ready(id+"/"+(d.read+1)+"/");
        assert.equal((await values())[1],String(d.raw));
        await page.locator("#stages button").nth(1).click();
        await ready(id+"/"+d.latch+"/");
        assert.equal((await read())[d.dest],"—");
        assert.equal(await page.locator("#stages .done").count(),2);
        await seek(d.t-1,3);
        await page.click("#next");
        await ready(id+"/"+d.t+"/1");
        assert.equal((await read())[d.dest],String(d.value));
        assert.deepEqual((await values()).slice(1),[d.raw,d.known,d.frame,d.packet].map(String).concat("m"+d.dest+"="+d.value));
        if(d===a){
          assert.equal(b.basis,a.value?"Z":"X");
          assert.match(await page.innerText("#memoryUse"),new RegExp("M"+b.basis+" D4"));
          assert.match(await page.innerText("#position"),new RegExp("D4 in "+b.basis));
          assert.equal(await page.innerText("#wire mark"),"CC 0C 35");
        }
        await page.click("#back");
        await ready(id+"/"+(d.t-1)+"/3");
        assert.equal((await read())[d.dest],"—");
      }
      await seek(state.when.start);
      assert.match(await page.innerText("#memoryUse"),b.value?/enable Z2/:/skip Z2/);
      await seek(state.when.t);
      assert.match(await page.innerText("#decision"),b.value?/toggle Z2/:/skip Z2/);
      await seek(state.stop);
      assert.deepEqual(await read(),[a.value,b.value,scratch.value].map(String).concat("—"));
      if(id==="reuse")assert.match(await page.innerText("#decision"),/10010 ⊕ 10111 = 00101/);
      // No assumptions about attempts or old 35-block indices at request cuts.
      await page.evaluate(async()=>{
        for(const n of new Set([...R.requests.map(q=>q.start),...nav.story]))await go(n,1);
      });
      assert.deepEqual(errors,[]);
      await page.evaluate(()=>document.querySelector("#encoding").open=false);
    }
    await page.click("#registers button:nth-child(1)");
    await ready("reuse/267232/1");
    for(const width of [1392,1050,768,390,320]){
      await page.setViewportSize({width,height:855});
      for(const view of ["layers","tracks","trail"]){
        await page.click('[data-view="'+view+'"]');
        await page.evaluate(()=>new Promise(requestAnimationFrame));
        assert(await page.isVisible("#control"));
        assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),"overflow at "+width+" "+view);
      }
    }
    await page.selectOption("#run","pass");
    await ready("pass/");
    assert.equal(await page.isVisible("#control"),false);
    assert.equal(await page.isVisible("#packets"),false);
    assert.equal(await page.locator('#event option[value="story"]').count(),0);
    assert.deepEqual(errors,[]);
    console.log("Conditional basis, reuse, chronological commits, decoder links, playback, widths and handoff passed.");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
