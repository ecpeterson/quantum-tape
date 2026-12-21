// Numerical reference for one open surface-code patch. See docs/planar.md.
const assert=require("node:assert/strict");
const {patch,simulate,inspect}=require("./planar_reference.cjs");

function validateSchedule(g){
  assert.equal(g.checks.length,2*g.d*(g.d-1));
  assert.equal(g.data.length,g.d*g.d+(g.d-1)**2);
  const order=new Map();
  for(const [layer,gates] of g.layers.entries()){
    const used=new Set();
    for(const [a,b] of gates){
      assert.ok(!used.has(a)&&!used.has(b));
      used.add(a);used.add(b);
      const c=g.cells[a].basis?a:b, q=a+b-c;
      assert.equal(g.cells[q].basis,undefined);
      assert.equal(a===c,g.cells[c].basis==="X");
      const dx=g.cells[a].x-g.cells[b].x,dy=g.cells[a].y-g.cells[b].y;
      assert.equal(Math.abs(dx)+Math.abs(dy),1);
      assert.ok(!order.has(c+","+q));
      order.set(c+","+q,layer);
    }
  }
  assert.equal(order.size,g.links.length);
  for(const c of g.checks){
    const colors=c.edges.map(e=>g.cells[e.q].color);
    assert.equal(new Set(colors).size,colors.length);
    assert.ok(c.edges.some(e=>e.q===c.out));
    assert.ok([3,4].includes(c.edges.length));
    if(c.basis!=="X")continue;
    // An X ancilla is a control, and must touch both shared data
    // before the Z ancilla, or both after it, to cancel its cross term.
    const data=c.edges.map(e=>e.q);
    for(const z of g.checks.filter(s=>s.basis==="Z")){
      const shared=z.edges.filter(e=>data.includes(e.q));
      if(!shared.length)continue;
      assert.equal(shared.length,2);
      const before=shared.map(({q})=>order.get(c.i+","+q)<order.get(z.i+","+q));
      assert.equal(before[0],before[1]);
    }
  }
}

for(const d of [3,5,7,9]){
  const g=patch(d);
  validateSchedule(g);
  for(const q of g.data) for(const m of [1,2,3]){
    const input=[];
    input[q.i]=m;
    const steps=simulate(g,{input}), read=steps.find(s=>s.stage==="measure");
    for(const c of g.checks){
      const affected=c.edges.some(e=>e.q===q.i)&&!!(c.mask&m);
      assert.equal(read.bits[c.i],Number(affected));
    }
    const last=steps.at(-1);
    assert.equal(last.bits.some(Boolean),false);
    assert.equal(inspect(g,last.frame).weight,0);
  }

  // Check closed strings, including both nontrivial logical generators.
  for(const mask of [1,2,3]){
    const input=new Uint8Array(g.size);
    for(let i=0;i<g.side;i+=2){
      input[g.id(i,0)]^=mask&1;
      input[g.id(0,i)]^=mask&2;
    }
    const last=simulate(g,{input}).at(-1);
    assert.equal(last.bits.some(Boolean),false);
    assert.equal(inspect(g,last.frame).logical,["I","X","Z","Y"][mask]);
  }
  for(const c of g.checks){
    const input=new Uint8Array(g.size);
    for(const e of c.edges)input[e.q]=3^c.mask;
    assert.equal(inspect(g,input).logical,"I");
  }

  // Each return hop updates both incident checks by exactly the parity
  // of the data changes. The estimate must agree with an independent
  // syndrome on random pre-existing data when extraction is perfect.
  for(let seed=0;seed<5;seed++){
    const input=Uint8Array.from(g.cells,q=>(seed+3*q.i+q.x*q.y)%4);
    const steps=simulate(g,{input});
    for(const s of steps.slice(5)){
      for(const c of g.checks){
        const parity=c.edges.reduce((p,e)=>p^(s.frame[e.q]&c.mask),0);
        assert.equal(Boolean(s.bits[c.i]),Boolean(parity));
      }
    }
    assert.equal(steps.at(-1).bits.some(Boolean),false);
  }
}

const g=patch(5);
const opts={seed:7,p:.005};
const steps=simulate(g,opts);
assert.deepEqual(steps,simulate(g,opts));
assert.notDeepEqual(steps,simulate(g,{...opts,seed:8}));
// The two late faults leave four real defects but only one reported check.
// A noiseless round on the residual data closes the remaining chain.
assert.deepEqual(steps.flatMap(s=>s.faults.map(f=>[s.layer,f.i,f.name])),[
  [1,g.id(1,3),"X"], [2,g.id(6,7),"X"],
]);
const read=steps.find(s=>s.stage==="measure");
assert.equal(read.bits.reduce((n,b)=>n+b,0),1);
assert.equal(read.bits[g.id(1,2)],1);
assert.equal(inspect(g,read.frame).defects,4);
const last=steps.at(-1);
assert.equal(last.bits.some(Boolean),false);
assert.equal(inspect(g,last.frame).defects,3);
const carry=simulate(g,{input:last.frame});
const fixed=carry.at(-1).frame;
assert.deepEqual(inspect(g,fixed),{defects:0,weight:3,logical:"I"});
// The final mask is the X stabilizer at (0,3).
const stabilizer=new Uint8Array(g.size);
for(const e of g.cells[g.id(0,3)].edges)stabilizer[e.q]=1;
assert.deepEqual(fixed,stabilizer);

const allFlips=simulate(g,{logic:1});
assert.equal(allFlips[5].faults.length,g.checks.length);
assert.equal(allFlips[6].faults.length,g.links.length);
assert.throws(()=>simulate(g,{p:1.01}));
assert.throws(()=>patch(4));

// A deliberate failure of the simple sweeping rule, despite zero
// final syndrome. The endpoints lie on opposite sides of the midline.
const input=[];
input[g.id(2,4)]=input[g.id(4,4)]=1;
assert.equal(inspect(g,simulate(g,{input}).at(-1).frame).logical,"X");

console.log("Planar memory and cellular decoder checks passed.");
