// Optional smoke test with Playwright and Chromium.
// Run node tests/walk_lake.cjs after python -m php.walk_lake_view.
const assert = require("node:assert/strict");
const {pathToFileURL} = require("node:url");
const {chromium} = require("playwright");

(async()=>{
  const browser = await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true,
    args:["--disable-background-networking","--no-first-run"]});
  try {
    const page = await browser.newPage({viewport:{width:1360,height:870}});
    const errors=[];
    page.on("pageerror",e=>errors.push(String(e)));
    const path = pathToFileURL("build/walking-lake.html").href;
    const ready = prefix => page.waitForFunction(x=>document.body.dataset.ready?.startsWith(x),
      prefix,{timeout:5000});
    await page.goto(path+"#lake=burst",{waitUntil:"commit"});
    await ready("burst/203208/1");
    const volume=page.locator("#space");
    assert(await volume.isVisible());
    assert.equal(await page.isVisible("#joined"),false);
    const snapshot=()=>page.evaluate(()=>({
      slot:pin,
      live:space.scene.registers.filter(v=>!v.field).map(v=>[mslot(v.id),v.k,v.z,v.age]),
      messages:space.scene.registers.filter(v=>v.field).length,
      read:space.scene.faces.filter(([i,z,end])=>end&&siteName(i)==="W5").map(a=>a[1]),
      up:space.scene.events.filter(v=>v.kind==="up"&&mslot(v.id)==="W5").map(v=>v.n),
      exits:space.scene.events.filter(v=>v.kind==="exit").map(v=>[v.k,v.n,v.mask]),
      crossings:space.scene.crossings.map(v=>[mslot(v.src),mslot(v.dst),v.k,v.b]),
    }));
    assert.deepEqual(await snapshot(),{
      slot:"W5",live:[["W5",3,55,39]],messages:27,read:[0],up:[],exits:[],crossings:[],
    });
    await page.click("#levels button:nth-child(4)");
    assert.match(page.url(),/plane=3/);
    await page.click("#levels button:nth-child(4)");
    const seek=async(n,b=1)=>page.evaluate(([n,b])=>go(n,b),[n,b]);
    await seek(203235);
    assert.deepEqual((await snapshot()).read,[27]);
    await seek(203262);
    assert.deepEqual((await snapshot()).live,[["W5",3,55,93]]);
    await seek(203263);
    assert.deepEqual((await snapshot()).live,[]);
    assert.deepEqual((await snapshot()).exits,[[3,203263,""]]);
    await page.click('[data-view="trail"]');
    assert.deepEqual((await snapshot()).up,[203121,203133,203169]);
    const ring=await page.evaluate(()=>{
      const p=space.scene.events.find(v=>v.kind==="up"&&v.n===203133);
      return {x:p.q[0],y:p.q[1]};
    });
    await volume.click({position:ring});
    await ready("burst/203133/1");
    assert.deepEqual((await snapshot()).up,[203121,203133]);
    const rect=await volume.boundingBox();
    await page.mouse.move(rect.x+110,rect.y+120);
    await page.mouse.down();
    await page.mouse.move(rect.x+190,rect.y+158,{steps:4});
    await page.mouse.up();
    await page.waitForURL(/yaw=32/,{timeout:2300});
    const camera=page.url();
    await page.reload();
    await ready("burst/203133/1");
    assert.equal(page.url(),camera);
    await page.click("#resetAngle");
    assert.doesNotMatch(page.url(),/yaw=/);
    await page.click('[data-view="layers"]');
    const run=async id=>{
      await page.selectOption("#run",id);
      await ready(id+"/");
    };
    await run("busy");
    await ready("busy/200889/1");
    assert.equal(await page.isVisible("#faultKey"),false);
    assert.match(await page.innerText("#meta"),/logical failure/);
    assert.equal((await snapshot()).live.length,10);
    assert.equal((await snapshot()).messages,111);
    await page.click('[data-view="trail"]');
    await page.selectOption("#span","163");
    const activity=()=>page.evaluate(()=>({
      tiles:space.scene.tiles.map(v=>v.slot),
      events:space.scene.events.map(({kind,n,sub,id,k,mask})=>[kind,n,sub,id,k,mask]),
      guides:space.scene.guides
    }));
    const linear=await activity();
    assert.equal(new Set(linear.tiles).size,28);
    assert.equal(linear.events.filter(e=>e[0]==="in").length,782);
    assert.equal(linear.events.filter(e=>e[0]==="up").length,65);
    for(const [z,fraction] of linear.guides)assert.equal(fraction,z/163);
    await page.selectOption("#depthScale","log");
    const log=await activity();
    assert.deepEqual(log.events,linear.events);
    assert.deepEqual(log.tiles,linear.tiles);
    assert.deepEqual(log.guides.map(v=>v[0]),[0,7,19,55,163]);
    for(const [z,fraction] of log.guides)
      assert(Math.abs(fraction-Math.log1p(z/7)/Math.log1p(163/7))<1e-10);
    await page.reload();
    await ready("busy/200889/1");
    assert.equal(await page.inputValue("#depthScale"),"log");
    await run("pass");
    await page.selectOption("#span","163");
    await seek(200889);
    assert.equal((await activity()).events.filter(e=>e[0]==="in").length,27);
    await page.selectOption("#depthScale","linear");
    await page.click('[data-view="layers"]');
    await run("retry");
    await seek(421451);
    assert.match(await page.innerText("#detail"),/Cancel at D5/);
    await seek(136300);
    assert.match(await page.innerText("#readouts"),/X·W1 \+ X·W2/);
    for(const width of [390,320]){
      await page.setViewportSize({width,height:820});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    await page.setViewportSize({width:1360,height:870});
    for(const id of ["pass","burst"])await run(id);
    await page.click('[data-view="tracks"]');
    await page.click("#auto");
    await page.selectOption("#span","240");
    assert.match(await page.innerText("#which"),/W5/);
    assert.match(await page.innerText("#context"),/L3 Z · 39\/108/);
    assert.match(await page.innerText("#heading"),/T delivered/);
    assert.equal(await page.locator("#planes button.lit").count(),1);
    assert.equal(await page.locator("#tour button").count(),19);
    await page.selectOption("#event","deep");
    await page.click("#prevEvent");
    await ready("burst/203169/1");
    assert.match(await page.innerText("#context"),/L2 → L3/);
    const pathPoint = await page.evaluate(()=>{
      const p=scope.targets.find(q=>q.n===203133 && q.k===2 && q.slot==="W5");
      return {x:p.x,y:p.y};
    });
    await page.locator("#evolution").click({position:pathPoint});
    await ready("burst/203133/");
    assert.match(await page.innerText("#which"),/W5 · locked/);
    await page.selectOption("#chapter",{label:"W5 · delayed exit"});
    await ready("burst/203263/1");
    assert.match(await page.innerText("#context"),/exits with no toggle/);
    await page.selectOption("#span","1312");
    await page.waitForFunction(()=>scope.b-scope.a===1312);
    await page.click("#expand");
    assert.equal(await page.isVisible("#evolution"),false);
    assert.match(page.url(),/large=1/);
    await page.reload();
    await ready("burst/203263/1");
    await page.click("#expand");
    assert.equal(await page.isVisible("#evolution"),true);
    await page.selectOption("#chapter",{label:"W5 · three X faults"});
    await ready("burst/203113/1");
    assert.match(await page.innerText("#context"),/Three deliberately added/);
    await page.selectOption("#span","240");
    const wire = await page.evaluate(()=>({x:14,y:scope.top+(scope.names.indexOf("W5")+.5)*scope.dy}));
    await page.locator("#evolution").click({position:wire});
    assert.match(await page.innerText("#which"),/W5 · locked/);
    await page.locator("#tour button").nth(10).click();
    assert(await page.evaluate(()=>scope.a<=t&&t<scope.b));
    await page.waitForFunction(()=>document.getElementById("position").textContent.includes("Rotation 10/15"));
    await page.click("#nextBlock");
    await page.waitForFunction(()=>document.querySelector("#block").value==="21");
    await page.selectOption("#run","retry");
    await ready("retry/421450/1");
    await seek(4251);
    assert.doesNotMatch(await page.innerText("#detail"),/Cancel at W2 X \(4,0\)/);
    assert.match(await page.innerText("#detail"),/W2 X \(4,0\) · age 1/);
    await seek(421450);
    await page.locator("#back").click();
    await ready("retry/421449/3");
    await page.keyboard.press("Shift+ArrowRight");
    await ready("retry/421450/3");
    await page.locator("#next").click();
    await ready("retry/421451/1");
    assert.match(await page.innerText("#detail"),/Cancel at D5/);
    const url=page.url();
    await page.reload();
    await ready("retry/421451/1");
    assert.equal(page.url(),url);
    await page.selectOption("#chapter",{label:"CHECK 1 · reject"});
    await ready("retry/199584/");
    assert.match(await page.innerText("#decision"),/1111 ⊕ 1100 = 0011/);
    await page.selectOption("#event","branch");
    await page.click("#nextEvent");
    await page.waitForFunction(()=>document.getElementById("decision").innerText.includes("T 1 "));
    await page.selectOption("#chapter",{label:"Bell projections"});
    await ready("retry/422016/");
    assert.match(await page.innerText("#heading"),/XX F0–W0.*ZZ W5–W6/);
    assert.match(await page.innerText("#which"),/W5/);
    assert.match(await page.innerText("#detail"),/No motion/);
    assert.match(await page.getAttribute("#evolution","aria-label"),/1 promotion on W5/);
    assert.match(await page.getAttribute("#evolution","aria-label"),/421,972 ⊕ Z·W5/);
    const contribution=await page.evaluate(()=>{
      const m=scope.targets.findLast(q=>q.n===421972&&q.slot==="W5"&&q.k===1);
      return {x:m.x,y:m.y};
    });
    await page.locator("#evolution").click({position:contribution});
    await ready("retry/421972/");
    assert.match(await page.innerText("#readouts"),/Exit ⊕ Z·W5/);
    await page.selectOption("#run","pass");
    await ready("pass/");
    await page.selectOption("#chapter",{label:"Dock decision"});
    await ready("pass/224280/");
    assert.match(await page.innerText("#decision"),/0 ⊕ 1 = 1/);
    await page.locator("#planes button").nth(1).click();
    await page.click("#field");
    await page.click("#play");
    await page.waitForFunction(()=>Number(document.getElementById("tick").value)>23);
    await page.click("#play");
    for(const width of [390,320]){
      await page.setViewportSize({width,height:820});
      assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    }
    assert.deepEqual(errors,[]);
    console.log("Handoff, upset, failure, history, playback and mobile checks passed");
  } finally {
    await browser.close();
  }
})().catch(e=>{console.error(e);process.exitCode=1});
