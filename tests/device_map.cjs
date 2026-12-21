require("./replay_env.cjs")(verify);

async function verify(){
  function playbackView(advance){
    // Observe the transform actually sent to the canvas. A constant zoom
    // *factor* can still rescale the circuit when the live groups change.
    const create=circuitCanvas,canvas=$("netlist");
    let p;
    circuitCanvas=(...args)=>p=create(...args);
    const tap=()=>p.gates.find(g=>g.control?.name==="CS"&&g.control.delay===8);
    const camera=()=>[p.x0,p.y0,p.dx,p.dy].map(v=>+v.toFixed(6));
    const wheel=(x,y)=>canvas.onwheel({deltaY:-1,offsetX:x,offsetY:y,preventDefault(){}});
    function hold(ticks,adjust){
      const start=time===end?0:time;
      let before=camera();
      $("play").onclick();
      assert.deepEqual(camera(),before,"Play moved the viewport");
      for(let i=1;i<=ticks;i++){
        advance();
        assert.equal(time,start+i);
        assert.deepEqual(camera(),before,"1D viewport moved at tick "+time);
        if(i===1&&adjust){
          adjust();
          assert.notDeepEqual(camera(),before);
          before=camera();
        }
      }
      $("play").onclick();
    }
    switchSlot(0,55);
    $("mapFit").onclick();
    const {x,y}=tap();
    for(let i=0;i<15;i++)wheel(x,y);
    canvas.onpointerdown({offsetX:480,offsetY:180});
    canvas.onpointermove({offsetX:427,offsetY:149});
    canvas.onpointerup({});
    assert.equal(tap().control.value,0);
    hold(1);
    assert.equal(tap().control.value,1);
    // Following the pulse to the second CS arm and between taps updates
    // the inspector without moving the Sites or Stage close-up.
    atlas.click(tap().x,tap().y);
    $("mapGate").onclick();
    hold(2);
    assert.match($("inspector").innerHTML,/Issued at t 48/);
    $("mapBlock").onclick();
    hold(2,()=>wheel(501,226)); // the user's new zoom takes effect during playback
    switchSlot(0,7);
    $("mapFit").onclick();
    atlas.zoom(4,501,226);
    hold(2); // the longer CS groups enter the array
    switchSlot(0,95);
    $("mapFit").onclick();
    atlas.zoom(15,tap().x,tap().y);
    const pin=tap();
    hold(1); // the head of the array drains, but S8 is still live
    assert.ok(Math.hypot(tap().x-pin.x,tap().y-pin.y)<1e-6);
    switchSlot(r.width-1,end);
    $("mapFit").onclick();
    atlas.zoom(4,501,226);
    hold(1); // replaying from the last tick restarts at zero
    $("mapFit").onclick();
    circuitCanvas=create;
  }
  try{
    assert.ok(atlas.visible());
    assert.ok(strokes.has("#00806c,2")&&strokes.has("#8993a9,2")&&strokes.has("#426da7,0"));
    for(let i=0;i<3;i++){
      $("example").onchange({target:{selectedIndex:i}});
      const g=fabric.layout(r);
      let count=0,magic=0,quantumSwaps=0;
      const portHeights=new Map();
      for(let t=0;t<r.elapsed;t++){
        const used=fabric.tick(g,t);
        // Include both missing-arm boundaries. Every live wire belongs
        // to exactly one compiled group, even where two issues meet.
        const events=follow.byTick.get(t)??[];
        const a=ribbonArray.build(r,t,recordings.microscope.encoder,follow.faults,events);
        assert.equal(a.liveWidth,Math.max(...a.rows.map(row=>row.g.width)));
        assert.ok(a.liveWidth<=a.width);
        for(const row of a.rows)for(const [i,b] of row.regs.entries()){
          const y=row.y+i*row.g.block;
          if(!portHeights.has(b.idx))portHeights.set(b.idx,y);
          assert.equal(y,portHeights.get(b.idx));
        }
        const registers=a.rows.flatMap(row=>row.regs.map(b=>b.name));
        assert.deepEqual(registers.sort(),used.filter(b=>b.live).map(b=>b.name).sort());
        assert.equal(a.transports,a.rows.reduce((s,row)=>s+2*row.g.height*(row.g.width-1),0));
        quantumSwaps+=a.quantumSwaps;
        assert.equal(a.rows.flatMap(row=>row.faults).length,events.length);
        for(const line of a.controls)for(const n of line.nodes){
          if(!n.tap)continue;
          const {row,part,b,pulse}=n.tap;
          assert.equal(n.delay,b.s+Number(b.path==="CS.b"));
          assert.equal(n.source,t-n.delay);
          assert.equal(n.value??0,Number(!!pulse?.active));
          assert.equal(a.expand(row).value(part.a,part.gate)-5,n.value??0);
        }
        for(const row of a.rows){
          if(!row.faults.length)continue;
          const line=a.expand(row);
          assert.deepEqual(line.failures,[]);
          const key=f=>[f.raw,f.x,f.phase,f.wire].join("/");
          assert.deepEqual(row.faults.map(key).sort(),line.faults.map(key).sort());
        }
        for(const row of used){
          if(!row.exit){
            const dest=g.rows[row.next];
            assert.equal(dest.s,(row.s+1)%r.width);
            assert.equal(dest.path,row.path);
          }
          if(!row.live)continue;
          if(!row.exit)assert.ok(row.event);
          if(!row.event)continue;
          if(row.event.recovery?.length)count++;
          for(const inj of row.event.injections??[]){
            magic++;
            if(g.L)assert.equal(wiring.tree(inj,g.n).at(-1)[0].output,inj.decoded);
          }
          for(const pass of row.event.recovery??[]){
            const tree=wiring.tree(pass,g.n);
            assert.equal(tree.length,g.L);
            assert.equal(wiring.root(pass,g.n).syndrome,tree.at(-1)[0].syndrome);
            assert.equal(wiring.root(pass,g.n).output,tree.at(-1)[0].output);
            let action=0n;
            for(const [level,nodes] of tree.entries()){
              const stride=7**level;
              for(const n of nodes)for(let k=0;k<7;k++){
                if((n.change>>k)&1)
                  action^=((1n<<BigInt(stride))-1n)<<BigInt((n.group*7+k)*stride);
              }
            }
            assert.equal(action,BigInt(pass.repair));
          }
        }
      }
      assert.equal(count,r.stats.recoveries);
      assert.equal(magic,r.stats.injections);
      assert.equal(quantumSwaps,r.swap_counts[g.L]);
      for(const f of follow.faults){
        const b=fabric.tick(g,f.e.tick).find(b=>b.live&&b.name===f.info.register);
        assert.ok(b,f.raw);
        const {x,y}=fabric.sitePoint(g,b,f.info);
        assert.ok(x>=0&&x<g.width&&y>=b.y&&y<b.y+g.n,f.raw);
      }
      atlas.centre("block");atlas.centre("gate");atlas.zoom(.7,420,210);
      atlas.click(475,220);
      for(const t of [0,9,38,58,105,110])seek(t);
      seek(58);
      atlas.centre("fit");
      // A delayed control tap opens its source bit without moving the visit.
      const scale=circuitCanvas($("netlist"),g,{x:g.width/2,y:g.height/2,z:1});
      scale.finish("Test",[]);
      atlas.click(scale.X(1),scale.Y(g.stations[1].top-.25));
      assert.match($("mapReadout").textContent,/route.MR.1.*source tick 57/);
      $("bitBack").onclick();
      assert.equal(time,58);
      $("lens-signals").onclick();
      seek(12);
      assert.match($("mapReadout").textContent,/Issue 12/);
      assert.match($("inspector").innerHTML,/Metronome.*12 … 252.*Protected output/s);
      const layout=interfaceLayout(r,12),clock=layout.banks[0];
      const overview=circuitCanvas($("netlist"),layout,{x:0,y:0,z:1});
      overview.finish("Test",[]);
      atlas.click(overview.X(clock.x(0)),overview.Y(clock.pos(0,0)));
      assert.equal($("inspectBit").disabled,false);
      $("inspectBit").onclick();
      assert.match($("mapReadout").textContent,/clock.inject.*source tick 12/);
      $("bitBack").onclick();
      const flips=Array.from(bitFaults(r));
      assert.equal(flips.length,r.stats.classical_faults);
      for(const f of flips){
        const bit=protectedBit(r,f);
        assert.equal(bit.actual,bit.result);
        assert.ok(bit.events.includes(f.plane));
        numbersInRange(bit.pin.x,bit.width);
        numbersInRange(bit.pin.y,bit.height);
      }
      function numbersInRange(x,limit){assert.ok(x>=0&&x<limit)}
      if(g.L===2){
        const target=flips.find(f=>f.stage==="control.inject"&&f.t===5&&f.wire===1);
        assert.equal(target.plane,49+287);
        const bit=protectedBit(r,target);
        assert.notEqual(bit.before,bit.result);
      }
      if(flips.length){
        strokes.clear();
        $("bitFault").onclick();
        assert.ok(strokes.has("#c44a0d,2"));
        assert.match($("mapReadout").textContent,/net flip/);
        atlas.centre("gate");
        $("bitBack").onclick();
        assert.match($("mapReadout").textContent,/Issue/);
      }
      atlas.centre("gate");
      switchSlot(1,58);
      $("lens-device1d").onclick();
      assert.ok(atlas.compiled());
      assert.equal($("ribbonBar").hidden,false);
      assert.match($("inspector").innerHTML,/CS.a0 \+ CS.b1/);
      assert.match($("inspector").innerHTML,/checks agree/);
      $("rbStation").onchange({target:{value:"4"}});
      assert.equal($("rbSlide").value,12);
      if(g.L===2){
        $("laneGroup").onchange({target:{value:"1"}});
        assert.match($("inspector").innerHTML,/CS.b1 d7/);
      }
      for(const button of ["rbCross","rbNext","rbPrev","rbGate","rbPhase1","rbPhase2"]){
        $(button).onclick();
        assert.match($("inspector").innerHTML,/checks agree/);
      }
      $("rbSection").onchange({target:{value:"1"}});
      atlas.centre("fit");atlas.zoom(1.1,410,240);atlas.click(470,318);
      switchSlot(1,58);
      $("ribbonReg").onchange({target:{value:"q1"}});
      assert.match($("inspector").innerHTML,/Compiled visit · q1</);
      $("rbSlide").oninput({target:{value:$("rbSlide").max}});
      assert.ok($("rbNext").disabled);
      if(g.L===1){
        // Playback uses the same interval while entering and leaving a
        // sampled fault, even if the physical layer slider is elsewhere.
        switchSlot(12,21);
        let advance,delay;
        globalThis.setTimeout=(fn,ms)=>{advance=fn;delay=ms};
        $("play").onclick();
        const cadence=delay;
        assert.ok(cadence>0);
        advance();
        assert.equal(time,22);
        assert.equal(delay,cadence);
        advance();
        assert.equal(time,23);
        $("play").onclick();
        playbackView(()=>advance());
        delete globalThis.setTimeout;
        switchSlot(12,22);
        $("rbFault").onclick();
        assert.match($("inspector").innerHTML,/q12:z.prepare:0:Y/);
        assert.match($("legend").innerHTML,/Affected by selected fault/);
        assert.equal($("trail").hidden,false);
        $("rbCross").onclick();
        assert.match($("inspector").innerHTML,/Cross into lane 1/);
        ribbon.follow({rbUse:""});
        assert.match($("inspector").innerHTML,/q12 d0 changes from qubit · clean frame to qubit · X/);
        ribbon.follow({rbWire:"0"});
        assert.match($("inspector").innerHTML,/Data<.*q12 d0/);
        // Following either output of the CNOT keeps the full trace.
        // At fit scale it includes solid quantum and dashed bit wires.
        const hasStroke=color=>[...strokes].some(s=>s.startsWith(color+","));
        for(const lens of ["device","device1d"]){
          strokes.clear();
          atlas.select(lens);
          assert.ok(strokes.has("#c44a0d,0")&&strokes.has("#c44a0d,2"),lens);
          assert.ok(!hasStroke("#7e55bd80"));
        }
        seek(23);
        const dest=faultTrail.focus(r,23,"q12");
        assert.equal(dest.wire,0);
        assert.equal(Number($("rbStation").value),dest.x);
        assert.match($("trail").innerHTML,/No difference survives/);
        strokes.clear();
        seek(24);
        assert.equal($("trail").hidden,true);
        assert.doesNotMatch($("legend").innerHTML,/Affected by selected fault|Tracked wire/);
        assert.ok(!hasStroke("#c44a0d")&&!hasStroke("#7e55bd80"));
        // Scrubbing back to the source tick restores the same branches.
        seek(22);
        assert.match($("trail").innerHTML,/Continues in q12/);
        const frame=ribbonArray.build(r,time,recordings.microscope.encoder,follow.faults,follow.byTick.get(time));
        const fit=circuitCanvas($("netlist"),frame,{x:frame.width/2,y:frame.height/2,z:1});
        fit.finish("Test",[]);
        const row=frame.byName.get("q12");
        atlas.click(fit.X(.24),fit.Y(row.y+.5));
        assert.equal($("trail").hidden,true);
        assert.match($("legend").innerHTML,/Tracked wire/);
        const mark=row.faults[0];
        atlas.click(fit.X(ribbonDraw.site(mark.x,mark.phase)),fit.Y(row.y+row.g.column(mark.x).map(mark.wire)+.5));
        assert.match($("legend").innerHTML,/Affected by selected fault/);
        assert.equal(scope.hit,mark.hit);
      }
      switchSlot(1,58);
      $("ribbonReg").onchange({target:{value:"CS.b1"}});
      atlas.centre("fit");
      assert.ok(atlas.compiled());
      assert.match($("mapReadout").textContent,/33 registers · 23 parallel groups/);
      assert.match($("inspector").innerHTML,/CS.a0 \+ CS.b1/);
      const device=ribbonArray.build(r,time,recordings.microscope.encoder,follow.faults,follow.byTick.get(time)??[]);
      const scale1d=circuitCanvas($("netlist"),device,{x:device.width/2,y:device.height/2,z:1});
      scale1d.finish("Test",[]);
      // A data wire at the last station wraps to the first station.
      const endRow=device.byName.get("q11");
      atlas.click(scale1d.X(.24),scale1d.Y(endRow.y+.5));
      assert.match($("inspector").innerHTML,/Follow q11 d0 to S0/);
      ribbon.follow({rbPort:""});
      assert.equal(time,59);
      assert.equal($("rbSlide").value,0);
      assert.match($("inspector").innerHTML,/S0 · q11/);
      atlas.centre("block");atlas.centre("gate");
      $("rbNext").onclick();
      atlas.centre("fit");
      assert.equal($("rbSlide").value,1);
      atlas.centre("gate");
      assert.equal($("rbSlide").value,1);
      if(!$("rbSwap").disabled){
        $("rbSwap").onclick();
        assert.match($("inspector").innerHTML,/This SWAP adds/);
        assert.match($("inspector").innerHTML,/checks agree/);
      }
      $("lens-device").onclick();
      assert.equal($("ribbonBar").hidden,true);
    }
    if(!browserEngine.offline)return;
    const form=$("simulate");
    $("simLevel").value="2";
    $("simLevel").onchange();
    $("simMatch").onclick();
    assert.match($("simBudget").textContent,/17,272,387,202 live quantum SWAPs/);
    assert.ok(Math.abs(r.swap_counts[2]*$("simSwap").value-12)<.2);
    $("simSwap").value="0";
    $("simGate").value="0";
    $("simLogic").value="0";
    $("simWire").value="0";
    $("simSeed").value="341";
    await form.onsubmit({preventDefault(){}});
    assert.equal(r.seed,341,$("simStatus").textContent);
    assert.equal(r.lanes,49);
    assert.equal(r.stats.physical_faults,0);
    atlas.select("device1d");
    assert.match($("inspector").innerHTML,/checks agree/);
    $("simLevel").value="1";
    $("simMatch").onclick();
    $("simGate").value=".00002";
    $("simSeed").value="7";
    await form.onsubmit({preventDefault(){}});
    assert.equal(r.seed,7);
    assert.equal(r.swap_p,4e-8);
    assert.equal(r.stats.swap_faults,14);
    assert.equal(follow.faults.filter(f=>f.swap).length,r.stats.swap_faults);
    assert.ok(follow.faults.length);
    assert.ok(atlas.compiled());
    assert.ok($("inspector").innerHTML.includes(follow.faults[0].raw));
    assert.equal(Object.keys(recordings.systems).length,4);
    assert.equal($("simRun").hidden,false);
    atlas.select("device1d");
    const seen=new Set();
    for(let i=0;i<r.stats.swap_faults;i++){
      $("rbSwap").onclick();
      const {swap,raw}=scope.hit;
      seen.add(raw);
      assert.equal($("rbSlide").value,3*swap.x+swap.phase);
      assert.ok($("inspector").innerHTML.includes(raw));
      assert.match($("inspector").innerHTML,/This SWAP adds/);
      assert.match($("inspector").innerHTML,/checks agree/);
    }
    assert.equal(seen.size,r.stats.swap_faults);
    // The walkthrough in docs/ribbon.md. Follow the faulty ancilla onto
    // the data wire, then follow that data to the next ring station.
    const ancilla=follow.faults.find(f=>f.raw==="q5:swap.2500.1.a:3:Y");
    $("sequence").onclick({target:{closest:()=>({dataset:{hit:String(ancilla.id)}})}});
    assert.equal(time,43);
    assert.match($("inspector").innerHTML,/clean frame → qubit · Y/);
    $("rbPrev").onclick();
    assert.match($("inspector").innerHTML,/State<.*clean frame<\/b>/);
    $("rbNext").onclick();
    ribbon.follow({rbUse:""});
    ribbon.follow({rbUse:""});
    assert.equal($("rbStation").value,2656);
    assert.match($("inspector").innerHTML,/q5 d3 changes from qubit · clean frame to qubit · X/);
    ribbon.follow({rbWire:"15"});
    assert.match($("inspector").innerHTML,/Follow q5 d3 to S7/);
    ribbon.follow({rbPort:""});
    assert.equal(time,44);
    assert.equal(follow.q,5);
    assert.match($("inspector").innerHTML,/State<.*qubit · Y/);
    $("rbSlide").oninput({target:{value:$("rbSlide").max}});
    assert.match($("inspector").innerHTML,/State<.*clean frame/);

    // The selector itself must switch the compiled drawing. A blank
    // seed keeps this shot for comparisons, even on a noisy layout.
    const local=r,oldMax=$("rbSlide").max;
    $("simSeed").value="";
    $("simLayout").value="broadcast";
    const switching=$("simLayout").onchange();
    assert.equal($("simCancel").hidden,false);
    assert.match($("simDepth").innerHTML,/4,176.*1,284/);
    assert.match($("simBudget").textContent,/131,949,748 live quantum SWAPs.*56.2%/);
    await switching;
    assert.equal(r.broadcast,true,$("simStatus").textContent);
    assert.equal(r.seed,local.seed);
    assert.equal(time,44);
    assert.equal(follow.q,5);
    assert.equal($("rbSlide").value,$("rbSlide").max);
    assert.ok($("rbSlide").max<oldMax);
    assert.match($("inspector").innerHTML,/q5 d3/);
    assert.match($("details").innerHTML,/Longest group.*Local.*Fast/s);
    assert.equal(r.swap_p,4e-8);
    assert.equal(r.stats.swap_faults,6);
    assert.equal(r.stats.quantum_swaps,131949748);
    assert.equal(Object.keys(recordings.systems).length,5);
    for(let i=0;i<r.stats.swap_faults;i++){
      $("rbSwap").onclick();
      assert.match($("inspector").innerHTML,/This SWAP adds/);
      assert.match($("inspector").innerHTML,/checks agree/);
    }
    seek(56);
    $("slot").onchange({target:{value:"0"}});
    ribbon.follow({rbFan:""});
    assert.match($("inspector").innerHTML,/CS.a0 f0 sends 1 to 6 other flags/);
    seek(13);
    $("rbTrace").onclick();
    assert.equal(time,56);
    assert.match($("inspector").innerHTML,/CS control came from issue 48/);
    assert.match($("inspector").innerHTML,/13,910 \/ 5,128/);
    {
      atlas.centre("fit");
      const frame=ribbonArray.build(r,time,recordings.microscope.encoder,follow.faults,follow.byTick.get(time)??[]);
      const display=circuitCanvas($("netlist"),frame,{x:frame.width/2,y:frame.height/2,z:1});
      display.finish("Test",[]);
      ringControls.draw(display,frame.controls);
      const pin=display.gates.find(g=>g.control?.name==="CS"&&g.control.delay===8);
      atlas.click(pin.x,pin.y);
      assert.match($("inspector").innerHTML,/Tap at S8.*CS.a/s);
      for(const d of [9,0,12,13]){
        ribbon.follow({rbDelay:String(d)});
        assert.equal(time,48+d);
        assert.match($("inspector").innerHTML,/Issued at t 48.*CS q0 q1/s);
        if(d===9)assert.match($("inspector").innerHTML,/CS.b → q1 f0/);
      }
      $("rbTrace").onclick();
      assert.equal(time,56);
    }
    ribbon.follow({rbWire:"31"});
    const fast=r;
    const change=layout=>{
      $("simLayout").value=layout;
      return $("simLayout").onchange();
    };
    // Return to a recording when all parameters match. Map the
    // broadcast tap to the corresponding local relay, then back again.
    atlas.centre("fit");
    await change("local");
    assert.equal(r,local);
    assert.equal(time,56);
    assert.equal(follow.q,0);
    assert.equal($("rbStation").max,13909);
    assert.match($("inspector").innerHTML,/CS.a0 f5 → CS.a0 f6/);
    assert.match($("details").innerHTML,/aria-current="true">\s*Local/);
    await change("broadcast");
    assert.equal(r,fast);
    assert.equal($("rbStation").max,5127);
    assert.match($("inspector").innerHTML,/CS.a0 f0 sends 1 to 6 other flags/);
    assert.match($("inspector").innerHTML,/Control copy<.*CS.a0 f6/);
    ribbon.follow({rbUse:""});
    assert.match($("inspector").innerHTML,/q0 d6/);
    assert.match($("inspector").innerHTML,/CS.a0 d6/);
    await change("local");
    assert.match($("inspector").innerHTML,/CS.a0 f6 is 1 and enables/);
    assert.match($("details").innerHTML,/Longest group.*13,910.*5,128/s);
    atlas.select("device");
    await change("broadcast");
    assert.equal(atlas.compiled(),true);
    assert.match($("details").innerHTML,/Longest group/);
    assert.equal(time,56);
    // Editing rates invalidates any cached shot. A failure or a
    // cancellation should leave the visible circuit and selector in sync.
    $("simSwap").value="1";
    await change("local");
    assert.match($("simStatus").textContent,/Reduce the fault rates/);
    assert.equal(r,fast);
    assert.equal($("simLayout").value,"broadcast");
    assert.equal($("simSwap").value,"1");
    $("simSwap").value="1e-9";
    const pending=change("local");
    $("simCancel").onclick();
    await pending;
    assert.match($("simStatus").textContent,/cancelled/);
    assert.equal(r,fast);
    assert.equal($("simLayout").value,"broadcast");
    assert.equal($("simLayout").disabled,false);
    $("example").onchange({target:{selectedIndex:3}});
    assert.equal($("simLayout").value,"local");
    assert.equal(r.stats.swap_faults,14);
    // Explicitly requested faults in an export remain part of the
    // experiment when changing layout, unlike sampled SWAP locations.
    $("example").onchange({target:{selectedIndex:1}});
    const fixed=r.forced_faults;
    assert.equal(fixed.length,1);
    await change("broadcast");
    assert.equal(r.broadcast,true,$("simStatus").textContent);
    assert.deepEqual(r.forced_faults,fixed);
    assert.ok(Array.from(bitFaults(r)).some(f=>f.stage==="control.inject"&&f.t===5&&f.wire===1&&f.plane===336));
  }finally{browserEngine.cancel()}
}
