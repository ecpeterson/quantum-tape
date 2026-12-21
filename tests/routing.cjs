// node tests/routing.cjs [python-executable]
// Compare all 2n independent Pauli generators in a single packed run.
const assert=require("node:assert/strict");
const {execFileSync}=require("node:child_process");
const path=require("node:path");
const root=path.resolve(__dirname,"..");

// §§2.2.1, 4.3. One possible layout for a Steane encoder on a line.
// This compiles the *ideal* preparation unitary for a locality check. The
// simulator's fault paths refer to the original encoder, so these extra
// transport SWAPs introduce neither simulated faults nor extra ring ticks.
function localEncoder(levels, encoder){
  if(!Number.isInteger(levels)||levels<0||levels>4) throw new RangeError("Expected 0–4 levels");
  const isLane=i=>Number.isInteger(i)&&i>=0&&i<7;
  const lanes=7**levels, columns=[], sections=[];
  let gates=0, swaps=0;

  // As in encoder_images, each child initially lives on its first leaf.
  // Run disjoint groups at the same time, from outermost to innermost.
  for(let level=levels;level>0;level--){
    const stride=7**(level-1), span=7*stride, count=lanes/span;
    const start=columns.length;
    function emit(gate,kind,a,b){
      const column=[];
      for(let group=0;group<count;group++){
        const base=group*span;
        const op={kind,a:base+a,level,group,gate};
        if(b!==undefined) op.b=base+b;
        column.push(op);
      }
      columns.push(column);
      gates+=count;
      if(kind==="SWAP") swaps+=count;
    }
    for(const [gate,[kind,i,j]] of encoder.entries()){
      if(!isLane(i)) throw new RangeError("Expected an encoder lane in 0–6");
      const a=i*stride;
      if(kind==="H"){
        emit(gate,"H",a);
        continue;
      }
      if(kind!=="CX"||!isLane(j)||i===j) throw new Error("Expected H or CX between distinct leaves");
      // Move the control until it touches the target, then undo the
      // permutation so the next gate sees its original physical indices.
      const b=j*stride, step=Math.sign(b-a), neighbor=b-step;
      for(let x=a;x!==neighbor;x+=step) emit(gate,"SWAP",x,x+step);
      emit(gate,"CX",neighbor,b);
      for(let x=neighbor;x!==a;x-=step) emit(gate,"SWAP",x,x-step);
    }
    sections.push({level,start,end:columns.length});
  }
  return {lanes,depth:columns.length,gates,swaps,sections,columns};
}

const encoder=JSON.parse(execFileSync(process.argv[2]??"python3",["-c",
  "import json; from php.s4_3_steane import encoder; print(json.dumps(encoder()))"
],{cwd:root,encoding:"utf8"}));

function frame(n){
  const x=Array.from({length:n},(_,i)=>1n<<BigInt(i));
  const z=Array.from({length:n},(_,i)=>1n<<BigInt(i+n));
  function apply(kind,a,b){
    switch(kind){
      case "H": [x[a],z[a]]=[z[a],x[a]]; break;
      case "CX": x[b]^=x[a]; z[a]^=z[b]; break;
      case "SWAP":
        [x[a],x[b]]=[x[b],x[a]];
        [z[a],z[b]]=[z[b],z[a]];
        break;
      default: assert.fail("Unknown gate "+kind);
    }
  }
  return {x,z,apply};
}

for(let levels=0;levels<=4;levels++){
  const {lanes,depth,gates,swaps,columns,sections}=localEncoder(levels,encoder);
  assert.equal(lanes,7**levels);
  assert.equal(depth,columns.length);
  assert.equal(gates-swaps,(lanes-1)/6*encoder.length);
  assert.equal(sections.length,levels);
  const ref=frame(lanes), routed=frame(lanes);
  const last=new Uint32Array(lanes);
  let ops=0, moves=0, cursor=0;
  for(const [k,{level,start,end}] of sections.entries()){
    assert.equal(level,levels-k);
    assert.equal(start,cursor);
    const stride=7**(level-1), span=7*stride;
    for(let group=0;group<lanes/span;group++){
      const base=group*span;
      for(const [kind,a,b] of encoder) ref.apply(kind,base+a*stride,base+b*stride);
    }
    for(;cursor<end;cursor++){
      const column=columns[cursor];
      assert.equal(column.length,lanes/span);
      for(const [group,op] of column.entries()){
        const {kind,a,b,gate}=op;
        assert.equal(op.level,level);
        assert.equal(op.group,group);
        assert.equal(Math.floor(a/span),group);
        assert.ok(last[a]<=cursor);
        last[a]=cursor+1;
        if(kind!=="H"){
          assert.equal(Math.abs(a-b),1);
          assert.equal(Math.floor(b/span),group);
          assert.ok(last[b]<=cursor);
          last[b]=cursor+1;
        }
        if(kind==="SWAP") moves++;
        else assert.equal(kind,encoder[gate][0]);
        ops++;
        routed.apply(kind,a,b);
      }
    }
    // Compare at each boundary so an erroneous permutation cannot
    // silently cancel with the routing of a subsequent encoder level.
    assert.deepEqual(routed.x,ref.x);
    assert.deepEqual(routed.z,ref.z);
  }
  assert.equal(cursor,depth);
  assert.equal(ops,gates);
  assert.equal(moves,swaps);
}
assert.throws(()=>localEncoder(5,encoder));
assert.throws(()=>localEncoder(1,[["CX",0]]));
console.log("Physical encoder routing passed at levels 0–4");
