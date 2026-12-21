// §§2.2, 4.3. Expand one recorded recovery into a local, physical circuit.
// Keep the actual fault locations and measurement branch. No new samples.
// A group is a contiguous run of seven physical qubits in a nested block.
const rows = [[0,2,4,6],[1,2,5,6],[3,4,5,6]];
const bits7 = mask => sequence(7).map(i=>(mask>>i)&1);
const bin3 = mask => mask.toString(2).padStart(3,"0");
const slice7 = (full,group) => Number((BigInt(full) >> BigInt(7*group)) & 127n);
const localPair = (pair,g) => pair.map(plane=>slice7(plane,g));
const errorName = (pair,i) => ["","X","Z","Y"][((pair[0]>>i)&1)+2*((pair[1]>>i)&1)];
const parity = (mask,row) => row.reduce((p,i)=>p^((mask>>i)&1),0);
// A transversal layer is displayed one pair at a time, in lane order.
function throughPair(before,after,i){
  const done=(1<<(i+1))-1;
  return before.map((v,j)=>(v&~done)|(after[j]&done));
}

// Undo the known Clifford suffix to expose errors *during* the last
// seven-qubit encoder. Higher layers are already present at its input.
// Only the ancilla Pauli frame propagates backwards here, never data.
function preparation(lib,run,e,group,k,prepared){
  const prefix=e.register+":"+(k?"z":"x")+".prepare";
  const applyFaults=(pair,site,base,targets)=>{
    for(const event of e.faults){
      if(!event.startsWith(prefix+site+":")) continue;
      const [, ,index,op]=event.split(":"), target=targets[Number(index)-base];
      if(target==null) continue;
      if(op!=="Z") pair[0]^=1<<target;
      if(op!=="X") pair[1]^=1<<target;
    }
  };
  const frame=prepared.slice(), result=[];
  const source=run.levels>1?"mixed":k?"zero":"plus";
  const gates=lib.encoder, size=gates.reduce((a,g)=>a+g.length-1,0);
  const priorGroups=(run.lanes/7-1)/6+group;
  let base=run.lanes+(priorGroups+1)*size;
  for(let step=gates.length;step>=0;step--){
    const states=lib.ancillas[source][step].map((v,i)=>{
      if((frame[0]>>i)&1) v=({"0":"1","1":"0"})[v]??v;
      if((frame[1]>>i)&1) v=({"+":"-","-":"+"})[v]??v;
      return v;
    });
    result[step]={states,frame:frame.slice(),gate:gates[step-1]};
    if(!step) break;
    if(step===gates.length) applyFaults(frame,"",7*group,sequence(7));
    const [op,a,b]=gates[step-1];
    base-=gates[step-1].length-1;
    applyFaults(frame,".encode",base,gates[step-1].slice(1));
    if(op==="H"){
      const toggle=(frame[0]^frame[1])&(1<<a);
      frame[0]^=toggle; frame[1]^=toggle;
    } else {
      frame[0]^=((frame[0]>>a)&1)<<b;
      frame[1]^=((frame[1]>>b)&1)<<a;
    }
  }
  return result;
}

// Replay the actual 36 noisy gates per node in the same order as
// Steane._run. Include all siblings even when the large trace elides
// zero checks. The physical stepper and the full diagram share this tree.
function decodeTree(pass,n){
  let count=n/7, plane=BigInt(pass.word), faults=BigInt(pass.logic??0);
  const layers=[];
  while(count>=1){
    const nodes=[];
    let next=0n;
    for(let g=0;g<count;g++){
      const word=slice7(plane,g), bits=bits7(word);
      const flip=i=>Number((faults>>BigInt(i))&1n);
      const chains=rows.map((row,j)=>{
        let value=bits[row[0]];
        return row.slice(1).map((lane,i)=>{
          const left=value, right=bits[lane], fault=flip(3*j+i);
          value=left^right^fault;
          return {left,right,fault,value};
        });
      });
      const syndrome=chains.reduce((s,c,j)=>s|(c[2].value<<j),0);
      let change=0, output=0;
      const first=[],selected=[],parities=[];
      for(let i=0;i<7;i++){
        const match=syndrome^(i+1);
        const lo=Number((match&3)===0)^flip(9+2*i);
        const select=(lo&Number((match&4)===0))^flip(10+2*i);
        first.push(lo);
        selected.push(select);
        change|=(select^flip(23+i))<<i;
      }
      for(let i=0;i<7;i++){
        output^=bits[i]^((change>>i)&1);
        if(i) output^=flip(29+i);
        parities.push(output);
      }
      next|=BigInt(output)<<BigInt(g);
      nodes.push({word,chains,syndrome,change,output,group:g,first,selected,parities,
                  noise:Number(faults&((1n<<36n)-1n))});
      faults>>=36n;
    }
    count=Math.floor(count/7);
    layers.push(nodes);
    plane=next;
  }
  return layers;
}

function decodePath(pass,n,group){
  return decodeTree(pass,n).map((nodes,i)=>nodes[Math.floor(group/7**i)]);
}

// Each local ancilla record has 16 equiprobable possibilities. A prefix
// fixes some later outcomes even though each marginal began at I/2.
// Condition on the physical results, before measurement-bit noise.
function measureSteps(lib,pass,group,k,coupled){
  const record=slice7(pass.word,group), flips=slice7(pass.flips??0,group);
  const actual=record^flips;
  let support=lib.words.map(w=>w^coupled[k]);
  return sequence(8).map(m=>{
    const previous=support.length;
    if(m) support=support.filter(w=>!((w^actual)&(1<<(m-1))));
    if(!support.length) throw Error("Ancilla outcome outside physical support");
    const states=sequence(7).map(i=>{
      const first=(support[0]>>i)&1;
      if(support.some(w=>((w>>i)&1)!==first)) return "½";
      return k?(first?"-":"+"):String(first);
    });
    return {states,actual,record,flips,count:support.length,p:support.length/previous};
  });
}

function extraction(lib,run,e,group){
  const steps=[], jumps=[];
  function stage(title){jumps.push([steps.length,title]);}
  for(const [k,p] of e.recovery.entries()){
    const incoming=localPair(k?e.recovery[0].after:e.before,group);
    const prepared=localPair(p.prepared,group), coupled=localPair(p.coupled,group);
    const data=localPair(p.data,group), repair=slice7(p.repair,group);
    const after=localPair(p.after,group);
    const prep=preparation(lib,run,e,group,k,prepared);
    const readings=measureSteps(lib,p,group,k,coupled);
    const nodes=decodePath(p,run.lanes,group);
    const pass=k?"Z":"X", basis=k?"X":"Z";
    const common={e,k,group,pass,basis,prepared,incoming,coupled,data,after,repair,nodes};
    function push(stage,props={}){
      steps.push({...common,stage,frame:data,anc:coupled,reading:readings[7],...props});
    }
    if(!k){
      stage("Arrival");
      // For H and T the last physical location directly precedes
      // extraction. Undo only these output faults to show the instant
      // just before they hit. Earlier faults remain in the data frame.
      if(e.op==="H"||e.op==="T"){
        const frame=incoming.slice(), hits=[];
        for(const location of e.faults){
          const [register,site,lane,op]=location.split(":");
          const i=Number(lane)-7*group;
          if(register!==e.register||site!=="gate"||!(i>=0&&i<7)) continue;
          if(op!=="Z") frame[0]^=1<<i;
          if(op!=="X") frame[1]^=1<<i;
          hits.push(op+"·d"+lane);
        }
        if(hits.length) push("arrival",{frame,preFault:hits});
      }
      push("arrival",{frame:incoming});
    }
    stage(pass+" · Prepare");
    for(const [i,s] of prep.entries()){
      push("prepare",{i,frame:incoming,anc:s.frame,states:s.states,gate:s.gate});
    }
    stage(pass+" · Couple");
    for(let i=0;i<7;i++){
      push("couple",{i,frame:throughPair(incoming,data,i),anc:throughPair(prepared,coupled,i)});
    }
    stage(pass+" · Measure");
    for(let i=0;i<7;i++) push("measure",{i,reading:readings[i+1]});
    stage(pass+" · Parity");
    for(let row=0;row<3;row++){
      for(let i=0;i<3;i++) push("xor",{row,i,xor:nodes[0].chains[row][i]});
    }
    stage(pass+" · Locate");
    for(let level=0;level<nodes.length;level++) push("locate",{level});
    stage(pass+" · Repair");
    push("repair",{frame:after});
  }
  stage("Result");
  steps.push({...steps.at(-1),stage:"result"});
  return {steps,jumps};
}
