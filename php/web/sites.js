// Translate §3 location indices into the physical replay of one §4.3
// recovery. "index" is the raw location index. "lane" is a physical
// wire when one is identified, "group" the seven-wire view to open.

// encoder_images numbers inputs first, then gate outputs from the outer
// level inwards. Each higher-level child starts on its first physical wire.
function encoderSite(n,index){
  if(index<n) return {lane:index,i:0,label:"encoder input"};
  const gates=recordings.microscope.encoder;
  const size=gates.reduce((sum,g)=>sum+g.length-1,0);
  let offset=index-n;
  for(let stride=n/7,level=Math.round(Math.log(n)/Math.log(7));stride>=1;stride/=7,level--){
    const count=n/(7*stride);
    if(offset>=count*size){offset-=count*size;continue;}
    const base=7*stride*Math.floor(offset/size);
    offset%=size;
    for(const [j,gate] of gates.entries()){
      const arity=gate.length-1;
      if(offset>=arity){offset-=arity;continue;}
      const wires=gate.slice(1).map(q=>base+q*stride);
      const name=arity===1?"H "+wires[0]:"CNOT "+wires.join(" → ");
      // Only the last seven-wire encoder is expanded. Outer effects
      // appear at its input, before the first local H.
      const label=stride===1?"encoder "+name:`L${level} encoder ${name} · before local input`;
      return {lane:wires[offset],i:stride===1?j+1:0,label};
    }
  }
}

// Steane._run traverses the decoder in the opposite direction. Each node
// has 9 check XORs, 14 selector ANDs, 7 correction XORs and 6 parity XORs.
function decoderSite(n,index){
  let node=Math.floor(index/36), level=0;
  const gate=index%36;
  for(let count=n/7;count>=1;count/=7,level++){
    if(node>=count){node-=count;continue;}
    const base=node*7**level;
    const prefix=`L${level+1} group ${node} · `;
    const locate={stage:"locate",level};
    if(gate<9){
      const row=Math.floor(gate/3), i=gate%3;
      return {group:base,title:"XOR output flipped",label:prefix+`s${row}, XOR ${i+1}`,
              where:level?locate:{stage:"xor",row,i}};
    }
    if(gate>=30) return {group:base,title:"Parity XOR flipped",
                          label:prefix+`output parity XOR ${gate-29}`,where:locate};
    const select=gate<23, child=select?Math.floor((gate-9)/2):gate-23;
    const target=level?"child "+child:"lane "+(base*7+child);
    return {
      group:base+(level?child*7**(level-1):0),
      title:select?"AND output flipped":"Correction XOR flipped",
      label:prefix+target+(select?`, AND ${1+(gate-9)%2}`:", correction"),
      where:locate
    };
  }
}

function describeSite(run,e,location,swap){
  if(swap){
    // The compact recovery stepper applies the equivalent error at an
    // existing gate. Both routed views follow the physical transfer.
    const info=describeSite(run,e,location);
    const {x,phase,leaf,rail}=swap;
    const handoff=phase===1?"gate → buffer":"buffer → station "+(x+1);
    return {...info,title:"SWAP · "+info.pauli+" on "+(rail?"a":"d")+leaf,
      detail:"Ribbon station "+x+" · "+handoff+". The compact circuit shows the equivalent error at "+location+"."};
  }
  const match=/^([\w.]+):([\w.]+):(\d+):([XYZ])$/.exec(location);
  const arrival={stage:"arrival"};
  if(!match || match[1]==="pins"){
    // The ring also records changes to a command or switch as plain text.
    return {register:"pins",site:match?.[2]??"control",pauli:match?.[4]??null,
      index:match?Number(match[3]):null,lane:null,group:0,kind:"control",
      title:match?"Control bit flipped":String(location),
      detail:match?`${match[2]} · packed index ${match[3]}`:"Travelling control",
      where:arrival,direct:false};
  }
  const [,register,site,raw,pauli]=match, index=Number(raw);
  const check=/^([xz])\./.exec(site), k=check?.[1]==="z"?1:0;
  const task=site.replace(/^(x|z|t|tdg)\./,"");
  const injection=site.startsWith("t.") || (register.startsWith("T") &&
    ["magic","magic.encode","ancilla","couple","measure","logic","gate"].includes(task));
  const context=check?(k?"Z check":"X check"):register==="meter"?"Meter":
    site.startsWith("tdg.")?"T† injection":injection?"T injection":"";
  const same=register===e.register;
  function label(kind,title,detail,lane=index,step=null,group=Math.floor(lane/7)){
    const direct=Boolean(same && check && run.lanes>=7 && step);
    const where=direct?{k,...step}:arrival;
    const parts=[same||register==="meter"?"":register,context,detail].filter(Boolean);
    return {register,site,pauli,index,lane,group,title,detail:parts.join(" · "),kind,where,direct};
  }
  const quantum=(target,detail,step,lane=index)=>
    label("quantum",`${pauli} on ${target} ${lane}`,detail,lane,step);
  if(task==="logic"){
    const d=decoderSite(run.lanes,index);
    if(d) return label("decoder",d.title,d.label,null,d.where,d.group);
  }
  if(task==="measure"){
    return label("measurement",`Bit ${index} flipped`,(check&&k?"X":"Z")+" measurement",
                 index,{stage:"measure",i:index%7});
  }
  if(task==="prepare.encode" || task==="magic.encode"){
    const source=encoderSite(run.lanes,index);
    if(source) return quantum(check?"ancilla":task==="magic.encode"?"magic lane":"lane",
                              source.label,{stage:"prepare",i:source.i},source.lane);
  }
  if(check){
    if(task==="prepare") return quantum("ancilla","encoder output",
      {stage:"prepare",i:recordings.microscope.encoder.length});
    if(task==="ancilla" || task==="extract"){
      const pair=["d"+index,"a"+index];
      if(k) pair.reverse();
      return quantum(task==="ancilla"?"ancilla":"data","CNOT "+pair.join(" → "),
                     {stage:"couple",i:index%7});
    }
    if(task==="correct") return quantum("data","repair output",{stage:"repair"});
  }
  // These locations precede the recovery or belong to a parallel path,
  // so a jump shows the state arriving at the selected register.
  if(task==="ancilla" || task==="magic"){
    return quantum("magic lane",task==="ancilla"?"CNOT target output":"magic preparation");
  }
  const sw=/^(mr|(?:enter|exit)\.(?:H|T|CS\.[ab]))(?:\.([12]))?$/.exec(site);
  if(sw){
    const name=sw[1]==="mr"?"Measure/reset":sw[1].replace("enter.","Entry ").replace("exit.","Exit ");
    return quantum("lane",`${name} switch · Toffoli ${sw[2]??3}`);
  }
  const names={gate:context?"conditional phase output":"Hadamard output",couple:"CNOT data output",
    prepare:"Fresh block",move1:"Transport SWAP 1",move2:"Transport SWAP 2",
    cx1:"CS · first CNOT",cx2:"CS · second CNOT",cx:"Transversal CNOT"};
  return quantum("data",names[task]??site);
}

function faultStep(info,steps){
  const at=steps.findIndex(s=>!s.preFault &&
    Object.entries(info.where).every(([key,value])=>s[key]===value));
  if(at>=0) return at;
  return Math.max(0,steps.findIndex(s=>s.stage==="arrival"&&!s.preFault));
}
