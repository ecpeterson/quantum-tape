// §5.1.6 and §6.3. Follow the four issue ticks carried by one wire per
// bit plane. The wire words and chip outputs come from the same shot.
const instructionView=(()=>{
  const ringNames=["Idle","H","MR","CS","T"];
  const gridNames=["Idle","H","CS","S","T","M","RESET","Access"];
  const mark="1"+"0".repeat(15);

  function command(low,high,grid,t,key){
    const a=low[key][t],b=high?.[key][t]??0;
    // The native T enable overrides the two base bits, even if a fault
    // leaves one high. Preserve those bits when showing the raw symbol.
    const op=grid?gridNames[a+4*b]:ringNames[b?4:a];
    return op+" "+(a+4*b).toString(2).padStart(high?3:2,"0");
  }

  function word(bits,current,reference){
    return '<span class="encodingWord">'+Array.from(bits,(bit,i)=>{
      const changed=reference&&reference[i]!==bit&&bit!=="·";
      return `<i class="${i===current?"now ":""}${changed?"changed":+bit?"one":""}">${bit}</i>`;
    }).join("")+'</span>';
  }

  function frame(low,high,address,grid,t){
    const base=t-t%16,start=t-t%4,lane=Math.floor(t%16/4);
    const slice=stream=>stream.slice(base,base+16);
    const rows=[];
    function plane(name,tx,shift,wire){
      const message=key=>tx[key].slice(start,start+4).map(x=>(x>>shift)&1).join("");
      const issued=message("expected").padEnd(4,"0"),decoded=message("decoded").padEnd(4,"·");
      const sent=slice(tx.sent[wire]),received=slice(tx.received[wire]);
      rows.push({name,wire,issued,decoded,sent,received});
    }
    if(high)plane(grid?"Bit 2":"T enable",high,0,lane);
    plane("Bit 1",low,1,4+lane);
    plane("Bit 0",low,0,lane);
    if(address)plane("Address",address,0,lane);

    const ticks=start+"–"+(start+3),span=base+"–"+(base+15);
    const clock=slice(low.clock),pulses=slice(low.pulses);
    const padding=start+4>low.expected.length;
    // Integer masks 1..15,15. The earliest issue has weight 8.
    const mask=Math.min(t%16+1,15);
    const inputs=[0,1,2,3].filter(i=>mask&(8>>i));
    const sourceTicks=inputs.map(i=>start+i).join(", ");
    const headers=["Issue · t "+ticks,"Host sends · t "+span,"Pins receive · t "+span,"Decoded · t "+ticks];
    return `<div class="encodingBody">
      <div class="encodingGuide">
        <p><b>Ideal host</b> · Each bit position uses four parallel wires. Lane ${lane} carries
          ticks ${ticks}. It sends all 15 nonempty subset parities of those four bits, then repeats the full parity.</p>
        <p><b>Protected chip</b> · Eight checks vote on each bit. The chip uses the recovered clock
          to select windows, delays each lane by four ticks per lane number and combines overlaps with XOR.</p>
      </div>
      <div class="encodingScroll">
      <table><thead><tr><th>Field · wire</th>${headers.map(h=>`<th>${h}</th>`).join("")}</tr></thead><tbody>
      ${rows.map(r=>{
        const words=[word(r.issued,t%4),word(r.sent,t%16),word(r.received,t%16,r.sent),word(r.decoded,t%4,r.issued)];
        return `<tr><th>${r.name} · ${r.wire}</th>${words.map((w,i)=>`<td data-label="${headers[i]}">${w}</td>`).join("")}</tr>`;
      }).join("")}
      </tbody></table></div>
      <div class="encodingParity">
        <b>Host XOR · t ${t}</b><span>From t ${sourceTicks}</span>
        ${rows.map(r=>`<span>${r.name} <code>${inputs.map(i=>r.issued[i]).join(" ⊕ ")} = ${r.sent[t%16]}</code></span>`).join("")}
      </div>
      <div class="encodingClock">
        <b>Clock · wire 8</b>
        <span>Received ${word(clock,t%16,mark)}</span>
        <span>Recovered marks ${word(pulses,t%16,mark)}</span>
        <span>One mark every 16 ticks · 9 of 16 votes required</span>
      </div>
      <p class="encodingKey">Purple marks t ${t}. Orange marks wire flips, changed outputs or misplaced clock marks.
        ${padding?"The host pads with 0. A dot means no issue.":""}
        ${grid?"Bit 2 and address use separate wire banks.":high?"The T enable has its own wires and overrides bits 1 and 0.":""}</p>
      </div>`;
  }

  function draw(run,t,mode){
    const host=$("instructionEncoding");
    if(!host)return;
    const grid=mode==="grid",low=grid?run?.commands:run?.inbound;
    const high=grid?run?.opcode:run?.extra,address=grid?run?.address:null;
    host.hidden=!low?.expected?.length||!low.sent||!low.received||!low.decoded||
      !low.pulses||!low.clock||grid&&(!high||!address);
    if(host.hidden)return;
    const drain=t>=low.expected.length;
    const issue=drain?"":command(low,high,grid,t,"expected");
    const decoded=drain?"":command(low,high,grid,t,"decoded");
    const result=(a,b)=>`<strong>${a}</strong> → <strong class="${a===b?"":"danger"}">${b}</strong>`;
    const summary=`<b>Instruction encoding</b>
      <span>t ${t} · ${drain?"Drain · no new issue":result(issue,decoded)}</span>
      ${address&&!drain?`<span>Address bit ${result(address.expected[t],address.decoded[t])}</span>`:""}
      <small>Ideal host · [16,4,8] → input wires → protected decoder</small>`;
    // Keep the native disclosure and keyboard focus while replay advances.
    if(!host.firstElementChild)host.innerHTML="<summary>"+summary+"</summary><div></div>";
    else host.firstElementChild.innerHTML=summary;
    const update=()=>{
      if(host.open)host.lastElementChild.innerHTML=drain?
        '<p class="encodingBody">The last issue was at t '+(low.expected.length-1)+'. Earlier commands are still moving through the ring.</p>':
        frame(low,high,address,grid,t);
    };
    host.ontoggle=update;
    host.onkeydown=e=>{if(e.key===" ")e.stopPropagation()};
    update();
  }
  return {draw};
})();
