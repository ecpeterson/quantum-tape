// §5.1, Fig. 2. Expand the columns of Python's bit-sliced _Batch into
// individual gates. Each edge reads the recorded output of the previous
// protected layer at its own source time. Distinct windows can share a pin.
function controlGraph(run,t){
  if(!run.signals) return [];
  const signals=run.signals;
  const bit=(wire,at)=>Number(wire?.[at]??0);
  const pin=(name,wire,bit,tick=t)=>({layer:-1,name,wire,bit,t:tick});
  const banks=[];
  const masks=[1,2,4,8,3,5,6,9,10,12];
  const triples={7:[3,4],11:[3,8],13:[12,1],14:[12,2],15:[3,12]};
  const pairMasks={3:[1,2],5:[1,4],6:[2,4],9:[1,8],10:[2,8],12:[4,8]};

  for(const name of ["clock","control","extra","readout"]){
    const streams=stage=>signals[name+"."+stage];
    if(!streams("window")) continue;
    const layers=[];
    banks.push({name,layers});

    function wire(layer,index,at=t){
      const value=bit(streams(layers[layer].name)[index],at);
      return {layer,wire:index,bit:value,t:at};
    }

    // "before" is the direct gate result. A changed protected output is
    // used as the actual bit, including when it drives several gates.
    function add(stage,connections){
      const index=layers.length;
      const nodes=streams(stage).map((output,i)=>{
        const [op,...inputs]=connections(i,index-1);
        const a=inputs[0].bit, b=inputs[1]?.bit;
        const before=op==="XOR"?a^b:op==="OR"?a|b:op==="MASK"||op==="AND"?a&b:a;
        const value=bit(output,t);
        return {op,inputs,bit:value,before,changed:t>=0&&t<output.length&&before!==value};
      });
      layers.push({name:stage,nodes});
      return index;
    }

    // Constructions 5.2 and 5.3. Preserve the extra 240 metronome bits.
    if(name!=="readout"){
      const received=name==="clock"?[run.inbound.clock+run.inbound.tail]:
        (name==="control"?run.inbound:run.extra).received;
      add("inject",i=>["IN",pin(name+".pin",i,bit(received[i],t))]);
    }
    add("window",(i,previous)=>{
      const at=t+(i%16)*(name==="clock"?16:1);
      const source=name==="readout"?pin("meter",0,bit(run.outbound.expected,at),at):
        wire(previous,Math.floor(i/16),at);
      return ["ADV",source];
    });

    if(name==="readout"){
      // Construction 5.4. Each group of four meter samples becomes a
      // sixteen-bit codeword. Column 16 repeats the parity in column 15.
      add("parity",(i,previous)=>{
        const mask=masks[i%10], start=4*Math.floor(i/10);
        const source=m=>wire(previous,start+3-Math.log2(m));
        return pairMasks[mask]?["XOR",...pairMasks[mask].map(source)]:["PASS",source(mask)];
      });
      add("encode",(i,previous)=>{
        const mask=Math.min(i%16+1,15), start=10*Math.floor(i/16);
        const source=m=>wire(previous,start+masks.indexOf(m));
        return triples[mask]?["XOR",...triples[mask].map(source)]:["PASS",source(mask)];
      });
    }else{
      if(name!=="clock"){
        // Eight disjoint pairs vote for each message bit. Select the
        // duplicate full parity only for the last two coordinates.
        add("pairs",(i,previous)=>{
          const e=8>>((i>>3)%4), j=i%8, start=16*Math.floor(i/32);
          const m=(j&(e-1))|((j&~(e-1))<<1);
          const source=k=>k===0?pin("zero",0,0):wire(previous,start+(k===15&&e<=2?15:k-1));
          return ["XOR",source(m),source(m|e)];
        });
      }
      // Bitonic comparators. Python keeps only position size/2-1 of
      // each group in the final layer, the strict majority.
      const size=name==="clock"?16:8;
      let layer=0;
      for(let span=2;span<=size;span*=2){
        for(let step=span/2;step>=1;step/=2){
          const last=span===size&&step===1;
          add(last?"vote":"sort."+layer++,(i,previous)=>{
            const pos=last?i*size+size/2-1:i;
            const a=pos&~step, b=pos|step;
            const ascending=((a%size)&span)===0;
            return [ascending===(pos===b)?"OR":"AND",wire(previous,a),wire(previous,b)];
          });
        }
      }
      if(name==="clock") continue;
    }

    // §5.1.3. Each delayed contribution may come from a different window,
    // even across a Python batch boundary. The XOR tree handles overlaps.
    const columns=layers.length-1;
    add("fanout",()=>["FAN",pin("clock.vote",0,bit(signals["clock.vote"][0],t))]);
    add("mask",(i,previous)=>["MASK",wire(columns,i),wire(previous,i)]);
    add("delay",(i,previous)=>["DELAY",wire(previous,i,t-i%16)]);
    for(const stage of ["xor.8","xor.4","xor.2","out"]){
      add(stage,(i,previous)=>["XOR",wire(previous,2*i),wire(previous,2*i+1)]);
    }
  }
  return banks;
}
