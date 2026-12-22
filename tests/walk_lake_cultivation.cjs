// One clock for the physical station, the moving decoder and the program.
// Open the same local viewer visitors use. No circuit simulator is needed.
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1430,height:1120}});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    const url=pathToFileURL("build/walking-lake.html").href;
    const ready=(id,t)=>page.waitForFunction(([id,t])=>document.body.dataset.ready?.startsWith(id+"/"+t+"/"),[id,t]);
    const stage=()=>page.getAttribute("#stationView","data-layer");
    const route=label=>page.locator("#cultRoute button").filter({hasText:label}).first().click();
    const move=k=>page.locator("#stationLayer").evaluate((el,k)=>{
      el.value=k;
      el.dispatchEvent(new Event("input"));
    },k);
    await page.goto(url+"#lake=carry");
    await ready("carry",201383);
    await page.click("#tryCult");
    await ready("cult",127);
    assert.equal(await stage(),"75");
    assert.match(await page.innerText("#stationPick"),/Y fault · F0 \(7, 11\) · CX control ↔ \(6, 10\)/);
    assert.match(await page.innerText("#stationCounts"),/262\/304 reports · 227\/269 checks ready/);
    assert.match(await page.innerText("#stationResult"),/decision at tick 128/);
    assert.doesNotMatch(await page.innerText("#cultRoute"),/Accept|Reject/);
    assert.equal(await page.getAttribute("#lab","aria-pressed"),"true");
    assert.match(await page.innerText("#packets"),/Cultivate T → D4/);
    await page.click("#truth");
    assert.doesNotMatch(await page.innerText("#stationPick"),/fault/);
    assert.equal(await page.evaluate(()=>space.scene.faults.length),0);
    await page.click("#truth");
    await page.click("#stationPrev");
    assert.doesNotMatch(await page.innerText("#narration"),/fault/);
    await page.click("#stationRewind");
    await ready("cult",115);
    assert.equal(await stage(),"0");
    await page.click("#gatePanel summary");
    // Check all gate boundaries against the whole-machine bus. In
    // particular, gates 24 and 25 are single-qubit T and T dagger.
    const observed=await page.evaluate(async()=>{
      const layers=[];
      for(let k=0;k<77;k++){
        const range=document.getElementById("stationLayer");
        range.value=k;
        range.dispatchEvent(new Event("input"));
        layers.push([t,gateDisplay.layer,+document.getElementById("stationView").dataset.layer,
          document.getElementById("gateCount").textContent]);
      }
      return layers;
    });
    for(const [k,[t,g,l]] of observed.entries()){
      assert.equal(6*t+g,691+k);
      assert.equal(l,k);
    }
    assert.match(observed[8][3],/\b1 T\b/);
    assert.match(observed[23][3],/\b7 T\b/);
    assert.match(observed[34][3],/7 T†/);
    await page.locator("#gateLayers button").nth(4).click();
    assert.equal(await stage(),"75");
    assert.match(page.url(),/sub=4/);
    await page.reload();
    await ready("cult",127);
    assert.equal(await stage(),"75");
    await page.selectOption("#slice","3");
    assert.equal(await stage(),"75");
    await page.click("#gatePanel summary");
    await page.click("#stationNext");
    assert.equal(await stage(),"76");
    assert.match(await page.innerText("#stationCounts"),/304\/304 reports · 269\/269/);
    assert.doesNotMatch(await page.innerText("#stationResult"),/ACCEPT/);
    await page.click("#stationNext");
    await ready("cult",128);
    assert.match(await page.innerText("#stationResult"),/ACCEPT.*X frame.*4 of 48 differ/);
    assert.match(await page.innerText("#stationPick"),/2 X and 2 Z/);
    assert.match(await page.innerText("#stationLegend"),/X = 1 ⊕ 1 ⊕ 1 = 1/);
    assert.equal((await page.innerText("#detail")).match(/Hit on F0/g).length,4);
    await route("F0 pairs");
    await ready("cult",129);
    assert.equal(await page.inputValue("#zoom"),"F0");
    assert.equal((await page.innerText("#detail")).match(/Cancel at F0/g).length,2);
    assert.equal(await page.isVisible("#stationView"),false);
    await route("X / Y");
    await ready("cult",8480);
    assert.match(await page.innerText("#memoryUse"),/MX D4/);

    await page.click("#tryCult");
    await ready("cultRetry",116);
    assert.equal(await stage(),"8");
    assert.match(await page.innerText("#stationPick"),/Z fault · F7 \(124, 2\) · T$/);
    await move(27);
    assert.match(await page.innerText("#stationResult"),/No odd checks/);
    await move(28);
    assert.match(await page.innerText("#stationResult"),/Odd checks 8 · pending/);
    await move(75);
    await page.click("#stationPlay");
    await ready("cultRetry",128);
    assert.match(await page.innerText("#stationResult"),/REJECT.*7 fired/);
    assert.match(await page.innerText("#stationPick"),/Check 8 · r8\(1\) = 1/);
    assert.match(await page.innerText("#stationLegend"),/8, 10, 31, 33, 88, 89, 90/);
    assert.equal(await page.locator("#packets button").first().getAttribute("aria-current"),"step");
    assert.doesNotMatch(await page.innerText("#detail"),/Hit on F0/);
    await page.locator("#cultRoute button").filter({hasText:"Seed"}).last().click();
    await ready("cultRetry",244);
    assert.equal(await stage(),"8");
    assert.match(await page.innerText("#stationPhase"),/Try 2/);
    assert.doesNotMatch(await page.innerText("#stationPick"),/fault/);
    await route("Decision 256");
    await ready("cultRetry",256);
    assert.match(await page.innerText("#stationResult"),/ACCEPT.*XZ frame.*0 of 48 differ/);
    assert.match(await page.innerText("#stationPick"),/0 X and 0 Z/);
    assert.match(await page.innerText("#cultRoute"),/Reject 128/);
    await route("Bell XX");
    await ready("cultRetry",2080);
    assert.equal(await page.getAttribute("#portView","aria-pressed"),"true");
    assert.match(await page.innerText("#portCaption"),/XX round 1/);
    await route("D4");
    await ready("cultRetry",6160);
    await route("X / Y");
    await ready("cultRetry",8480);
    assert.match(await page.innerText("#memoryUse"),/MY D4/);
    await route("Z₂");
    await ready("cultRetry",9184);
    assert.match(await page.innerText("#memoryUse"),/m1.*Z2/);

    await page.setViewportSize({width:390,height:865});
    await route("Reject 128");
    await ready("cultRetry",128);
    assert.equal(await page.isVisible("#stationView"),true);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),390);
    await page.selectOption("#run","dirRaw");
    await ready("dirRaw",2944);
    assert.equal(await page.isVisible("#cultRoute"),false);
    assert.equal(await page.isVisible("#stationView"),false);
    assert.deepEqual(errors,[]);
    console.log("Cultivation layers, strict rejection, retry, outgoing F0 signs, Bell timing and both read bases passed");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
