const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");
(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true,args:["--disable-background-networking","--no-first-run"]});
  try{
    const page=await browser.newPage({viewport:{width:1280,height:940}});
    const errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    const ready=(id,t)=>page.waitForFunction(([id,t])=>document.body.dataset.ready?.startsWith(id+"/"+t+"/"),[id,t]);
    const seek=t=>page.evaluate(n=>go(n,1),t);
    const layer=k=>page.locator("#gateLayers button").nth(k).click();
    const count=()=>page.innerText("#gateCount");
    const detail=()=>page.innerText("#gateDetail");
    const url=pathToFileURL("build/walking-lake.html").href;
    await page.goto(url+"#lake=dirRaw&t=4008&cam=lab&view=trail&span=112&gates=0");
    await ready("dirRaw",4008);
    assert.equal(await count(),"233 RZ · 140 RX");
    await seek(4010);
    assert.equal(await count(),"135 RZ · 140 RX");
    await seek(976);
    assert.match(await count(),/1 raw T/);
    await seek(3991);
    await layer(5);
    assert.match(await count(),/MX/);
    await seek(3994);
    await layer(2);
    assert.match(await count(),/CX/);
    assert.match(page.url(),/gates=2/);
    await seek(4368);
    assert.equal(await count(),"No instructions");
    await page.goto(url+"#lake=dirRetry&t=419848&cam=lab&view=trail&span=112&gates=1");
    await ready("dirRetry",419848);
    assert.match(await count(),/CX/);
    await layer(0);
    await seek(419864);
    const n=async()=>Number((await count()).match(/(\d+) RZ/)[1]);
    const first=await n();
    await seek(419866);
    assert.equal(first-await n(),98);
    assert.match(await page.innerText("#gateRound"),/34 physical panels/);
    await layer(4);
    for(const [t,links] of [[402975,0],[402976,7],[402991,7],[402992,0]]){
      await seek(t);
      assert.equal(await page.locator("#gatePanel").getAttribute("data-crossings"),String(links));
      assert.match(await detail(),new RegExp(links+" W–D CX"));
    }
    await page.setViewportSize({width:390,height:844});
    await seek(402984);
    for(let k=0;k<6;k++)await layer(k);
    assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
    assert.match(await detail(),/active sites/);
    await page.selectOption("#run","pass");
    await page.waitForFunction(()=>document.body.dataset.ready?.startsWith("pass/"));
    assert(await page.isHidden("#gatePanel"));
    assert.deepEqual(errors,[]);
    console.log("RTL gates · raw T, MX, MY, reset, retry, forward port, held diagnostic and mobile view passed");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
