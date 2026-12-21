// §2.2.1 n.5 and §2.5. An alternative experiment with an open-boundary
// surface code and a small, synchronous cellular decoder. See docs/planar.md.
// It acts on one memory patch, independently of the concatenated Steane ring.
const X=1, Z=2, pauli=["I","X","Z","Y"];
const directions=[[0,-1],[-1,0],[1,0],[0,1]];

function patch(d){
  if(![3,5,7,9].includes(d)) throw new RangeError("Choose distance 3, 5, 7 or 9.");
  const side=2*d-1, size=side*side, id=(x,y)=>y*side+x;
  const cells=[], checks=[], data=[], links=[], layers=directions.map(()=>[]);
  for(let y=0;y<side;y++) for(let x=0;x<side;x++){
    const i=id(x,y);
    const cell={x,y,i,edges:[]};
    cells.push(cell);
    if((x+y)%2===0){
      // Four fixed colors select disjoint two-endpoint matchings on
      // both check lattices. No check can be claimed twice in a phase.
      cell.color=2*(x%2)+((x+y)%4)/2;
      data.push(cell);
    }else{
      // "mask" is the error plane this check detects.
      cell.mask=x%2?X:Z;
      cell.basis=x%2?"Z":"X";
      // Static outward arrows are part of the local controller layout.
      const dir=(x%2?x:y)<d-1?-1:1;
      cell.out=x%2?i+dir:i+dir*side;
      checks.push(cell);
    }
  }
  for(const c of checks) directions.forEach(([dx,dy],layer)=>{
    const x=c.x+dx, y=c.y+dy;
    if(x<0||x>=side||y<0||y>=side) return;
    const q=id(x,y);
    const edge={c:c.i,q,mask:c.mask,id:links.length};
    links.push(edge);
    c.edges.push(edge);
    cells[q].edges.push(edge);
    // Z checks use data as CNOT control. X checks reverse direction.
    layers[layer].push(c.mask===X?[q,c.i]:[c.i,q]);
  });
  return {d,side,size,id,cells,checks,data,links,layers};
}

// For inspection only. Neither these parities nor the injected faults
// are available to the decoder. A logical label requires zero syndrome.
function inspect(g,frame){
  let defects=0,weight=0,logical=0;
  for(const c of g.checks){
    let value=0;
    for(const e of c.edges) value^=frame[e.q]&c.mask;
    if(value) defects++;
  }
  for(const {x,y,i} of g.data){
    if(frame[i]) weight++;
    if(x===0) logical^=frame[i]&X; // overlap with a logical Z column
    if(y===0) logical^=frame[i]&Z; // overlap with a logical X row
  }
  return {defects,weight,logical:defects?null:pauli[logical]};
}

// A controller at a data site sees at most four incoming bits.
function decide(q,inbox,phase){
  const sweep=phase>=4;
  if(!sweep && q.color!==phase) return 0;
  let pulse=0;
  for(const mask of [X,Z]){
    let count=0;
    for(const e of q.edges) if(e.mask===mask) count+=inbox[e.id];
    if(count>=(sweep?1:2)) pulse|=mask;
  }
  return pulse;
}

// Noise is local and reproducible. Pauli frames follow the actual
// Clifford gate order. Every ideal extraction on a codeword reads +1.
function simulate(g,{seed=7,p=0,logic=0,input=[]}={}){
  if(!Number.isInteger(seed)||seed<0||seed>0xffffffff) throw new RangeError("Choose a 32-bit unsigned seed.");
  if(![p,logic].every(v=>Number.isFinite(v)&&v>=0&&v<=1)) throw new RangeError("Probabilities must lie between 0 and 1.");
  let state=seed;
  // Mulberry32, with its own stream for this patch.
  function draw(){
    let t=state=(state+0x6d2b79f5)>>>0;
    t=Math.imul(t^(t>>>15),t|1);
    t^=t+Math.imul(t^(t>>>7),t|61);
    return ((t^(t>>>14))>>>0)/4294967296;
  }
  const frame=new Uint8Array(g.size), bits=new Uint8Array(g.size);
  const steps=[];
  for(const q of g.data) frame[q.i]=input[q.i]??0;
  let faults=[],total=0;
  function quantum(i){
    if(draw()>=p) return;
    const error=1+Math.floor(3*draw());
    frame[i]^=error;
    faults.push({i,name:pauli[error]});
  }
  function classical(i,value){
    if(draw()>=logic) return value;
    faults.push({i,name:"bit"});
    return 1-value;
  }
  function save(stage,properties={}){
    total+=faults.length;
    steps.push({stage,...properties,frame:frame.slice(),bits:bits.slice(),faults,total});
    faults=[];
  }

  for(const c of g.checks) quantum(c.i);
  save("prepare");
  for(const [layer,gates] of g.layers.entries()){
    for(const [a,b] of gates){
      frame[b]^=frame[a]&X;
      frame[a]^=frame[b]&Z;
      quantum(a);
      quantum(b);
    }
    save("couple",{layer});
  }
  for(const c of g.checks){
    bits[c.i]=classical(c.i,Number(Boolean(frame[c.i]&c.mask)));
    frame[c.i]=0;
  }
  save("measure");

  // Every phase has two strictly nearest-neighbor hops. The schedule
  // never branches on syndrome weight or consults the physical frame.
  for(let phase=0;phase<4+Math.floor(g.d/2);phase++){
    const inbox=new Uint8Array(g.links.length), pulse=new Uint8Array(g.size);
    const reply=new Uint8Array(g.links.length);
    for(const e of g.links){
      const enabled=phase<4 || g.cells[e.c].out===e.q;
      inbox[e.id]=classical(e.q,enabled?bits[e.c]:0);
    }
    for(const q of g.data) pulse[q.i]=decide(q,inbox,phase);
    save("send",{phase,lines:inbox,pulse});
    for(const q of g.data) if(pulse[q.i]){
      frame[q.i]^=pulse[q.i];
      quantum(q.i);
    }
    for(const e of g.links) reply[e.id]=classical(e.c,Number(Boolean(pulse[e.q]&e.mask)));
    for(const c of g.checks){
      for(const e of c.edges) bits[c.i]^=reply[e.id];
    }
    save("return",{phase,lines:reply,pulse});
  }
  save("result");
  return steps;
}

module.exports={patch,simulate,inspect};
