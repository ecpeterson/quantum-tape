// Compare every edge of the §5.1 graph with actual Python protection
// boundaries. Also exercise offsets past a batch, padding and clock tail.
const {execFileSync}=require("node:child_process");
const assert=require("node:assert/strict"), vm=require("node:vm"), fs=require("node:fs"), path=require("node:path");
const root=path.resolve(__dirname,"..");
const graph=vm.runInNewContext(fs.readFileSync(path.join(root,"php/web/control.js"),"utf8")+"\ncontrolGraph");
const examples=JSON.parse(execFileSync(process.argv[2]??"python3",["-c",`
from dataclasses import asdict
import json, random
from php.s5_1_encoded import encoded_control,encoded_extra_control,encoded_readout,BATCH
from php.s5_3_system import _Signals
from php.s5_1_interfaces import LOOKAHEAD

def make(n,noisy):
    rng = random.Random(n)
    expected = {}
    class Protect:
        def protect(self,key,start,value,width):
            if noisy:
                length = signals.padded+(LOOKAHEAD if key=="clock.inject" else 0)
                size = min(length-start,BATCH)
                index = rng.randrange(width)
                wire,t = divmod(index,size)
                expected[key,start+t] = wire
                value ^= 1<<index
            return value
    signals = _Signals(Protect(),n)
    def stream(maximum):
        return [rng.randrange(maximum) for _ in range(n)]
    def compute(f,*args,**kwargs):
        return asdict(f(*args,signals.protect,p=.15 if noisy else 0,**kwargs))
    inbound = compute(encoded_control,stream(4))
    extra = compute(encoded_extra_control,stream(2),pulses=inbound["pulses"]) if noisy else None
    outbound = compute(encoded_readout,stream(2),pulses=inbound["pulses"])
    return dict(inbound=inbound,extra=extra,outbound=outbound,signals=signals.streams(),
                expected={key+"@"+str(t):i for (key,t),i in expected.items()})

print(json.dumps([make(47,False),make(271,True)]))
`],{cwd:root,maxBuffer:8*1024*1024}));
for(const run of examples){
  const seen=new Set();
  for(let t=0;t<run.inbound.pulses.length;t++){
    const banks=graph(run,t);
    assert.equal(banks.length,run.extra?4:3);
    for(const {name,layers} of banks) for(const [index,layer] of layers.entries()){
      const key=name+"."+layer.name, rows=run.signals[key];
      seen.add(key);
      assert.equal(layer.nodes.length,rows.length);
      for(const [i,node] of layer.nodes.entries()){
        const values=node.inputs.map(input=>{
          if(input.layer===-1)assert.ok(input.name);
          else{
            assert.ok(input.layer>=0&&input.layer<index);
            const source=run.signals[name+"."+layers[input.layer].name][input.wire];
            assert.ok(source);
            assert.equal(input.bit,Number(source[input.t]??0));
          }
          return input.bit;
        });
        const [a,b]=values;
        const ideal=node.op==="XOR"?Number(a!==b):node.op==="OR"?Math.max(a,b):
          (node.op==="MASK"||node.op==="AND")?Math.min(a,b):a;
        const flipped=run.expected[key+"@"+t]===i;
        assert.equal(node.before,ideal);
        assert.equal(node.changed,flipped);
        assert.equal(node.bit,Number(rows[i][t]));
        assert.equal(node.bit,ideal^Number(flipped));
      }
    }
  }
  assert.deepEqual([...seen].sort(),Object.keys(run.signals).sort());
}
console.log("All protected control and readout gates match");
