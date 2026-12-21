// Keep the sampled seven-lane extraction behind the folded circuit inspector.
const scope={tick:0,steps:[],jumps:[]};
const lanes=sequence(7);
const localName=(s,i,a="d")=>a+(7*s.group+i);
const laneList=(s,mask,prefix="d")=>lanes.filter(i=>mask>>i&1)
    .map(i=>localName(s,i,prefix)).join(", ")||"None";
const frameText=(s,p)=>lanes.filter(i=>errorName(p,i)).map(i=>
    errorName(p,i)+"·"+localName(s,i)).join(" ")||"I";
const ket=v=>v==="½"?v:"|"+(v==="-"?"−":v)+"⟩";

function physicalInspector(s){
  const {pass,basis,e,k,i,group}=s, plane=k?"phase":"bit";
  const name=j=>localName(s,j), aux=j=>localName(s,j,"a");
  const node=s.nodes[s.level??0];
  let title,caption,sub="",facts="";
  const signal=s.stage==="arrival"||s.stage==="result"?"Recovery":pass+" pass";
  const lane=group*7, span=`${lane}–${lane+6}`;
  if(s.stage==="arrival"){
    title=s.preFault?"Before the fault":"Hidden in correlations";
    caption=s.preFault?"The gate has acted. Step once to see how output faults change the four-qubit products.":
      "The decoder can only use ancilla measurements. A negative product signals odd parity. Compare the X and Z passes for a phase error.";
    sub="Data before recovery";
    facts=(s.preFault?line("Next fault",s.preFault.join(", ")):"")+line("Pauli frame",frameText(s,s.frame))+line("Individual states","I / 2")+
      line("First test","Z products → X errors");
  }else if(s.stage==="prepare"){
    const gate=s.gate;
    title=!gate?"Fresh ancillas":gate[0]==="H"?`H on ${aux(gate[1])}`:`CNOT ${aux(gate[1])} → ${aux(gate[2])}`;
    caption=(!gate?(r.levels>1?"The outer code supplies a mixed input to this seven-qubit encoder. Six fresh qubits start in |0⟩.":
        `Start ${aux(0)} in ${k?"|0⟩":"|+⟩"} and six others in |0⟩. The encoder builds correlations across the seven ancillas.`):
      gate[0]==="H"?"H changes a basis state into a superposition. The CNOTs that follow distribute these amplitudes across the block.":
      "The filled dot controls the ⊕ target. A target flips for the |1⟩ component of its control. Entanglement can change while local states stay fixed.");
    sub="Preparation";
    facts=line("Whole ancilla block",k?"Logical |0⟩":"Logical |+⟩")+
        line("Local gate",i+" / "+recordings.microscope.encoder.length)+
        line("Mixed ancillas",s.states.filter(v=>v==="½").length+" / 7");
  }else if(s.stage==="couple"){
    title=k?`CNOT ${aux(i)} → ${name(i)}`:`CNOT ${name(i)} → ${aux(i)}`;
    const back=(s.prepared[1-k]>>i)&1;
    caption=back?`The ${k?"X":"Z"} component on ${aux(i)} propagates back to ${name(i)}. This pass tests for ${pass} errors, so that new component can escape it.`:
      k?"Z propagates from target to control. Reversing the CNOT lets a data phase error reach the fresh ancilla.":
      "X propagates from control to target. A data bit flip also flips its partner ancilla. The payload stays on the data wires.";
    sub="One physical pair";
    facts=line("Data frame",(errorName(s.incoming,i)||"I")+" → "+(errorName(s.frame,i)||"I"))+
      line("Ancilla frame",(errorName(s.prepared,i)||"I")+" → "+(errorName(s.anc,i)||"I"))+
      '<p>The mean of a partial check can be zero. After all four pairs interact its sign is definite.</p>';
  }else if(s.stage==="measure"){
    title=`Measure ${aux(i)} in ${basis}`;
    caption=`Only ancillas are measured. ${k?"The X basis maps |+⟩ to 0 and |−⟩ to 1. ":""}Earlier results can fix later outcomes through parity constraints.`;
    const m=s.reading,b=(m.actual>>i)&1;
    sub="This measurement";
    facts=line("Outcome",k?(b?"|−⟩":"|+⟩"):ket(String(b)))+line("Branch probability",percentage(m.p))+
          line("Recorded bit",((m.flips>>i)&1)?`<span class="danger">${1-b} · flipped</span>`:b)+line("Local words left",m.count+" / 16");
  }else if(s.stage==="xor"){
    title=`Check s${"₀₁₂"[s.row]} · XOR ${i+1}`;
    caption=`This row tests ${rows[s.row].map(aux).join(", ")}. Each XOR adds one bit modulo two. A clean word gives even parity on every row.`;
    sub="Classical calculation";
    const fault=s.xor.fault;
    facts=line("Inputs",`${s.xor.left} ⊕ ${s.xor.right}`)+line("Gate output",s.xor.value)+
      (fault?'<p class="danger">A fault flipped this XOR output. The next XOR receives the changed bit.</p>':"")+
      line("Syndrome s₂s₁s₀",[2,1,0].map(j=>j<s.row||j===s.row&&i===2?node.chains[j][2].value:"·").join(""));
  }else if(s.stage==="locate"){
    const pick=node.syndrome, bad=node.noise!==0, child=s.level>0;
    const label=child?"child "+(pick-1):name(pick-1);
    title=pick?`${bin3(pick)} points to ${label}`:"Zero syndrome";
    caption=child?"The next level checks seven decoded child bits. Selecting a child toggles all its physical lanes.":
      (pick?`Read s₂s₁s₀ as a binary address. The decoder assumes one ${plane} error. Lane numbers start at zero, so address ${pick} selects ${label}.`:
      "The checks found even parity. A logical error can still have zero syndrome.");
    sub=`Level ${s.level+1} · ${pass} decoder`;
    const selected=lanes.filter(j=>node.change>>j&1).map(j=>child?"Child "+j:name(j));
    facts=line("Inputs in lane order",bits7(node.word).join(""))+line("Syndrome",bin3(pick))+
      line("Selected",selected.join(", ")||"None")+
      (bad?'<p class="danger">Decoder gates were faulty here. Their recorded outputs drive the repair.</p>':
       (s.level+1<s.nodes.length?line("Bit sent up",node.output):""));
  }else if(s.stage==="repair"){
    title=s.repair?`Apply ${pass} correction`:"No pulse here";
    const newError=s.repair&~s.data[k];
    caption=s.repair?`The controller applies ${pass} to the marked lanes. `+
      (newError?`The record points to ${laneList(s,newError)}, where that component was absent. The pulse introduces a new ${pass} error.`:
        `The pulse cancels the ${pass} component there. Any other component remains.`):
      "No correction is selected for these seven lanes. A zero syndrome alone cannot certify the encoded state.";
    const out=s.data.slice();
    out[k]^=s.repair;
    if(out.some((v,j)=>v!==s.after[j])) caption+=" A fault changes the output of this step.";
    sub="Action on the data";
    facts=line("Before",frameText(s,s.data))+line(pass+" pulse",laneList(s,s.repair))+line("After",frameText(s,s.after));
  }else{
    title="Back to the ring";
    caption="Only the fresh ancillas were measured. The data move on with their remaining errors, if any. The residual below uses an ideal decoder for inspection.";
    sub="Final frame";
    facts=line("These lanes",frameText(s,s.frame))+line("Whole block",residualText(e))+
      (e.bloch?line("Logical P(1)",percentage((1-e.bloch[2])/2)):"");
  }
  return heading(`${signal} · L${r.levels} · lanes ${span}`,title,caption)+block(sub,facts);
}

