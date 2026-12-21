"""Generate cascades of horizontally partitioned streaming stages.

The local engines have private memories and slot budgets. The ring shares
a row ingress and a serializer between consecutive stages. All ROM buses
are packed with low level numbers first, then low bank numbers first.
"""

from math import gcd

from .walk_pool import bank_counts
from .walk_stream_rtl import ROOT, sources as stream_sources


def sources(c):
    return [*stream_sources(c),ROOT/"rtl/walk_stream_ring.sv"]


def _counts(c,bank_count,channel_latency):
    counts = bank_counts(bank_count,len(c.scales))
    if any(c.period%e for e in counts) or channel_latency<1:
        raise ValueError("invalid bank geometry or latency")
    return counts


def emit(c,halos,bank_count=4,channel_latency=4):
    """Unroll the levels with a common bank count or one count per scale.

    c.slots is the capacity per bank, including copies from neighbors.
    Each halo is a number of lab X bins to receive on *each* side.
    For a physical level the caller must ensure halo >= twice the
    maximum pairwise cyclic X distance of any mechanism. The physical
    banks have separate channel ports and keep their low slots on the
    ROM buses so that each enable and word has the same bank index.
    """
    w,m,d,l = c.width,c.row,c.bits,len(c.scales)
    x, time = c.coord_bits,c.time_bits
    counts = _counts(c,bank_count,channel_latency)
    total = sum(counts)
    extra = ""
    if c.channels:
        e = counts[0]
        extra = f"""    output wire [{e*(d+(c.fan-1).bit_length())-1}:0] channel_addr,
    input wire [{e*c.channel_width-1}:0] channel_data,
"""
    lines = [f"""module walk_stream(
    input wire clk, rst, row_valid, row_last,
    input wire [{d-1}:0] row_base,
    input wire [{m-1}:0] row_hits,
    output wire row_ready,
    output wire [{d-1}:0] xy_addr,
    input wire [{2*x-1}:0] xy_data,
{extra}    output wire [{total-1}:0] rom_en,
    output wire [{total*(d+6)-1}:0] rom_addr,
    input wire [{total*(w+16)-1}:0] rom_data,
    output wire [{l-1}:0] commit,
    output wire [{l*time-1}:0] commit_time,
    output wire [{l*w-1}:0] delta,
    output wire overflow,
    output wire out_valid,out_end,out_last,
    output wire [{d-1}:0] out_id,
    input wire out_ready
);
    wire [{l-1}:0] failed;
    assign overflow = |failed;
    wire [{l}:0] valid,finish,final_row,ready;
    wire [{d-1}:0] id [0:{l}];
    wire [{x-1}:0] x [0:{l}], y [0:{l}];
    walk_stream_ingress #(.M({m}),.ID({d}),.DEPTH({c.depth}),.C({x})) queue(
        .clk(clk),.rst(rst),.row_valid(row_valid),.row_last(row_last),
        .row_base(row_base),.row_hits(row_hits),.row_ready(row_ready),
        .xy_addr(xy_addr),.xy_data(xy_data),
        .out_valid(valid[0]),.out_ready(ready[0]),.out_end(finish[0]),
        .out_last(final_row[0]),.out_id(id[0]),.out_x(x[0]),.out_y(y[0]));"""]
    previous,base = 1,0
    for j,(n,t,h,e) in enumerate(zip(c.slots,c.scales,halos,counts,strict=True)):
        k,b = j+1,max(1,t//2)
        a,r = e*(d+6),e*(w+16)
        # With split cells, a home hit may be b - gcd(bank width,b)
        # columns from the far edge of its cell outside the bank.
        minimum = 6*b + b-gcd(c.period//e,b) if t else 2 if c.isolate else 0
        if h<0 or (h<minimum and c.period//e+2*h<c.period):
            raise ValueError("incomplete competitor halo at a bank boundary")
        if t:
            ports = f".rom_addr(rom_addr[{base*(d+6)}+:{a}]),.rom_data(rom_data[{base*(w+16)}+:{r}])"
        else:
            lines.append(f"    assign rom_addr[0+:{a}]=0;")
            ports = ".rom_addr(channel_addr),.rom_data(channel_data)"
        lines.append(f"""    walk_stream_ring #(.N({n}),.ID({d}),.W({w}),
        .BANKS({e}),.C({x}),.T({time}),.PERIOD({c.period}),.HALO({h}),
        .PHYSICAL({int(not t)}),.B({b}),.GROUP({b//previous}),
        .LATENCY({c.latency if t else channel_latency}),.PREFER_COUNT({int(c.prefer_count)}),
        .ISOLATE({int(c.isolate and not t)}),
        .FAN({c.fan}),.SPAN({c.span}),.TRIM({int(c.trim)}),.DEG({c.degree})) level{j}(
        .clk(clk),.rst(rst),.in_valid(valid[{j}]),.in_ready(ready[{j}]),
        .in_end(finish[{j}]),.in_last(final_row[{j}]),.in_id(id[{j}]),
        .in_x(x[{j}]),.in_y(y[{j}]),
        .out_valid(valid[{k}]),.out_ready(ready[{k}]),.out_end(finish[{k}]),
        .out_last(final_row[{k}]),.out_id(id[{k}]),.out_x(x[{k}]),.out_y(y[{k}]),
        .rom_en(rom_en[{base}+:{e}]),{ports},
        .commit(commit[{j}]),.commit_time(commit_time[{time*j}+:{time}]),
        .delta(delta[{w*j}+:{w}]),.overflow(failed[{j}]));""")
        previous = b
        base += e
    lines.append(f"""    assign out_valid = valid[{l}];
    assign out_end = finish[{l}];
    assign out_last = final_row[{l}];
    assign out_id = id[{l}];
    assign ready[{l}] = out_ready;
endmodule
""")
    return "\n".join(lines)


def schedule(c,s,ref,period,halos,bank_count=4,channel_latency=4):
    """Exact ring timing assuming no overflow and an always-ready sink.

    Supply the same c, s and reference(c,s) as walk_stream_check.
    accepted, commits, last and stalls use the walk_stream_pressure.timing
    convention. bank_reads[level][bank] counts ROM requests, including
    padding. bank_copies[level][bank] counts all hit slots loaded in that
    bank, both owned and replicated. bank_costs[level][bank][interval]
    counts SCAN edges only, including flush intervals. There is one more
    cycle from a bank's latest CLOSE to the common release pulse.
    """
    from .walk_stream_pressure import scan_costs, timing
    counts = _counts(c,bank_count,channel_latency)
    reads,copies,costs,levels = [],[],[],[]
    previous = ref["rows"]
    for level,t,h,e in zip(ref["levels"],c.scales,halos,counts,strict=True):
        width = c.period//e
        latency = c.latency if t else channel_latency
        flush = 6 if t else 2*c.span
        reads.append([])
        copies.append([])
        costs.append([])
        for bank in range(e):
            lo = bank*width-h
            local = [[u for u in row if (s.pos[u][1]-lo)%c.period<width+2*h]
                     for row in previous]
            n = sum(map(len,local))
            if t:
                scans = scan_costs(s.pos,local,t//2,c.period,groups=len(level["rows"]))
                accesses = n*64
            else:
                # First absent plus latency more requests already in flight.
                scans = [sum(min(c.fan,len(s.channels[u])+1+latency)
                             if c.trim else c.fan for u in row) for row in local]
                scans.extend([0]*flush)
                accesses = sum(scans)
            reads[-1].append(accesses)
            copies[-1].append(n)
            costs[-1].append(scans)

        # Before the first release we synchronize on entry to LOAD.
        # Afterwards every end marker pops in unison. The only intervals
        # which can run independently are the start of a short tail.
        spans = [[v+latency if v else 0 for v in scans] for scans in costs[-1]]
        delays = list(map(max,zip(*spans,strict=True)))
        first_tail = len(level["rows"])-1
        if first_tail<flush:
            delay = max(sum(bank[first_tail:flush+1]) for bank in spans)
            delays[first_tail:flush+1] = [0]*(flush-first_tail)+[delay]
        # Timing assumes one DRAIN edge by default. Fold any extra edges
        # into its effective scan length, independent of the stage type.
        work = [d-1 if d else 0 for d in delays]
        levels.append((level["ratio"],level["rows"],work))
        previous = level["rows"]

    result = timing(ref["rows"],levels,period=period,depth=c.depth,
                    channel_span=c.span if c.channels else None)
    result["commits"] = [[tick+1 for tick in level] for level in result["commits"]]
    return dict(**result,bank_reads=reads,bank_copies=copies,bank_costs=costs)



def synthesize(out,c,halos=(4,6,12),bank_count=4,channel_latency=4):
    """Map row ingress, all bank engines and gather logic, excluding ROM."""
    from shutil import which
    import subprocess
    from .walk_automaton_synth import statistics

    out.mkdir(parents=True,exist_ok=True)
    yosys = which("yosys") or which("yowasp-yosys")
    if not yosys:
        raise RuntimeError("need Yosys with ABC")
    design = "\n".join(p.read_text() for p in sources(c))
    top = emit(c,halos,bank_count,channel_latency)
    (out/"design.sv").write_text(design+"\n"+top)
    script = ("read_verilog -sv design.sv; hierarchy -check -top walk_stream; "
              "synth -flatten -top walk_stream -noabc -nofsm; check -assert; "
              "abc -lut 6; clean; check -assert; stat -json; ltp -noff; "
              "write_verilog -noattr mapped.v")
    with (out/"synth.log").open("w") as f:
        subprocess.run([yosys,"-p",script],cwd=out,stdout=f,stderr=subprocess.STDOUT,
                       check=True,timeout=1200)
    return statistics((out/"synth.log").read_text())


def main():
    """Rebuild the four-bank capacity measurements."""
    from dataclasses import replace
    import json
    from .walk_stream_check import factory_config

    out = ROOT/"build/walk-rtl/resident"
    for case,slots in (("low",(16,6,4)),("high",(40,12,6))):
        c = replace(factory_config(case),slots=slots)
        stats = synthesize(out/f"map_{case}",c)
        text = json.dumps(dict(slots=slots,banks=4,halos=(4,6,12),**stats),indent=2)
        (out/f"map_{case}.json").write_text(text+"\n")
        print(text,flush=True)


if __name__=="__main__":
    main()
