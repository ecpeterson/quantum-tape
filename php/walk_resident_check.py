"""Run resident geometry and the banked ring against the batch solver."""
from dataclasses import replace
import json
import subprocess

from .walk_stream_check import (deadlines, factory_config, parse, reference, rows_image,
                                simulate, stitch)
from .walk_stream_channels import pages
from .walk_stream_inputs import fixed_continuation
from .walk_stream_ring import emit, schedule, sources
from .walk_pool import bank_counts, bank_layout
from .walk_resident_geometry import RESIDENT, ROOT, code, modules, sizes

HALOS=(4,6,12)
SLOTS={"low":(16,6,4),"high":(40,12,6)}


def config(case):
    return replace(factory_config(case),slots=SLOTS[case])


def monitor(c,banks=4):
    lines=[]
    counts=bank_counts(banks,len(c.scales))
    for j,(n,count) in enumerate(zip(c.slots,counts,strict=True)):
        bits=c.box_key if j else c.physical_key
        lv=f"dut.level{j}"
        lines.append(f"""
            if(commit[{j}]) $display("C {j} %0d %0d %h",cycle,commit_time[{j*c.time_bits}+:{c.time_bits}],delta[{j*42}+:42]);
            if(dut.valid[{j+1}] && dut.ready[{j+1}])
                $display("F {j} %0d %0d",dut.finish[{j+1}],dut.id[{j+1}]);
            for(k=0;k<{count};k=k+1) if({lv}.bank_commit[k]) begin
                for(i=0;i<{n};i=i+1) if({lv}.bank_selected[k*{n}+i])
                    $display("W {j} %0d %0d",{lv}.bank_time[{c.time_bits}*k+:{c.time_bits}],
                        {lv}.bank_keys[(k*{n}+i)*{bits}+:{bits}]);
            end""")
        # Record occupancy at the end of LOAD, including the six
        # warmup intervals before any winner can be reported.
        for b in range(count):
            path=f"{lv}.banks[{b}].{'box' if j else 'physical'}.engine"
            lines.append(f"""            if({path}.state==1) begin
                i=$countones({path}.occupied);
                if(i>peak[{sum(counts[:j])+b}]) peak[{sum(counts[:j])+b}]=i;
            end""")
    return "\n".join(lines)


def design(out,c,root=RESIDENT):
    out.mkdir(parents=True,exist_ok=True)
    dims=sizes(root)
    if (c.bits,c.period,c.time_bits,c.row,c.fan)!=(dims["id"],dims["period"],dims["time"],dims["row"],dims["fan"]):
        raise ValueError("stream configuration differs from installed geometry")
    counts,halos=bank_layout(dims)
    (out/"stream.sv").write_text(emit(c,halos,counts))
    (out/"geometry.sv").write_text(modules(root))
    return [*sources(c),ROOT/"rtl/walk_resident_directory.sv",ROOT/"rtl/walk_resident_store.sv",
            "geometry.sv","stream.sv"]


def build(out,c,s,root=RESIDENT):
    files=design(out,c,root)
    dims=sizes(root)
    rows=rows_image(out,c,s,coordinates=False)
    (out/"commands.hex").write_text("".join(f"{code(name):x}\n" for name in s.laps))
    pins=json.loads((root/"layout.json").read_text())["pins"]
    counts,_=bank_layout(dims)
    params=dict(BANKS=counts[0],B1=counts[1],B2=counts[2],B3=counts[3] if len(counts)==4 else 0,
                PORTS=sum(counts),LEVELS=len(c.scales),ROWS=rows,ID=c.bits,M=c.row,T=c.time_bits,C=c.coord_bits,
                Y=dims["y"],SIZE=dims["size"],PIN=dims["pin"],PINS=pins,LAP=dims["lap"])
    declarations=", ".join(f"{k}={v}" for k,v in params.items())
    tb=(ROOT/"tests/walk_resident_tb.sv").read_text().replace("MONITOR",monitor(c,counts))
    tb=tb.replace("// DIMENSIONS",f"localparam integer {declarations};")
    (out/"tb.sv").write_text(tb.replace("XY_PATH",str(root.resolve()/"xy.hex")))
    subprocess.run(["iverilog","-g2012","-s","bench","-o","sim",*files,"tb.sv"],
                   cwd=out,check=True,timeout=180)


def verify(c,s,ref,log,period,*,banks=4,selector_tail=9):
    from .walk_stream_signature import signature
    counters=[list(map(int,line.split()[1:])) for line in log.splitlines() if line.startswith("B ")]
    actual=parse("\n".join(line for line in log.splitlines() if not line.startswith("B ")),c,s.laps)
    counts,halos=bank_layout(dict(levels=len(c.scales),period=c.period,banks=banks))
    model=schedule(c,s,ref,period,halos,banks)
    for key in ("accepted","stalls","last"):
        if actual[key]!=model[key]:
            raise ValueError(("timing",key))
    if actual["overflow"] or actual["output"]!=ref["levels"][-1]["rows"]:
        raise ValueError("wrong ring output")
    if [i for i,_,_ in counters]!=list(range(sum(counts))):
        raise ValueError("missing statistics")
    result=dict(hits=len(s.hits),period=period,last=actual["last"],stalls=actual["stalls"],levels=[])
    for j,(a,b) in enumerate(zip(actual["levels"],ref["levels"],strict=True)):
        for k,x,y in [("commits",a["commits"],model["commits"][j]),
                      ("winners",sorted(a["winners"]),b["winners"]),
                      ("word",a["word"],b["word"]),("rows",a["rows"],b["rows"])]:
            if x!=y:
                raise ValueError((j,k,"differs from batch or schedule"))
        per_bank=counters[sum(counts[:j]):sum(counts[:j+1])]
        reads=[r for _,r,_ in per_bank]
        if reads!=model["bank_reads"][j]:
            raise ValueError((j,"read counts",reads,model["bank_reads"][j]))
        result["levels"].append(dict(slots=c.slots[j],halo=halos[j],reads=reads,
            copies=model["bank_copies"][j],peak=[n for _,_,n in per_bank],
            winners=len(b["winners"]),survivors=sum(map(len,b["rows"]))))
    if not actual["stalls"]:
        result["deadlines"]=deadlines(c,s,actual,period,selector_tail=selector_tail)
    if period>=64:
        result["modeled_stalls"]={n:schedule(c,s,ref,n,halos,banks)["stalls"]
                                  for n in (32,48,64,80,96,128)}
    if not ref["left"]:
        result["signature"]=signature(s.laps,s.physical^ref["word"])
    return result


def exercise(case,slabs,root=RESIDENT):
    out=root/("shard_"+case if case in SLOTS else case)
    c=replace(config("high" if case=="high" else "low"),isolate=case in ("guard","guard_pair"))
    period=128 if case=="high" else 64
    s=stitch(slabs)
    s.channels=pages(7,slabs)
    if case in ("pair","guard_pair"):
        # The first forced NARROW pair in walk_filter_witness, embedded
        # into otherwise clean neighboring laps and the real joined ROM.
        s.hits=tuple(s.channels.bases[1]+v for v in (4148,4696))
        s.physical=0
        period=2
    build(out,c,s,root)
    result=verify(c,s,reference(c,s),simulate(out,period),period)
    (out/"report.json").write_text(json.dumps(result,indent=2)+"\n")
    return result


def run(root=RESIDENT):
    low=list(fixed_continuation(7,1e-4,42))
    result={case:exercise(case,low,root) for case in ("low","pair","guard_pair","guard")}
    result["high"]=exercise("high",list(fixed_continuation(7,1e-3,42)),root)
    return result


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
