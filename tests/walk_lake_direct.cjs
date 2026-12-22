// Run against the offline viewer built by python -m php.walk_lake_view.
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true,
    args:["--disable-background-networking","--no-first-run"]});
  const errors=[];
  try{
    const page=await browser.newPage({viewport:{width:1420,height:960}});
    page.setDefaultTimeout(7000);
    page.on("pageerror",e=>errors.push(e.stack||e.message));
    page.on("console",m=>{if(m.type()==="error")errors.push(m.text())});
    const ready=(id,n="")=>page.waitForFunction(p=>document.body.dataset.ready?.startsWith(p),
      id+"/"+(n===""?"":n+"/"));
    const seek=n=>page.evaluate(n=>go(n,1),n);
    const text=selector=>page.locator(selector).innerText();
    const regs=()=>page.locator("#registers b").allTextContents();
    const meters=()=>page.locator("#equations div:nth-child(2) span").allTextContents();
    const view=async name=>{
      const button=page.locator('#projection [data-view="'+name+'"]');
      await button.click();
      assert.equal(await button.getAttribute("aria-pressed"),"true");
    };
    const choose=async id=>{
      await page.selectOption("#run",id);
      await ready(id);
    };
    const packet=async i=>{
      const {id,start,hex}=await page.evaluate(i=>({id:R.id,...R.requests[i]}),i);
      await page.locator("#packets button").nth(i).click();
      await ready(id,start);
      assert.equal((await text("#wire mark")).replaceAll(" ","").toLowerCase(),hex);
      assert.match(await text("#encoding summary"),new RegExp("P"+(i+1)+" /"));
    };
    // A full 328-round guard follows both ordinary and one-pitch joins.
    // The offset is within the program lap, independent of either ring.
    const timing=async()=>{
      const joins=await page.evaluate(()=>{
        const s=R.steps[instruction];
        return R.contacts.filter(c=>c.start>=s.start&&c.start<s.stop).map(c=>({
          name:(c.axis?"XX ":"ZZ ")+R.life[c.a].slot+"–"+R.life[c.b].slot,
          times:[c.start,c.stop,c.stop+328]
        }));
      });
      const table=page.locator("#unpack .joinTimes");
      assert.equal(await table.count(),joins.length?1:0);
      if(joins.length){
        const fmt=n=>n.toLocaleString("en-US")+" (+"+n%112+")";
        assert.deepEqual(await table.locator("b").allTextContents(),["Join","Start","Split","Guard ends"]);
        assert.deepEqual(await table.locator("span").allTextContents(),joins.map(j=>j.name));
        assert.deepEqual(await table.locator("button").allTextContents(),joins.flatMap(j=>j.times.map(fmt)));
      }
      return joins;
    };
    const url=pathToFileURL("build/walking-lake.html").href;
    await page.goto(url+"#lake=dirRaw&t=0&cam=lab&view=trail&scale=log&span=112");
    await ready("dirRaw",0);
    await page.click("#encoding summary");
    for(const [id,cut,terminal,q] of [["dirRaw",3992,4368,1],["dirRetry",419848,420224,0]]){
      if(id!=="dirRaw")await choose(id);
      const {basis,store,stop,checks,steps}=await page.evaluate(()=>({
        basis:R.decisions.find(d=>d.kind==="BASIS"),store:R.decisions.find(d=>d.kind==="PARITY"),
        checks:R.decisions.filter(d=>d.kind==="CHECK"),stop:R.stop,steps:nav.story
      }));
      assert.deepEqual(store.samples,[cut,cut+16]);
      assert.deepEqual(store.meters,[0,q]);
      assert.equal(store.value,1+2*q);
      assert.equal(store.t,terminal);
      assert.equal(stop,terminal+656);
      assert.deepEqual(checks.map(c=>c.value),id==="dirRetry"?[3,0]:[]);
      assert.equal(await page.locator("#packets button").count(),4);
      assert.equal(await page.locator("#circuit button").count(),7);
      await packet(0);
      assert.deepEqual(await regs(),["—","—","—","—"]);
      if(id==="dirRetry"){
        for(const i of [1,69,70]){
          const start=await page.evaluate(i=>R.steps[i].start,i);
          await page.selectOption("#block",String(i));
          await ready(id,start);
          const joins=await timing();
          assert.equal(joins.length,i===1?10:i===69?4:11);
          assert(new Set(joins.map(j=>j.times[0])).size<joins.length);
          if(i===69){
            const port=joins.find(j=>j.name==="XX W5–D5");
            assert.deepEqual(port.times,[402976,402992,403320]);
            await seek(port.times[1]);
            assert.match(await text("#heading"),/W5–D5 · guard · 328 rounds left/);
            await seek(port.times[2]-1);
            assert.match(await text("#heading"),/W5–D5 · guard · 1 round left/);
          }
        }
      }
      for(const check of checks){
        await page.selectOption("#storySelect",String(check.t));
        await ready(id,check.t);
        assert.match(await text("#decision"),check.value?/Retry/:/Pass/);
        await timing();
      }
      await packet(1);await timing();
      await packet(2);
      const joints=await timing();
      assert.deepEqual(joints.map(j=>j.name),["ZZ D2–D3","ZZ D3–D4"]);
      assert.equal(await text("#wire mark"),"F2 D0");
      assert.deepEqual(await meters(),["·","·","·","·"]);
      for(const [i,n] of joints.flatMap(j=>j.times).entries()){
        await page.locator("#unpack .joinTimes button").nth(i).click();
        await ready(id,n);
        await timing();
      }
      const zz=basis.meters.map(String);
      for(const [i,n] of basis.samples.entries()){
        await seek(n-1);
        assert.doesNotMatch(await text("#heading"),/guard/);
        assert.equal((await meters())[i],"·");
        await seek(n);
        assert.match(await text("#heading"),/guard · 328 rounds left/);
        assert.match(await text("#position"),/guard/);
        assert.equal((await meters())[i],zz[i]);
        await seek(n+327);
        assert.match(await text("#heading"),/guard · 1 round left/);
      }
      await seek(basis.t-1);
      assert.match(await page.textContent("#circuit"),/M\?/);
      await page.locator("#stages button").first().click();
      await ready(id,basis.t);
      assert.match(await text("#memoryUse"),/j = 1 → MY D4/);
      assert.match(await text("#position"),/MX3 · MY4/);
      const pending=["—","—","0","—"];
      for(const mode of ["layers","tracks","trail"]){
        await view(mode);
        for(const delta of [-1,0,1,8,15,16,17]){
          await seek(cut+delta);
          assert.deepEqual(await regs(),pending);
          assert.deepEqual(await meters(),[...zz,delta>=0?"0":"·",delta>=16?String(q):"·"]);
          assert.deepEqual(await page.locator("#equations strong").allTextContents(),["1","·"]);
          if(delta>=0&&delta<16)assert.match(await text("#position"),/stationary Y read/);
          if(delta>=16)assert.match(await text("#position"),/signs settling/);
        }
      }
      await page.locator("#stages button").nth(1).click();
      await ready(id,cut+16);
      await page.click("#back");await ready(id,cut+15);
      assert.deepEqual(await meters(),[...zz,"0","·"]);
      const resetEnd=await page.evaluate(()=>R.steps.find(s=>s.block===46).layers.at(-1).stop);
      await seek(resetEnd-1);
      assert.equal(resetEnd,cut+16+328);
      assert.match(await text("#position"),/D3 and D4 restart in Z\+/);
      await seek(resetEnd);
      assert.match(await text("#position"),/Align to next lap/);
      await seek(store.t-1);
      assert.deepEqual(await regs(),pending);
      await page.locator("#stages button").last().click();
      await ready(id,store.t);
      assert.deepEqual(await regs(),["1",String(q),"0","—"]);
      assert.equal(await page.locator("#registers button.store").count(),2);
      assert.match(await text("#memoryUse"),q?/enable Z2/:/skip Z2/);
      await packet(3);await timing();
      const knownZ=async()=>{
        const label=await page.locator("#decision .num").textContent();
        return label.match(/Z\s+([01]{5})\s+known/)[1];
      };
      // The raw program toggles the frame. On retry the frame already
      // contains Z2, so m1=0 preserves it through the stationary probe.
      assert.match(await text("#decision"),q?/toggle Z2/:/skip Z2/);
      assert.equal(await knownZ(),"00100");
      for(const n of [terminal,stop-1]){
        await seek(n);
        assert.match(await text("#decision"),/Known frame updated/i);
        assert.equal(await knownZ(),"00100");
      }
      await seek(stop);
      assert.match(await text("#decision"),/Frame after drain/i);
      assert.equal(await knownZ(),"00100");
      assert.match(await text("#moment"),/stationary probe/);
      assert((await text("#gateStatus")).includes(terminal.toLocaleString("en-US")+" ticks"));
      for(const n of steps)await seek(n);
      assert.deepEqual(errors,[]);
    }
    // Keep the disclosure open across changes of controller and geometry.
    for(const id of ["auto01","reuse"]){
      await choose(id);
      const count=await page.locator("#packets button").count();
      for(let i=0;i<count;i++){
        await packet(i);
        await timing();
      }
    }
    await choose("pass");
    assert(await page.locator("#host").isHidden());
    await page.setViewportSize({width:390,height:844});
    await choose("dirRetry");
    await packet(2);
    assert.equal((await timing()).length,2);
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    assert.deepEqual(errors,[]);
    console.log("Direct T · lap offsets, held reader, sequential samples, atomic writes and replay switching passed");
  }finally{
    if(errors.length)console.error(errors);
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
