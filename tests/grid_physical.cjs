// Render a small physical shot across all ticks. Follow actual groups
// through the control callbacks, with a recording 2D surface.
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm"),assert=require("node:assert/strict");
const {run,local,bare,encoder,marked}=JSON.parse(fs.readFileSync(0,"utf8"));
const source=["diagrams","system","extraction","recovery","wires","paint","line","compiled","ribbon_draw","array",
              "grid_address","grid_feedback","grid_overview","grid_physical","fault_delta","fault_trail"]
  .map(f=>fs.readFileSync(path.join(__dirname,"../php/web",f+".js"),"utf8")).join("\n");
const strokes=new Set(),elements=new Map(),labels=[];
function $(id){
  if(!elements.has(id))elements.set(id,{dataset:{},setAttribute(){},replaceChildren(...args){this.options=args},
    addEventListener(event,fn){this[event]=fn}});
  return elements.get(id);
}
function finite(...args){for(const v of args)assert.ok(Number.isFinite(v))}
const ctx={save(){},restore(){},beginPath(){},fill(){},clip(){},setLineDash(a){this.dash=a.length},
  stroke(){strokes.add([this.strokeStyle,this.dash].join())},
  fillText(text,...args){
    assert.doesNotMatch(String(text),/undefined|NaN/);finite(...args);
    labels.push({text:String(text),x:args[0],y:args[1]});
  }};
for(const key of ["setTransform","fillRect","moveTo","lineTo","arc","rect"])ctx[key]=finite;
const canvas=$("gpCanvas");
Object.assign(canvas,{clientWidth:980,clientHeight:560,getContext:()=>ctx,setPointerCapture(){}});
const join=(...args)=>args.join(" ");
let tick,shot=run;
const view=vm.runInNewContext(source+"\ngridPhysical",{
  $,Option:function(){},pause(){},heading:join,block:join,line:join,
  recordings:{microscope:{encoder}},seek
});
function seek(t,playing=false){
  labels.length=0;
  tick=t;
  view.draw(shot,shot.events.findIndex(e=>e.tick===t),t,playing);
}
const html=()=>$("inspector").innerHTML;
function action(label){
  const gp=html().match(new RegExp('data-gp="([0-9]+)">'+label))?.[1];
  assert.ok(gp,label+" missing in "+html());
  $("inspector").click({target:{closest:()=>({dataset:{gp}})}});
}
for(let t=0;t<run.ticks;t++){
  seek(t);
  assert.equal($("gpGroup").options.length,run.physical[t].length);
  assert.match(html(),/checks agree/);
  assert.doesNotMatch(html(),/NaN|undefined|Infinity/);
}
const e=run.events.find(e=>e.kind==="exchange"&&e.tick>=run.setup_ticks);
seek(e.tick);
assert.ok(labels.some(l=>l.text==="Cell / group")); // fixed on first open
$("gpSites").onclick();
assert.match(html(),/Bell pair .* CX/);
action("Follow i0b d0");
action("Follow i0b d0 →");
assert.match(html(),/Measure · primary · 2/);
for(const dir of ["primary","remote"])for(let axis=0;axis<2;axis++){
  const read=e["to_"+dir][0],bits=e[dir+"_fix"];
  const bit=axis?read.xx:read.zz,op=axis?"Z":"X";
  seek(e.tick);
  view.report(dir,0,axis);
  assert.match(html(),/MZ/);
  action("Decoded bit");
  assert.ok(html().includes("State bit "+bit)||html().includes("→ bit "+bit));
  action("Fix "+op+" = "+bits[axis]);
  assert.equal(tick,e.tick+run.slots);
  assert.ok(html().includes("broadcasts "+bits[axis]));
  const mark=view.bookmark(),widths=view.widths();
  assert.ok(widths[0]>widths[1]);
  if(dir==="primary"&&axis===0){
    view.close();
    view.draw(local,local.events.findIndex(e=>e.tick===tick),tick);
    view.resume(mark);
    assert.match(html(),/Copy/);
    const relay=view.bookmark();
    assert.equal(mark.stage,relay.stage);
    assert.equal(mark.wire,relay.wire);
    view.close();
    seek(tick);
    view.resume(relay);
    assert.ok(html().includes("broadcasts "+bits[axis]));
  }
  $("gpUse").onclick();
  assert.ok(html().includes("The classical input is "+bits[axis]));
  action("Link CX");
  assert.equal(tick,e.tick);
}
for(const id of ["gpBlock","gpGate","gpPrev","gpNext","gpBell","gpPlus","gpMinus","gpFit"])$(id).onclick();
const hit={pointerId:1,offsetX:425,offsetY:180};
canvas.onpointerdown(hit);
canvas.onpointerup(hit);
const seen=new Set();
for(let i=0;i<run.stats.swap_faults;i++){
  $("gpSwap").onclick();
  assert.match(html(),/:swap\./);
  seen.add([tick,$("gpGroup").value,$("gpClock").value].join());
}
assert.ok(seen.size>1);
assert.ok(strokes.has("#00816d,2")&&strokes.has("#8c97ac,2"));
view.close();

// Each graph comes from the measured group's actual output. Follow in
// both directions, including successive addresses and back-to-back slots.
const pick=dataset=>$("gpDiagram").onclick({target:{closest:()=>({dataset})}});
const pane=$("gpDiagram");
Object.assign(pane,{scrollLeft:0,clientWidth:380,scrollWidth:900,
  getBoundingClientRect:()=>({left:0,right:380}),
  querySelector:selector=>{
    assert.match(selector,/aria-current/);
    assert.match(pane.innerHTML,/aria-current="true"/);
    return {getBoundingClientRect:()=>({left:680,right:710})};
  }});
for(shot of [run,local,bare]){
  const exchange=shot.events.find(e=>e.kind==="exchange"&&e.tick>=shot.setup_ticks);
  for(const id of [0,1,2,3]){
    seek(exchange.tick);
    const dir=id<2?"primary":"remote",axis=id%2;
    $("gpRoute").onchange({target:{value:String(id)}});
    pick({fbReport:"1"});
    const start=view.bookmark();
    assert.equal(start.probe.hop,1);
    assert.equal(start.probe.axis,axis);
    assert.equal(start.probe.dir,dir);
    const value=exchange[dir+"_fix"][axis];
    const steps=[];
    while(!$("gpForward").disabled){
      $("gpForward").onclick();
      steps.push(view.bookmark().probe.step);
      assert.doesNotMatch($("gpDiagram").innerHTML,/NaN|undefined|Infinity/);
      assert.ok(steps.length<=12);
    }
    assert.deepEqual(steps.slice(-3),shot.levels?["tap","fan","pulse"]:["return","tap","pulse"]);
    assert.equal(tick,exchange.tick+shot.slots);
    assert.ok(html().includes("The classical input is "+value));
    assert.ok(html().includes("Pauli is "+(value?"enabled":"disabled")));
    for(let i=0;i<steps.length;i++)$("gpBack").onclick();
    assert.equal(tick,exchange.tick);
    assert.equal(view.bookmark().probe.step,"read");
    assert.equal(view.bookmark().probe.hop,1);
    assert.match(html(),/MZ/);
    pick({fbNode:"C0"});
    assert.match($("gpOperation").textContent,/no active writer/);
    assert.match(html(),/No Bell meter drives this input/);
    pick({fbNode:"final"});
    assert.ok($("gpOperation").textContent.includes("= "+value));
    pick({fbNode:"tap"});
    assert.equal(tick,exchange.tick+shot.slots);
    assert.match(html(),/Tap/);
  }
  view.close();
}
assert.ok(pane.scrollLeft>0);

// One fault is removed by the local recovery. Another changes the Bell
// report at the next relay, and the bit returns four ticks later.
shot=marked;
seek(260);
$("gpFixed").onclick();
function getLabel(pattern){
  const label=labels.find(l=>pattern.test(l.text));
  assert.ok(label,pattern+" missing at "+tick);
  return label;
}
const ruler=[];
for(const t of [260,267,268,271,272,370]){
  seek(t);
  ruler.push([getLabel(/^0–/).x,getLabel(/^P\s+q/).y,getLabel(/^\(2,2\)\s+q/).y]);
  // Outlines and historical reports do not count as live groups.
  assert.equal($("gpGroup").options.length,marked.physical[t].length);
  const live=t===267,recalled=t===268||t===271;
  assert.equal(labels.some(l=>/^(XX|ZZ) [01]$/.test(l.text)),live||recalled);
  if(live)getLabel(/^Exchange at t 267/);
  if(recalled)getLabel(/^From t 267 .* t 271/);
  if(!live&&!recalled)getLabel(/^Idle/);
  assert.equal($("gpExchange").hidden,live);
}
for(const coordinate of ruler)assert.deepEqual(coordinate,ruler[0]);
getLabel(/^P\s+q2$/);getLabel(/^P\s+q3$/);
const longest=view.widths()[1];
seek(260);
assert.ok(view.widths()[1]<longest); // counts still describe the active tick
$("gpExchange").onclick();
assert.equal(tick,267);
// A Sites close-up of the Bell measurement stays in place while the
// active group changes to memory and then the correction.
view.report("primary",1,0);
const measurementRuler=labels.filter(l=>/^\d+$/.test(l.text)&&l.y===16);
assert.ok(measurementRuler.length>0);
for(const t of [268,271]){
  seek(t,true);
  assert.deepEqual(labels.filter(l=>/^\d+$/.test(l.text)&&l.y===16),measurementRuler);
}
$("gpFixed").onclick();
seek(268);
$("gpExchange").onclick();
assert.equal(tick,267);
$("gpFit").onclick();
seek(260);
assert.ok(labels.some(l=>l.text==="Group"));
assert.ok(!labels.some(l=>/^Bell pairs/.test(l.text)));
$("gpFixed").onclick();
seek(265);
$("gpFault").onclick();
assert.ok($("trail").innerHTML.includes("q13:x.prepare:1:Z"));
assert.ok($("legend").innerHTML.includes("Affected by selected fault"));
seek(266);
assert.ok($("trail").hidden);
assert.ok(!$("legend").innerHTML.includes("Affected by selected fault"));
assert.ok(!$("legend").innerHTML.includes("Tracked wire"));
$("gpSwap").onclick();
assert.equal(tick,511);
assert.ok($("trail").innerHTML.includes("i1b:swap.727.2.d:0:X"));
assert.match($("gpOperation").textContent,/Follow M3/);
const changed=()=>[...pane.innerHTML.matchAll(/data-fb-(?:node|report)="(.*?)" data-affected="true"/g)]
  .map(m=>m[1]);
const expected=["2","R2","R1.1","R2.0","final","return","tap","fan","pulse"];
assert.deepEqual(changed(),expected);
assert.ok(!pane.innerHTML.includes("#6045d9"));
strokes.clear();
$("gpFit").onclick();
assert.ok(strokes.has("#c44a0d,2"));
action("Follow i1b d0 →");
assert.match(html(),/Measure · primary · 3/);
assert.deepEqual(changed(),expected);
while(!$("gpForward").disabled)$("gpForward").onclick();
assert.equal(tick,515);
assert.deepEqual(changed(),expected);
assert.ok($("legend").innerHTML.includes("Affected by selected fault"));
seek(512);
assert.ok($("trail").innerHTML.includes("Correction at tick 515"));
seek(515);
assert.deepEqual(changed(),expected);
assert.equal(view.bookmark().probe.step,"tap");
seek(511);
view.report("primary",2,0);
action("Input fault · B2");
assert.deepEqual(changed(),expected);
$("gpFit").onclick();
canvas.onpointerdown(hit);
canvas.onpointerup(hit);
assert.ok($("trail").hidden);
assert.ok($("legend").innerHTML.includes("Tracked wire"));

