// §5.3. One followable slot per track. The x/z strings can exceed the
// precision of JS numbers, so read them as arbitrary-width bit masks.
const follow = {q:0, group:0, faults:[]};
const visit = (q,t) => r.tracks[q]?.[t-q];
const laneBits = pair => BigInt(pair[0]) | BigInt(pair[1]);
const bitAt = (plane,i) => Number((BigInt(plane) >> BigInt(i)) & 1n);
const symbolAt = (pair,i) => ["·","X","Z","Y"][bitAt(pair[0],i)+2*bitAt(pair[1],i)];
const observed = e => e.op!=="I" || e.faults.length || laneBits(e.correction)!==0n;
const xml = s => String(s).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
const fmt = n => n.toLocaleString("en-US");

function pulseText(e){
  if(e.injections.length){
    const fixups=e.injections.map(m=>m.decoded?(m.dagger?"S†":"S"):"I").join(" · ");
    const bits=e.injections.map(m=>m.decoded).join(" ");
    return `Magic ${e.injections.length>1?"states":"state"}   →   MZ = ${bits}   →   ${fixups}`;
  }
  if(e.op==="MR") return `Z readout = ${e.result}   →   prepare |1⟩`;
  if(e.op==="H") return `Transversal H across ${fmt(r.lanes)} lanes`;
  return e.path==="mem"?`Memory transport   →   station ${e.station}`:`Auxiliary path   →   ${e.path}`;
}

function residualText(e){
  if(e.residual && e.residual!=="I") return `<span class="danger">Logical ${xml(e.residual)}</span>`;
  if(e.stabilizer) return "I · stabilizer";
  if(laneBits(e.after)) return "I · correctable";
  return '<span class="success">Clear</span>';
}
