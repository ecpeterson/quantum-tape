const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm"),assert=require("node:assert/strict");
const {ring,grid,near}=JSON.parse(fs.readFileSync(0,"utf8"));
const source=["diagrams","system","grid_steps","program"].map(name=>
  fs.readFileSync(path.join(__dirname,"../php/web",name+".js"),"utf8")).join("\n");
const host={};
let choice;
const view=vm.runInNewContext(source+"\nprogramView",{
  $:id=>{assert.equal(id,"program");return host},
  seek:t=>choice={t},switchSlot:(q,t)=>choice={q,t}
});
function draw(run,t){
  view.draw(run,t,run.device);
  const markup=host.innerHTML;
  assert.doesNotMatch(markup,/NaN|undefined|Infinity/);
  return markup;
}
function click(dataset){host.onclick({target:{closest:()=>({dataset})}})}

assert.equal(view.issueLabel(ring,0),"Initialize");
assert.equal(view.issueLabel(ring,48),"CS q0 q1");
assert.match(draw(ring,48),/Issue<\/span><strong>CS q0 q1/);
assert.match(draw(ring,56),/Taps<\/span><strong>CS q0 q1/);
assert.match(draw(ring,58),/On data<\/span><strong>CS q0 q1/);
assert.match(draw(ring,67),/data-instruction="4" aria-current="true"/);
assert.match(draw(ring,19),/data-instruction="0" aria-current="true"/);
click({instruction:"3"});
assert.deepEqual(choice,{q:0,t:58});
click({slot:"2"});
assert.deepEqual(choice,{q:2,t:19});
assert.match(draw(ring,99),/Readout<\/span><strong>11/);
assert.match(draw(grid,239),/H q35.*Fetch.*Exchange · slot 3.*t 247/s);
click({instruction:"1"});
assert.deepEqual(choice,{t:247});
assert.match(draw(grid,247),/Phase<\/span><strong>Apply/);
assert.match(draw(grid,511),/M q35.*Return.*t 503/s);
assert.match(draw(grid,515),/Correct · slot 3/);
assert.doesNotMatch(draw(grid,0),/data-instruction="\d+" aria-current="true"/);
const gate=draw(grid,370);
assert.match(gate,/CS q0 q35 · 220 ticks/);
assert.match(gate,/24 teleportation \+ 192 local routing \+ 4 gate/);
assert.match(gate,/q0 in slot 2, q35 in slot 3/);
click({stepTick:"260"});
assert.deepEqual(choice,{t:260});
assert.match(draw(grid,260),/Bell · t 267/);
click({stepTick:"267"});
assert.deepEqual(choice,{t:267});
assert.match(draw(grid,270),/Awaiting correction.*X from ZZ .*Z from XX/s);
click({bellHelp:""});
assert.match(host.innerHTML,/Two simultaneous transfers.*Primary · slot 3 · q35.*M1.*M8/s);
click({stepTick:"267",dir:"primary",hop:"2"});
assert.deepEqual(choice,{t:267});
assert.match(draw(grid,271),/Correct · slot 3.*Hide Bell chains/s);
click({bellHelp:""});
assert.doesNotMatch(host.innerHTML,/Two simultaneous transfers/);
assert.match(draw(grid,292),/Local SWAP.*CS for SWAP.*Turn 6 \/ 12/s);
assert.match(draw(grid,475),/Return.*Remote slot 3.*Bell · t 475/s);
assert.match(draw(near,284),/28 ticks.*Exchange slots 2 and 3 to bring q34 and q35/s);
click({bellHelp:""});
assert.match(draw(near,292),/Bell measurements · t 291.*Primary · slot 3 · q35/s);
assert.match(draw(near,294),/Correct · slot 2.*Primary slot 2.*Bell measurements · t 290/s);
assert.match(draw(near,295),/Correct · slot 3.*Primary slot 3.*Bell measurements · t 291/s);
assert.match(draw(near,298),/q34 in slot 2, q35 in slot 3/);

