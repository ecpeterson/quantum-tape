// Run the classic worker on a real worker thread, with its browser APIs.
// No external URLs are fetched. The Python code and WebAssembly come out
// of the same inert HTML payload that the exported page reads.
const assert=require("node:assert/strict"), fs=require("node:fs"), vm=require("node:vm");
const {Worker:Thread}=require("node:worker_threads");

function workerShim(){
  const {parentPort}=require("node:worker_threads");
  const vm=require("node:vm");
  globalThis.self=globalThis;
  globalThis.process=undefined;
  globalThis.location=new URL("blob:null/worker");
  globalThis.fetch=()=>{throw Error("Unexpected network request")};
  globalThis.postMessage=msg=>parentPort.postMessage(msg);
  globalThis.importScripts=url=>vm.runInThisContext(url);
  parentPort.on("message",data=>self.onmessage({data}));
}

class SourceBlob extends Blob{
  constructor(parts,options){
    super(parts,options);
    this.parts=parts;
  }
}

function source(blob){
  // Node has no synchronous importScripts(blob:) loader.
  return blob.parts.map(p=>typeof p==="string"?p:new TextDecoder().decode(p)).join("");
}

class WorkerURL extends URL{
  static createObjectURL(blob){return source(blob)}
  static revokeObjectURL(){}
}

class Worker{
  constructor(script){
    const bootstrap=[source.toString(),SourceBlob.toString(),WorkerURL.toString(),
                     "globalThis.Blob=SourceBlob; globalThis.URL=WorkerURL;",
                     "("+workerShim.toString()+")();",script].join("\n");
    this.thread=new Thread(bootstrap,{eval:true});
    this.thread.on("message",data=>this.onmessage({target:this,data}));
    this.thread.on("error",e=>this.onerror({target:this,message:e.stack}));
  }
  postMessage(data){this.thread.postMessage(data)}
  terminate(){this.thread.terminate()}
}

async function check(){
  const {html,options,expected}=JSON.parse(fs.readFileSync(0,"utf8"));
  const payload=html.match(/id="pythonRuntime" data-offline="true">([^<]+)<\/div>/)[1];
  const document={getElementById:id=>id==="pythonRuntime"&&{textContent:payload,dataset:{offline:"true"}}};
  const engine=vm.runInNewContext(fs.readFileSync("php/web/engine.js","utf8")+"\nbrowserEngine",
                                  {Blob:SourceBlob,URL:WorkerURL,document,Worker,JSON});
  assert.equal(engine.offline,true);
  try{
    const cancelled=engine.run(options);
    engine.cancel();
    await assert.rejects(cancelled,{name:"AbortError"});
    const statuses=[];
    const actual=await engine.run(options,message=>statuses.push(message));
    assert.ok(statuses.length>=2);
    assert.deepEqual(actual,expected);
    await assert.rejects(engine.run({...options,circuit:"H 0"}),/start with QUBITS/);
    await assert.rejects(engine.run({...options,physical_p:1,levels:4}),/Reduce the fault rates/);
    await assert.rejects(engine.run({...options,physical_p:0,swap_p:.01}),/Reduce the fault rates/);
    const next=await engine.run({...options,levels:2,physical_p:0,swap_p:0,logic_p:0,p:0,seed:41});
    assert.equal(next.seed,41);
    assert.equal(next.lanes,49);
    assert.equal(next.stats.physical_faults,0);
    assert.ok(next.full);
  }finally{engine.cancel()}
}
module.exports={Worker,Blob:SourceBlob,URL:WorkerURL};
if(require.main===module)check().catch(e=>{console.error(e);process.exitCode=1});
