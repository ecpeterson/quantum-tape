// Replay the exported application with a recording 2D context. When the
// runtime is bundled the form launches the same offline Worker as the UI.
const fs=require("node:fs"),assert=require("node:assert/strict"),vm=require("node:vm");
const html=fs.readFileSync(0,"utf8");
const markup=html.split("<script")[0];
const lenses=[...markup.matchAll(/data-lens="([^"]+)"/g)].map(m=>m[1]);
assert.deepEqual(lenses,["device","device1d","signals"]);
assert.doesNotMatch(markup,/id="(?:rbPlay|exchangeLab|routeProbe|autoFault|subclock)"/);
for(const id of ["rbPrev","rbNext","play","gridLens"])assert.ok(markup.includes('id="'+id+'"'),id);
const [data,source]=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const els=new Map();
const strokes=new Set();
const ctx={
  save(){},restore(){},beginPath(){},fill(){},clip(){},setLineDash(a){this.dash=a.length},
  stroke(){strokes.add([this.strokeStyle,this.dash].join())},
  fillText(s,...args){assert.doesNotMatch(String(s),/undefined|NaN/);numbers(...args)}
};
function numbers(...args){for(const v of args)if(!Number.isFinite(v))throw Error("Invalid canvas coordinate "+v)}
for(const key of ["setTransform","fillRect","moveTo","lineTo","arc","rect"])ctx[key]=numbers;
function el(id){
  if(!els.has(id))els.set(id,{classList:{toggle(){}},setAttribute(){},replaceChildren(){},
    dataset:{},value:"",children:[],addEventListener(type,fn){this[type]=fn},querySelector:()=>null,querySelectorAll:()=>[]});
  return els.get(id);
}
el("data").textContent=data;
const lensButtons=lenses.map(lens=>Object.assign(el("lens-"+lens),{dataset:{lens}}));
el("speed").value="1×";
const embedded=html.match(/id="pythonRuntime" data-offline="(true|false)">([^<]+)<\/div>/);
el("pythonRuntime").textContent=embedded[2];
el("pythonRuntime").dataset.offline=embedded[1];
for(const id of ["netlist","gpCanvas"])Object.assign(el(id),{clientWidth:1200,clientHeight:620,getContext(){return ctx},setPointerCapture(){}});
const env=vm.createContext({...require("./browser_engine.cjs"),assert,strokes,clearTimeout,console,Response,DecompressionStream,atob,
  Option:function(){},document:{getElementById:el,querySelectorAll:s=>s==="[data-lens]"?lensButtons:[],addEventListener(){}}});
Object.assign(el("instructionEncoding"),{firstElementChild:{},lastElementChild:{}});
vm.runInContext(source,env);
module.exports=verify=>vm.runInContext("("+verify.toString()+")()",env).catch(e=>{console.error(e);process.exitCode=1});
