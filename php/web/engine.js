// The exported page carries the Python sources that produced its recordings.
// This classic worker has its own CPython VM. No HTTP server, shared memory,
// DOM, or page state is needed inside the worker.
function simulationWorker(){
  let python;
  const status=message=>self.postMessage({status:message});

  async function unpack(text){
    const compressed=Uint8Array.fromBase64?Uint8Array.fromBase64(text):
      Uint8Array.from(atob(text),c=>c.charCodeAt(0));
    const stream=new Blob([compressed]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }

  async function start(payload){
    const {version,integrity,files,sources}=JSON.parse(payload);
    const base=`https://cdn.jsdelivr.net/npm/pyodide@${version}/`;
    status(files?"Unpacking Python in this browser…":"Loading Python from jsDelivr…");
    const assets=new Map();
    await Promise.all(Object.entries(integrity).map(async ([name,hash])=>{
      if(files){
        assets.set(name,await unpack(files[name]));
      }else{
        const response=await fetch(base+name,{credentials:"omit",referrerPolicy:"no-referrer",integrity:hash});
        if(!response.ok) throw new Error(`Could not download ${name} (${response.status}).`);
        assets.set(name,new Uint8Array(await response.arrayBuffer()));
      }
    }));

    // Pyodide 0.27.7 loads the Wasm, lockfile and stdlib by URL even when
    // prepackaged. Resolve these from the verified bytes in this worker.
    self.fetch=async url=>{
      const name=String(url).slice(base.length);
      const bytes=assets.get(name);
      if(!bytes || String(url)!==base+name) throw new Error("Unknown runtime resource "+name);
      const type=name.endsWith(".wasm")?"application/wasm":"application/octet-stream";
      return new Response(bytes,{headers:{"Content-Type":type}});
    };
    const loader=new Blob([assets.get("pyodide.js"),"\n",assets.get("pyodide.asm.js")],
                          {type:"text/javascript"});
    const src=URL.createObjectURL(loader);
    try { importScripts(src); }
    finally { URL.revokeObjectURL(src); }

    status("Starting Python…");
    const py=await self.loadPyodide({indexURL:base});
    assets.clear();
    const modules=JSON.parse(new TextDecoder().decode(await unpack(sources)));
    py.FS.mkdir("php");
    for(const [name,text] of Object.entries(modules)) py.FS.writeFile("php/"+name,text);
    py.runPython("from php.browser_runtime import simulate");
    return py;
  }

  self.onmessage=async ({data})=>{
    try{
      if(!python) python=await start(data.payload);
      const {device,side,levels,seed}=data.options;
      const model=device==="grid"?`${side} × ${side} grid`:`level ${levels}`;
      status(`Simulating ${model} · Seed ${seed}…`);
      // Never interpolate the input circuit into executable Python.
      python.globals.set("request",JSON.stringify(data.options));
      const result=python.runPython("simulate(request)");
      self.postMessage({result});
    }catch(error){
      // The last Python traceback line includes the source line in parse errors.
      const reason=String(error.message||error).trim().split("\n").at(-1);
      self.postMessage({error:reason,startup:!python});
    }
  };
}

const browserEngine=(()=>{
  let worker=null, task=null;

  function stop(error){
    worker?.terminate();
    worker=null;
    const active=task;
    task=null;
    active?.reject(error);
  }

  function cancel(){
    stop(Object.assign(new Error("Simulation cancelled."),{name:"AbortError"}));
  }

  function launch(){
    const blob=new Blob(["(",simulationWorker.toString(),")()"],{type:"text/javascript"});
    const url=URL.createObjectURL(blob);
    try { worker=new Worker(url); }
    finally { URL.revokeObjectURL(url); }

    worker.onerror=e=>{
      if(e.target===worker) stop(new Error(e.message||"The simulation worker stopped."));
    };
    worker.onmessage=e=>{
      if(e.target!==worker||!task)return;
      const data=e.data;
      if(data.status) return task.onStatus(data.status);
      const active=task;
      task=null;
      if(data.error){
        if(data.startup) stop();
        active.reject(new Error(data.error));
      }else{
        try { active.resolve(JSON.parse(data.result)); }
        catch(error){ active.reject(error); }
      }
    };
  }

  function run({device,circuit,seed,physical_p,logic_p,swap_p,p,levels,broadcast,side,slots,faults},onStatus=()=>{}){
    if(task) cancel();
    const options=device==="grid"?{device,circuit,seed,side,slots,levels,broadcast,physical_p,logic_p,swap_p,p}:
      {circuit,seed,physical_p,logic_p,swap_p,p,levels,broadcast,faults};
    return new Promise((resolve,reject)=>{
      task={resolve,reject,onStatus};
      try{
        let payload;
        if(!worker){
          payload=document.getElementById("pythonRuntime")?.textContent;
          if(!payload) throw new Error("The Python runtime is missing from this export.");
          launch();
        }
        worker.postMessage({options,payload});
      }catch(error){ stop(error); }
    });
  }

  return {run,cancel,get offline(){return document.getElementById("pythonRuntime")?.dataset.offline==="true"}};
})();
