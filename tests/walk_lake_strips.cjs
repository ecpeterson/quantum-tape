// Every lab projection must show identical forward motion and port timing.
const assert=require("node:assert/strict");
const {pathToFileURL}=require("node:url");
const {chromium}=require("playwright");

(async()=>{
  const browser=await chromium.launch({channel:process.env.CHROME_CHANNEL||undefined});
  try{
    const page=await browser.newPage({viewport:{width:1370,height:930}}),errors=[];
    page.on("pageerror",e=>errors.push(e.message));
    await page.goto(pathToFileURL("build/walking-lake.html").href+"#lake=pass&view=trail&cam=lab");
    await page.waitForFunction(()=>document.body.dataset.ready?.startsWith("pass/"));
    const at=await page.evaluate(()=>R.flyby.apertures[0]);
    assert.equal(at.wait,136);
    const n0=at.join-at.wait;
    // No walking displacement is lost during the local joins, wait, XX,
    // split or recovery. Reproduce the address independently of the RTL.
    const check=await page.evaluate(()=>{
      let count=0;
      for(const run of runs){
        for(const a of run.contacts){
          const home=i=>{
            const slot=run.life[i].slot;
            const r="FWDV".indexOf(slot[0]),col=+slot[1]+(r===1&&+slot[1]>=5);
            // Read the B reset phase directly from the serial image. A
            // images reset all four lanes at the same laboratory origin.
            const phase=run.binary[0]==="b"?parseInt(run.binary[3],16):0;
            return [r,(col+(r>=2?phase:0))%(r<2?8:9),r<2?8:9];
          };
          const [r,x,m]=home(a.a),[s,y,N]=home(a.b);
          if(a.axis){
            if(r+1!==s)return "bad row";
            if(r!==1){
              if(x!==y||m!==N)return "nonlocal XX";
            }else{
              count++;
              if(a.stop-a.start!==16)return "wrong duration";
              for(let k=0;k<16;k++){
                const t=a.start+k;
                if((16*x+t)%(16*m)!==k||(16*y+t)%(16*N)!==k)return "misaligned port";
              }
            }
          }else if(r!==s||(x+1)%m!==y)return "nonlocal ZZ";
        }
      }
      return count;
    });
    assert.equal(check,17);
    for(const camera of ["layers","trail","tracks"]){
      await page.click('[data-view="'+camera+'"]');
      for(const n of [n0,n0+1,at.join-1,at.join,at.join+7,at.split-1,at.split,at.guard-1,at.guard]){
        const got=await page.evaluate(async n=>{
          await go(n,1);
          const vol=space.on(),o=vol?space.scene:view;
          return {
            links:o.bridges.length,
            counters:vol?o.lab.strips:null,
            origins:vol?null:["W5","D5"].map(q=>{
              const i=R.life.findIndex(a=>a.slot===q&&a.birth<=n&&endOf(a)>n);
              const a=pos[i];
              return mod((a.x-view.left)/view.pitch,a.row.span/view.pitch);
            }),
            owners:[bankSlot(1,0),bankSlot(2,0)],
            heading:$("heading").textContent
          };
        },n);
        assert.equal(got.links,n>=at.join&&n<at.split?13+n%2:0);
        if(n<at.join)assert.match(got.heading,/Align W5 and D5/);
        if(n===at.join)assert.deepEqual(got.owners,["W5","D5"]);
        if(n===at.split)assert.match(got.heading,/guard · 328 rounds/);
        if(got.counters){
          assert.deepEqual(got.counters.map(x=>x.offset),[n%128,n%128,n%144,n%144]);
          assert(got.counters.every(x=>x.moving));
        }else{
          const expected=[((96+n)%128)/16,((80+n)%144)/16];
          for(const [i,x] of got.origins.entries())assert(Math.abs(x-expected[i])<1e-8);
        }
      }
    }
    await page.evaluate(()=>go(R.terminal+43,1));
    assert.match(await page.innerText("#moment"),/stationary probe/);
    await page.click('[data-view="port"]');
    await page.click("#portLive");
    await page.waitForFunction(()=>document.body.dataset.ready?.startsWith("carry/"));
    for(const k of [0,1,7,9,15,19,20]){
      const t=at.split+16*k;
      const check=await page.evaluate(async t=>{
        await go(t,1);
        const hops=R.flyby.hops.filter(a=>a[0]===t);
        return bellPort.scene.routes.every((r,i)=>r.owner.label===bellPort.scene.panels[hops[i][3]].label);
      },t);
      assert(check);
    }
    assert.deepEqual(errors,[]);
    console.log("All seventeen apertures, local adjacency, continuous motion and unequal bank wraps passed");
  }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
