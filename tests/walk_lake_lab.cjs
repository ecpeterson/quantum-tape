// After python -m php.walk_lake_view, with Playwright and Chromium.
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");
const close=(a,b)=>assert(Math.abs(a-b)<1e-7,a+" != "+b);
const same=(a,b)=>{assert.equal(a.length,b.length);a.forEach((x,i)=>close(x,b[i]))};
const hash="lake=burst&t=203215&view=trail&cam=lab&span=112&scale=log";

(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true,
      args:["--disable-background-networking","--no-first-run"]});
  try{
    const page=await browser.newPage({viewport:{width:1392,height:930}}),errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    const ready=prefix=>page.waitForFunction(p=>document.body.dataset.ready?.startsWith(p),
        prefix,{timeout:6000});
    const seek=(n,b=1)=>page.evaluate(([n,b])=>go(n,b),[n,b]);
    const load=hash=>page.evaluate(s=>load(new URLSearchParams(s)),hash);
    const lab=()=>page.evaluate(()=>space.scene.lab);
    const mode=async name=>{
      await page.click('button[data-view="'+name+'"]');
      assert.equal(await page.getAttribute("#lab","aria-pressed"),"true");
      assert.match(await page.innerText("#moment"),/hardware coordinates/);
    };
    const skin=()=>page.evaluate(()=>{
      let sum=0,span=0;
      const slots=new Set();
      for(const {points,slot} of space.scene.tiles){
        slots.add(slot);
        let area=0;
        for(const [j,a] of points.entries()){
          const b=points[(j+1)%points.length];
          area+=a[0]*b[1]-b[0]*a[1];
          span=Math.max(span,Math.hypot(a[0]-b[0],a[1]-b[1]));
        }
        sum+=Math.abs(area)/2;
      }
      const avg=slot=>space.scene.tiles.filter(x=>slot===x.slot).map(x=>x.points)
        .map(ps=>[0,1].map(j=>ps.reduce((s,p)=>s+p[j],0)/ps.length));
      return {sum,span,count:slots.size,tiles:space.scene.tiles.length,D0:avg("D0"),D4:avg("D4")};
    });
    await page.goto(pathToFileURL("build/walking-lake.html").href+"#"+hash);
    await ready("burst/203215/");
    assert.equal((await lab()).lap,112);
    assert.deepEqual((await lab()).boundaries,[203168]);
    assert.equal(await page.inputValue("#zoom"),"");
    assert.match(await page.innerText("#moment"),/1,814 laps \+ 47\/112/);
    // Each promotion is physically located at its own tick, even in log
    // time. The charge is at W5, sector Z, u=4 throughout these moves.
    const path=()=>page.evaluate(()=>space.scene.events.filter(e=>e.kind==="up"&&mslot(e.id)==="W5")
      .map(e=>[e.n,e.q.lab]));
    const history=await path();
    assert.deepEqual(history.map(e=>e[0]),[203121,203133,203169]);
    for(const [n,x] of history)close(x,((5+(n%112)/16+4.5/8)%7)-3.5);
    await page.selectOption("#depthScale","linear");
    assert.deepEqual(await path(),history);
    await seek(203216);
    assert.deepEqual(await path(),history);
    await mode("layers");
    await seek(203169);
    assert.deepEqual(await path(),history.slice(-1));
    assert.deepEqual((await lab()).boundaries,[]);
    // At half a pitch the periodic cut bisects all four D4-column faces.
    // No fragment spans multiple columns and the total area is unchanged.
    await seek(203200);
    const pre=await skin();
    const {axis}=await lab();
    assert.equal(pre.tiles,28);
    await seek(203208);
    const split=await skin();
    assert.equal(split.count,28);
    assert.equal(split.tiles,32);
    assert.equal(split.D4.length,2);
    assert(split.span<=pre.span+1e-8);
    close(split.sum,pre.sum);
    for(const i of [0,1])close(split.D0[0][i]-pre.D0[0][i],axis[i]/2);
    const left=split.D4.sort((a,b)=>a[0]-b[0])[0];
    await page.locator("#space").click({position:{x:left[0],y:left[1]}});
    assert.equal(await page.inputValue("#zoom"),"D4");
    assert.equal(await page.getAttribute("#lab","aria-pressed"),"false");
    await page.click("#lab");
    await seek(203312);
    same((await skin()).D0[0],pre.D0[0]);
    await mode("tracks");
    await mode("trail");
    await page.selectOption("#chapter",{label:"W5 · physical read"});
    await ready("burst/203208/");
    assert.equal(await page.inputValue("#zoom"),"");
    assert.match(page.url(),/cam=lab/);
    await page.reload();
    await ready("burst/203208/");
    assert.equal((await skin()).D4.length,2);
    // PREP and PORT must not move the fixed cut. The parked source
    // remains in place in the lab while its target slot approaches it.
    const a=await page.evaluate(()=>R.sources[0]);
    const source=()=>page.evaluate(()=>space.scene.labels.find(x=>x.title.endsWith("launch")).q);
    await seek(a.t-3);
    const parked=await source();
    await seek(a.t-1);
    same(await source(),parked);
    await seek(200144);
    const hold=await skin();
    await seek(200256);
    same((await skin()).D0[0],hold.D0[0]);
    // No continuing movement during the diagnostic probe and drain.
    const terminal=await page.evaluate(()=>R.terminal);
    await seek(terminal);
    const fixed=await skin();
    await seek(terminal+43);
    same((await skin()).D0[0],fixed.D0[0]);
    assert.equal((await lab()).now,terminal);
    assert.match(await page.innerText("#moment"),/stationary probe/);
    await seek(203113);
    assert.equal(await page.evaluate(()=>space.scene.faults.filter(f=>f.n===t).length),3);
    // An idle decoder can sit over a busy quantum operation. Navigation
    // indexes faults, hits and committed writes separately across the run.
    await load("lake=dirRaw&t=3262&view=layers&cam=lab&span=112&scale=log");
    const signal=(name,prev)=>page.locator('[data-signal="'+name+'"] button').nth(prev?0:1);
    const marks=()=>page.evaluate(()=>space.scene.faults.map(f=>[f.n,mslot(f.i<<16),f.pauli,f.q.lab]));
    const seen=()=>page.evaluate(()=>space.scene.events.map(e=>[e.n,e.kind,e.mask]));
    assert.deepEqual(await marks(),[]);
    assert.deepEqual(await seen(),[]);
    assert.equal(await signal("fault",true).getAttribute("data-tick"),"2935");
    assert.equal(await signal("hit",true).getAttribute("data-tick"),"2935");
    assert.equal(await signal("write",true).getAttribute("data-tick"),"2944");
    assert.equal(await signal("hit",false).getAttribute("data-tick"),"3329");
    await signal("write",true).click();
    await ready("dirRaw/2944/1");
    await signal("fault",true).click();
    await ready("dirRaw/2935/1");
    const faults=await marks();
    assert.deepEqual(faults[0].slice(0,3),[2935,"D4","X"]);
    close(faults[0][3],(4+2935%112/16+2/16)%7-3.5);
    await page.click("#truth");
    assert.deepEqual(await marks(),[]);
    assert.match(page.url(),/faults=0/);
    await page.click("#truth");
    assert.deepEqual(await marks(),faults);
    await load("lake=dirRaw&t=2944&view=trail&cam=lab&span=112&scale=log");
    assert.deepEqual((await marks()).map(x=>x.slice(0,3)),[[2935,"D4","X"]]);
    assert.deepEqual(await seen(),[[2935,"in",""],[2942,"up",""],[2944,"low","X·D4"]]);
    await seek(2935);
    assert.equal((await marks()).length,1);
    assert.deepEqual(await seen(),[[2935,"in",""]]);
    assert.equal(await page.locator("#activity div.now").count(),2);
    // The upstream MX frees a pitch for a stationary MY. Its position
    // is fixed at the old D4 capture even while the walking tape shifts.
    const reader=()=>page.evaluate(()=>space.on()?space.scene.readers:view.readers);
    for(const [lake,n] of [["dirRaw",3992],["dirRetry",418728]]){
      await load("lake="+lake+"&t="+n+"&view=layers&cam=lab&span=112&scale=log");
      for(const name of ["layers","tracks","trail"]){
        await mode(name);
        await seek(n-1);
        assert.deepEqual(await reader(),[]);
        await seek(n);
        const [begin]=await reader();
        assert.equal(begin.leftTicks,16);
        assert.match(await page.innerText("#detail"),/Stationary MY · D4/);
        if(name!=="tracks"){
          close(await page.evaluate(()=>space.scene.readers[0].q.lab),(4.5+n%112/16)%7-3.5);
          assert.equal(await page.evaluate(()=>space.scene.labels.filter(a=>a.title.includes("MY")).length),1);
        }
        for(const offset of [1,8,15]){
          await seek(n+offset);
          const [current]=await reader();
          same(current.q,begin.q);
          assert.equal(current.leftTicks,16-offset);
        }
        await seek(n+16);
        assert.deepEqual(await reader(),[]);
      }
    }
    await load("lake=auto01&t=424154&view=trail&cam=lab&span=1312&scale=log&yaw=58");
    await page.click('#cause [data-kind="exit"]');
    await ready("auto01/424162/");
    assert.match(await page.innerText("#readouts"),/Exit ⊕ Z·D4/);
    assert.equal((await lab()).boundaries.length,12);
    assert((await lab()).cuts>0);
    assert.equal(await page.inputValue("#zoom"),"");
    for(const width of [845,390,320]){
      await page.setViewportSize({width,height:852});
      await mode("layers");
      await mode("trail");
      assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    }
    await page.click("#follow");
    assert.equal(await lab(),undefined);
    assert.doesNotMatch(page.url(),/cam=lab/);
    assert.deepEqual(errors,[]);
    console.log("Lab projections, periodic cuts, idle skips, faults, hits, commits, sources, stationary probe and phone widths passed.");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
