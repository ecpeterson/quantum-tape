// Check the public program selector, exported bytes, provenance, and preview.
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");
(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined,headless:true});
  try{
    const errors=[];
    const page=await browser.newPage({viewport:{width:1440,height:1020},colorScheme:"light"});
    page.on("pageerror",e=>errors.push(e.message));
    const ready=id=>page.waitForFunction(p=>document.body.dataset.ready?.startsWith(p+"/"),id);
    await page.goto(pathToFileURL("build/walking-lake.html").href);
    await ready("tht");
    const ids=await page.locator("#run option").evaluateAll(nodes=>nodes.map(x=>x.value));
    assert.deepEqual(ids.slice(-5).sort(),["burst","busy","carry","pass","retry"]);
    assert.deepEqual(ids.slice(0,-5),["tht","train","cult","cultRetry","dirRaw","dirRetry","auto01","reuse"]);
    assert.equal(ids.length,13);
    const files=new Set();
    for(const id of ids){
      await page.selectOption("#run",id);await ready(id);
      const link=page.locator("#download");
      const name=await link.getAttribute("download");
      const bytes=fs.readFileSync("build/programs/"+name);
      files.add(name);
      const handoff=name==="handoff.lake";
      assert.equal(await page.isVisible("#handoffInput"),handoff);
      if(handoff) {
        assert.equal((await page.textContent("#handoffBytes")).replaceAll(" ","").toLowerCase(),bytes.toString("hex"));
        assert.match(await page.textContent("#handoffListing"),/PORT.*retry 00/);
      }
      assert.deepEqual(Buffer.from((await link.getAttribute("href")).split(",")[1],"base64"),bytes);
      assert.match(await page.innerText("#profile"),(name.includes("cultivated")||name.startsWith("fixed-y"))?/strict cultivation in RTL/:/weighted matching/);
      if(process.argv.includes("--preview") && id==="dirRaw"){
        await page.evaluate(()=>document.fonts.ready);
        await page.screenshot({path:"docs/walking-processor.png"});
      }
    }
    assert.equal(files.size,8);
    await page.click("#tryT");
    await ready("dirRaw/2944");
    const [download]=await Promise.all([page.waitForEvent("download"),page.click("#download")]);
    assert.deepEqual(fs.readFileSync(await download.path()),fs.readFileSync("build/programs/direct-raw.lake"));
    assert.deepEqual(errors,[]);
    console.log("Thirteen forward recordings, eight distinct programs, station profiles and exact downloads passed");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
