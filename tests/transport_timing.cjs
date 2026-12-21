// Derive the live intervals directly from the routed gates and compare
// their boundaries with the contracted Python SWAP sampler.
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const path=require("node:path");
const encoder=JSON.parse(fs.readFileSync(0,"utf8"));
const source=["extraction","fabric","line","compiled"].map(name=>
  fs.readFileSync(path.join(__dirname,"../php/web",name+".js"),"utf8")).join("\n");
const {compileVisit}=vm.runInNewContext(source+"\n({compileVisit})",{mod:(x,n)=>(x%n+n)%n});

const cases={
  mem:[16,"q0"],prepare:[0,"q0"],mr:[1,"meter"],H:[3,"H0"],T:[6,"T0"],
  CS:[10,"CS.a0"],"edge.a":[9,"edge"],"edge.b":[105,"edge"],
  "enter.H":[2,"q0"],"exit.H":[4,"q0"],"enter.T":[5,"q0"],"exit.T":[7,"q0"],
  "enter.CS":[8,"q0"],"exit.CS":[12,"q0"]
};

function visit(levels,t){
  // The schedule is independent of the sampled outcomes. Supply the
  // all-zero branch just for the requested tick of a 96-issue program.
  const run={levels,lanes:7**levels,width:16,pins:17,ticks:96,tracks:[]};
  for(let q=0;q<run.width;q++){
    const track=run.tracks[q]=[];
    const s=(t-q+run.width)%run.width,issue=t-s;
    if(issue<0||issue>=run.ticks)continue;
    const blank={word:"0",repair:"0",decoded:0};
    const event={injections:[blank,blank],recovery:[blank,blank]};
    const parallel=Object.fromEntries(["H","T","CS.a","CS.b"].map(path=>[path+q,event]));
    const v=track[t-q]={...event,issue,register:"q"+q,faults:[],switches:[],meter:blank,parallel};
    if((t===9&&s===9)||(t===105&&s===10))v.edge=event;
  }
  return run;
}

for(const broadcast of [false,true])for(let levels=0;levels<=4;levels++){
  for(const [kind,[t,name]] of Object.entries(cases)){
    // Index the outgoing links as 2*x (buffer) and 2*x+1 (advance).
    // An ordinary gate occurs just before both of them.
    const events=new Map();
    const line=compileVisit({...visit(levels,t),broadcast},t,name,encoder,(g,block,site,i,j)=>{
      if(site.endsWith("logic"))return;
      if(!events.has(i))events.set(i,[]);
      const x=Math.floor(g.at),phase=Math.round(3*(g.at-x));
      events.get(i).push([2*x+Number(phase===2),site.endsWith("measure")?null:site,j]);
    });
    assert.equal(line.failures.length,0,line.failures.join("\n"));
    for(const part of line.parts)if(part.op==="Drop"){
      for(let i=0;i<part.count;i++)events.get(part.a+i*part.step).push([2*part.gate,null,0]);
    }
    const {width,n,block,pitch}=line,checks=[];
    let count=0;
    for(const [i,list] of events){
      const b=Math.floor(i/block),leaf=Math.floor((i%block)/pitch),rail=i%pitch;
      // Count all live links. For large encoders compare representative
      // leaves from the outer encoder and both ends of the block.
      const sample=n<=49||leaf<7||leaf>=n-7||leaf%(n/7)===0;
      let start=0,site=list[0][1]==="move1"?"move1":null,index=leaf;
      list.push([2*(width-1),null,0]);
      for(const [end,next,newIndex] of list){
        assert.ok(start<=end);
        if(site!=null)count+=end-start;
        if(sample&&start<end){
          for(const when of [start,end-1]){
            checks.push([Math.floor(when/2),1+when%2,b,leaf,rail,site,index]);
          }
        }
        start=end;site=next;index=newIndex;
      }
    }
    assert.equal(count,line.quantumSwaps);
    console.log(JSON.stringify({levels,kind,broadcast,width,count,checks,
      localWidth:line.localWidth,fastWidth:line.fastWidth}));
  }
}
