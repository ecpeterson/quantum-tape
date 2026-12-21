"""Generate, replay and optionally map the box decoder tiles.

    python -m php.walk_box_check --synth > docs/walk-box-rtl.json
"""
import argparse
from dataclasses import replace
import json
from random import Random
from shutil import which
import subprocess

from .walk_box_cases import PhysicalCase, physical_cases
from .walk_box_decoder import Boxes
from .walk_box_rtl import BUILD, SOURCES, compile_tile, emit
from .walk_local_lift import Column


def subsets(pins):
    return {str(i): tuple(u for j,u in enumerate(pins) if (i >> j) & 1)
            for i in range(1 << len(pins))}


def synthetic():
    pos = [(0,i,0) for i in range(67)]
    edges = [Column(pos[0], frozenset([0]), 42)]
    edges += [Column(pos[i],frozenset((i,i+1)),1) for i in range(1,66)]
    pins = (0,1,4,10,11,63,66)
    yield PhysicalCase("three_levels",pos,edges,pins,subsets(pins),
                       period=None,scales=(2,32,512),d=None)
    pos = [(0,0,0), (0,1,0), (0,1,-1), (0,0,-1)]
    edges = [Column(pos[u], frozenset((u,v)), m)
             for u,v,m in ((0,3,1), (2,3,2), (1,2,4))]
    yield PhysicalCase("halo",pos,edges,(0,1),subsets((0,1)),period=None,scales=(8,),d=None)


def regions(cases):
    """Larger regions also used by the 35-lap integration."""
    by_name = {c.name:c for c in cases}
    w = by_name["wedge"]
    pins = (*range(240,261),2289,2568)
    vectors = {**w.vectors, **{f"single_{i}":(i,) for i in pins}, "all":pins}
    yield replace(w,name="head",pins=pins,vectors=vectors)
    route, promo, retire = (by_name[n] for n in ("route","promote","retire"))
    pins = route.pins + promo.pins + retire.pins
    vectors = {**route.vectors,**promo.vectors,**retire.vectors,
               "both":promo.pins[:3]+retire.pins[1:3], "all":pins}
    yield replace(route,name="narrow",pins=pins,vectors=vectors)


def compile_case(c):
    return compile_tile(c.pos,c.edges,c.pins,c.scales,period=c.period,width=c.width)


def receiver():
    """Every d=3 PARK vertex, including the mathematical terminal port."""
    from .walk_incidence import incidence
    pos,edges,_ = incidence(3,"PARK")
    pins = tuple(range(len(pos)))
    vectors = {"quiet":(), "all":pins}
    vectors.update({f"edge{i}":tuple(sorted(e.detectors)) for i,e in enumerate(edges)})
    rng = Random(75)
    for i in range(32):
        vectors[f"dense{i}"] = tuple(j for j in pins if rng.getrandbits(1))
    return PhysicalCase("park3",pos,edges,pins,vectors,d=3,period=28)


def receiver_sweep():
    """Measure algorithmic sign mistakes independently of implementation errors."""
    from .walk_incidence import incidence
    for d in (3,5,7,9):
        pos,edges,_ = incidence(d,"PARK")
        dec = Boxes(pos,edges,period=7*(d+1),trace=True)
        unresolved, mistakes = 0, []
        for e in edges:
            word,left,_ = dec.decode(e.detectors,(2,4))
            if left:
                unresolved += 1
            elif word!=e.label:
                mistakes.append(dict(hits=sorted(e.detectors),expected=e.label,decoded=word))
        yield dict(d=d,columns=len(edges),unresolved=unresolved,wrong=len(mistakes),
                   first_error=next(iter(mistakes),None))


def bench(tile, count, mapped):
    n = len(tile.pins)
    w = tile.width
    m = len(tile.stages[-1].cells)
    probes = "" if mapped else "\n".join(
        f'        if (dut.flow.tokens[{5*i-2}] && in_ready) '
        f'$display("win {i-1} %h",dut.level{i}.win);'
        for i in range(1,len(tile.stages)+1))
    return f"""module bench;
    reg clk=0, rst=1, in_valid=0, out_ready=1;
    reg [{n-1}:0] hits, rom[0:{count-1}];
    wire in_ready, out_valid, unresolved;
    wire [{w-1}:0] correction;
    wire [{m-1}:0] pending;
    walk_box_tile dut(.*);
    integer i=0, t, enabled=0;
    reg held=0;
    reg [{w+m}:0] prior;
    initial begin
        $readmemh("vectors.hex",rom);
        // Flush an in-flight token before starting the scored stream.
        #1 clk=1; #1 clk=0; rst=0; in_valid=1; hits='1;
        repeat (3) begin #1 clk=1; #1 clk=0; end
        rst=1; #1 clk=1; #1 clk=0; rst=0;
        for (t=0; t<{count*4+tile.latency+32}; t=t+1) begin
            out_ready=(t%11>2 && t%7!=5 && t!={tile.latency});
            if (i>={count}) in_valid=0;
            else if (!in_valid || in_ready) in_valid=t%13!=9;
            hits=in_valid ? rom[i] : '0;
            #1;
            if (in_ready!==(!out_valid || out_ready)) $fatal(1,"spurious input stall");
            if (held && (out_valid!==1 || prior!=={{unresolved,correction,pending}}))
                $fatal(1,"changed under backpressure");
            held=out_valid && !out_ready;
            prior={{unresolved,correction,pending}};
            if (held) $display("hold");
            if (in_valid && in_ready) begin
                $display("in %0d",enabled);
                i=i+1;
            end
{probes}
            if (out_valid && out_ready)
                $display("out %0d %h %h %b",enabled,correction,pending,unresolved);
            if (in_ready) enabled=enabled+1;
            clk=1; #1 clk=0;
        end
        $finish;
    end
endmodule
"""


def synthesize(out):
    from .walk_automaton_synth import statistics

    yosys = which("yosys") or which("yowasp-yosys")
    if not yosys:
        raise RuntimeError("need Yosys with ABC")
    script = ("read_verilog -sv design.sv; hierarchy -check -top walk_box_tile; "
              "synth -flatten -top walk_box_tile -noabc; check -assert; "
              "abc -lut 6; clean; check -assert; stat -json; ltp -noff; "
              "write_verilog -noattr mapped.v")
    with (out/"synth.log").open("w") as log:
        subprocess.run([yosys,"-p",script],cwd=out,stdout=log,stderr=subprocess.STDOUT,
                       check=True,timeout=600)
    return statistics((out/"synth.log").read_text())


def replay(out, tile, ref, mapped):
    (out/"bench.sv").write_text(bench(tile,len(ref),mapped))
    subprocess.run(["iverilog","-g2012","-s","bench","-o","sim",
                    "mapped.v" if mapped else "design.sv","bench.sv"],cwd=out,check=True)
    run = subprocess.run(["vvp","sim"],cwd=out,stdout=subprocess.PIPE,text=True,timeout=180)
    (out/"replay.log").write_text(run.stdout)
    run.check_returncode()
    inputs, outputs, probes, holds = [], [], [[] for _ in tile.stages], 0
    for line in run.stdout.splitlines():
        kind,*fields = line.split()
        if kind=="in":
            inputs.append(int(fields[0]))
        elif kind=="win":
            probes[int(fields[0])].append(int(fields[1],16))
        elif kind=="out":
            outputs.append((int(fields[0]),*(int(s,16) for s in fields[1:])))
        elif kind=="hold":
            holds += 1
    if len(ref)!=len(inputs) or len(ref)!=len(outputs) or not holds:
        raise ValueError(f"transfer count or missing stalls at {out}")
    if not mapped and any(len(q)!=len(ref) for q in probes):
        raise ValueError("winner stream length")
    for i,((name,(word,pending,logs)),start,got) in enumerate(zip(ref.items(),inputs,outputs,strict=True)):
        mask = sum(1<<tile.stages[-1].cells.index(p) for p in pending)
        expected = start+tile.latency, word, mask, int(bool(mask))
        if expected != got:
            raise ValueError((out,name,expected,got))
        if not mapped:
            for j,stage in enumerate(tile.stages):
                centers = [p.center for k,p in enumerate(stage.candidates) if probes[j][i]>>k&1]
                expect = logs[j]["winners"] if j<len(logs) else []
                if centers != expect:
                    raise ValueError((out,name,j,centers,expect))
    return holds


def check(case, out, synth=False):
    tile = compile_case(case)
    out.mkdir(exist_ok=True,parents=True)
    (out/"tile.sv").write_text(emit(tile))
    (out/"design.sv").write_text("\n".join(p.read_text() for p in (*SOURCES,out/"tile.sv")))
    words = [sum(1<<case.pins.index(u) for u in hits) for hits in case.vectors.values()]
    (out/"vectors.hex").write_text("".join(f"{x:x}\n" for x in words))
    dec = Boxes(case.pos,case.edges,period=case.period,trace=True)
    ref = {n:dec.decode(h,case.scales) for n,h in case.vectors.items()}
    summary = dict(**tile.stats(),vectors=len(words),unresolved=sum(bool(r[1]) for r in ref.values()),
                   stalled_output_cycles=replay(out,tile,ref,False))
    if synth:
        summary["mapping"] = synthesize(out)
        if replay(out,tile,ref,True)!=summary["stalled_output_cycles"]:
            raise ValueError("netlist changed timing")
        summary["mapping"]["replayed"] = len(words)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--synth", action="store_true")
    args = p.parse_args()
    cases = list(physical_cases())
    tiles = {c.name:check(c,BUILD/c.name,args.synth)
             for c in (*synthetic(),*cases,*regions(cases),receiver())}
    print(json.dumps(dict(tiles=tiles,receiver_sweep=list(receiver_sweep())),indent=2))


if __name__=="__main__":
    main()
