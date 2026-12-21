// node tests/exchange.cjs
const assert=require("node:assert/strict");

// §4.4, Construction 4.3 and Fig. 7. A local experiment on a pair of lanes,
// starting immediately after layer 1. Track the *states* through SWAPs on
// four fixed physical sites. The output Pauli belongs to one gate location.
const ids=["A","B","u","v"];
const moving=id=>id==="A"||id==="B";

function simulate(mode,pair="XX",crossing="A"){
  if(mode!=="direct"&&mode!=="crossed")throw new RangeError("Unknown exchange");
  if(!/^[IXYZ]{2}$/.test(pair))throw new RangeError("Expected a two-output Pauli");
  if(!moving(crossing))throw new RangeError("Choose the A or B crossing");
  // 0 and 1 are the two odd-row sites carrying A and B.
  // 2 and 3 are the next even row, occupied by return states u and v.
  // The endpoint order fixes which output gets the first Pauli.
  const gate=(a,b,selected)=>({a,b,error:selected?pair:"II"});
  const layers=mode==="direct"
    ? [[gate(2,0),gate(3,1)],[gate(3,2,true)]]
    : [[gate(3,0,crossing==="A"),gate(2,1,crossing==="B")],[]];
  const frames=[ids.map(id=>({id,error:"I"}))];
  for(const layer of layers){
    const prev=frames.at(-1), next=prev.slice();
    for(const {a,b,error} of layer){
      // Disjoint gates. The only injected fault follows the ideal SWAP.
      next[a]=error[0]==="I"?prev[b]:{id:prev[b].id,error:error[0]};
      next[b]=error[1]==="I"?prev[a]:{id:prev[a].id,error:error[1]};
    }
    frames.push(next);
  }
  const output=frames.at(-1);
  const damaged=q=>q.error!=="I";
  return {mode,pair,crossing,layers,frames,
    weight:output.slice(2).filter(damaged).length,
    returned:output.slice(0,2).filter(damaged).length};
}

const labels=frame=>frame.map(q=>q.id).join("");
const errors=frame=>frame.map(q=>q.error).join("");
const gates=layer=>layer.map(g=>[g.a,g.b].sort().join("")).sort().join(" ");

for(const p of "IXYZ")for(const q of "IXYZ")for(const crossing of "AB"){
  const direct=simulate("direct",p+q,crossing);
  const crossed=simulate("crossed",p+q,crossing);
  // Sites 0,1 carry the advancing slot after layer 1. Sites 2,3
  // hold the return states on the next even row. The only operations
  // are layer 2 and the next tick's layer 0 on those sites.
  assert.equal(gates(direct.layers[0]),"02 13");
  assert.equal(gates(direct.layers[1]),"23");
  assert.equal(gates(crossed.layers[0]),"03 12");
  assert.equal(gates(crossed.layers[1]),"");
  assert.equal(labels(direct.frames[1]),"uvAB");
  assert.equal(labels(direct.frames[2]),"uvBA");
  assert.equal(labels(crossed.frames[1]),"vuBA");
  assert.equal(labels(crossed.frames[2]),"vuBA");
  assert.equal(errors(direct.frames[1]),"IIII");
  assert.equal(errors(direct.frames[2]),"II"+q+p);
  const result=crossing==="A"?q+"II"+p:"I"+q+p+"I";
  assert.equal(errors(crossed.frames[1]),result);
  assert.equal(errors(crossed.frames[2]),result);
  const ws=Number(p!=="I")+Number(q!=="I");
  assert.equal(direct.weight,ws);
  assert.equal(direct.returned,0);
  assert.equal(crossed.weight,Number(p!=="I"));
  assert.equal(crossed.returned,Number(q!=="I"));
  for(const model of [direct,crossed]){
    assert.equal(labels(model.frames[0]),"ABuv");
    assert.equal(errors(model.frames[0]),"IIII");
    assert.equal(model.layers.flat().filter(g=>g.error!=="II").length,Number(ws>0));
    for(const layer of model.layers){
      const endpoints=layer.flatMap(g=>[g.a,g.b]);
      assert.equal(new Set(endpoints).size,endpoints.length);
    }
  }
}
assert.throws(()=>simulate("crossed","XI","Q"),/crossing/);
assert.throws(()=>simulate("direct","XYX"),/Pauli/);

assert.throws(()=>simulate("unknown"),/exchange/);
console.log("Direct and crossed exchanges passed for all 16 Pauli pairs and both crossings");
