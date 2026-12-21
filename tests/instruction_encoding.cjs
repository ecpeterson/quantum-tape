// The panel must use the recorded wire and chip values, including errors.
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm"),assert=require("node:assert/strict");
const {ring,grid}=JSON.parse(fs.readFileSync(0,"utf8"));
const source=fs.readFileSync(path.join(__dirname,"../php/web/instruction.js"),"utf8");
const host={firstElementChild:{},lastElementChild:{},open:true};
const view=vm.runInNewContext(source+"\ninstructionView",{
  $:id=>{assert.equal(id,"instructionEncoding");return host}
});
const text=html=>html.replace(/<\/i><i [^>]+>/g,"").replace(/<[^>]+>/g," ").replace(/\s+/g," ");
function draw(run,t){
  view.draw(run,t,run.device);
  assert.equal(host.hidden,false);
  const html=host.firstElementChild.innerHTML+host.lastElementChild.innerHTML;
  assert.doesNotMatch(html,/NaN|undefined|Infinity/);
  return text(html);
}

assert.match(draw(ring,48),/CS 011 → CS 011/);
assert.match(draw(ring,32),/T 100 → T 100/);
assert.match(draw(ring,48),/Bit 0 · 0 1000 0000000111111111 0000000111111111 1000/);
assert.match(draw(ring,ring.ticks),/Drain · no new issue/);
assert.match(draw(grid,239),/Access 111 → Access 111/);
assert.match(draw(grid,239),/Bit 2 · 3 0001 1010101010101011 1010101010101011 0001/);
assert.match(draw(grid,239),/Host XOR · t 239 From t 236, 237, 238, 239 Bit 2 0 ⊕ 0 ⊕ 0 ⊕ 1 = 1/);
assert.match(draw(ring,48),/Host XOR · t 48 From t 51 /);
assert.match(draw(grid,232),/Address bit 1 → 1.*Address · 2 1010/);

// Distinct lower and upper wire inputs can both be active on a noisy shot.
ring.extra.decoded[48]=1;
ring.inbound.received[0]="1"+ring.inbound.received[0].slice(1);
ring.inbound.pulses="0"+ring.inbound.pulses.slice(1);
assert.match(draw(ring,48),/CS 011 → T 111/);
assert.match(draw(ring,0),/Bit 0 · 0 0000 0000000000000000 1000000000000000 0000/);
assert.match(draw(ring,0),/Received 1000000000000000 Recovered marks 0000000000000000/);
assert.match(host.lastElementChild.innerHTML,/class="now changed"/);
assert.match(draw({...ring,extra:null},48),/CS 11 → CS 11/);

host.open=false;
view.draw(grid,239,"grid");
host.open=true;
host.ontoggle();
assert.match(text(host.lastElementChild.innerHTML),/Host XOR · t 239/);
view.draw({},0,"grid");
assert.equal(host.hidden,true);
