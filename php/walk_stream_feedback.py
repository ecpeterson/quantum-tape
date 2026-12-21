"""Drive the d=7 streaming decoder and 35-lap controller from raw reports."""
from collections import defaultdict
import subprocess

from .walk_bus import opcode
from .walk_stream_check import images, stitch
from .walk_stream_channels import pages
from .walk_stream_rtl import ROOT, banks, emit, sources


def combined():
    from .walk_box_job import job, y_s_fault
    from .walk_box_route_fault import route_fault
    return y_s_fault(route_fault(job(42, fault=True)))


def tap_module():
    from .walk_wedge_rtl import packed_taps
    taps=packed_taps(7)
    if tuple(u for u,_,_ in taps)!=tuple(range(240,261)):
        raise ValueError("unexpected diagonal comparison order")
    expr=",".join(f"bits[{i}]" for _,_,i in reversed(taps))
    return f"""
module walk_stream_taps(input wire clk,ce,input wire [506:0] bits,output logic [20:0] wedge);
    always_ff @(posedge clk) if (ce) wedge<={{{expr}}};
endmodule
"""


def witness_ids(channels):
    local={1:[1496,2088,2663],2:[2289,2568],30:[27818],31:[240,340]}
    return tuple(channels.bases[i]+v for i,ids in local.items() for v in ids)


def prepare(out,c,slabs,laps,additional=()):
    """Back the geometry reads for the physical witnesses in walk_box_cases.

    The hit IDs here also serve as a check on the meter. No detector
    samples or packet masks are supplied to the factory.
    """
    shot=stitch(slabs)
    if shot.laps!=tuple(l["name"] for l in laps):
        raise ValueError("wrong branch geometry for this replay")
    shot.channels=pages(7,slabs)
    combined_ids=witness_ids(shot.channels)
    shot.hits=tuple(sorted(set(combined_ids).union(additional)))
    _,ids,count=images(out,c,shot)
    expected=[(shot.pos[v][0],v) for v in combined_ids]
    other=[(shot.pos[v][0],v) for v in additional]
    (out/"stream.sv").write_text(emit(c)+tap_module())
    decl,read,_=banks(c)
    tb=(ROOT/"tests/walk_stream_factory_tb.sv").read_text()
    (out/"tb.sv").write_text(tb.replace("IDS_PARAM",str(ids)).replace(
        "WORDS_PARAM",str(64*count)).replace("BANK_DECLARATIONS","\n".join(decl)).replace(
        "BANK_READS","\n".join(read)))
    codes=[23 if l["name"]=="PARK" else opcode(l["name"]) for l in laps]
    (out/"templates.hex").write_text("".join(f"{op:x}\n" for op in codes))
    return expected,other,codes


def build_live(out,c):
    rtl=[ROOT/"rtl"/f"walk_{s}.sv" for s in
         ("early_control","early","dock_tree","stream_receiver","stream_factory")]
    subprocess.run(["iverilog","-g2012","-s","bench","-o","sim",*sources(c),*rtl,
                    "meter.sv","stream.sv","tb.sv"],cwd=out,check=True,timeout=300)


def verify_live(log,laps,expected,codes):
    observed=defaultdict(list)
    for line in log.splitlines():
        if "$finish" in line:
            continue
        op,*args=line.split()
        observed[op].append(tuple(map(int,args)))
    def check(key,want):
        if observed[key]!=want:
            raise ValueError((key,observed[key],want))
    check("hit",expected)
    ts=[i for i,l in enumerate(laps) if l["name"]=="T+Y"]
    check("early",[((i+1)*112+93,7*((laps[i]["raw"]^laps[i]["corrected"])>>10&1)) for i in ts])
    check("launch",[((i+1)*112+95,7*int(laps[i+1]["name"].startswith("S"))) for i in ts])
    check("packet",[((i+2)*112+49,codes[i],l["raw"],l["corrected"]) for i,l in enumerate(laps[:-1])])
    check("frame",[(l["x"],l["z"]) for l in laps[:-1]])
    (reply,done,fault,uses,*reads),=observed["final"]
    if (reply,done,fault,uses)!=(12|((laps[-1]["x"]&1)<<1)|(laps[-1]["z"]&1),1,0,3360):
        raise ValueError(observed["final"])
    return dict(comparisons=3927,period=64,hits=len(expected),reads=reads,commits=len(observed["packet"]),
                launches=len(observed["launch"]),seam_requests=uses,reply=f"{reply:04b}",
                corrected_packets=[dict(lap=i+1,raw=l["raw"],signs=l["corrected"],
                                        x=l["x"],z=l["z"])
                                   for i,l in enumerate(laps) if l["raw"]!=l["corrected"]])


def live(out,c,slabs):
    from .walk_box_feedback import simulate
    from .walk_box_job import job
    from .walk_meter_rtl import emit as meter
    from .walk_stream_reports import readout
    laps=combined()
    clean=job(42)
    noisy,ids=readout(clean)
    expected,other,codes=prepare(out,c,slabs,laps,ids)
    (out/"meter.sv").write_text(meter(7,narrow=True))
    build_live(out,c)
    result=verify_live(simulate(out,"combined",laps),laps,expected,codes)
    result["locations"]=expected
    log=simulate(out,"readout",noisy)
    return dict(combined=result,readout=check_readout(log,clean,noisy,other,codes,slabs))


def check_readout(log,clean,noisy,other,codes,slabs):
    """Compare with an independent batch prediction, then the ideal frame.

    Readout discrepancies on a shared check can be attributed to either
    lap. Test the intervening frame, even when that frame later cancels.
    """
    from .walk_blind import _signs
    from .walk_factory import Controller
    from .walk_frame_trace import _key_for
    from .walk_stream_channels import select
    from .walk_stream_signature import signature
    word,left,_=select([v for _,v in other],pages(7,slabs))
    if left:
        raise ValueError("this readout fixture needs a multiscale oracle")
    physical=sum((l["raw"]^l["corrected"])<<(14*i) for i,l in enumerate(noisy))
    error=word^physical
    sig=signature([l["name"] for l in clean],error)
    if any(sig["propagated"].values()):
        raise ValueError("nonzero logical discrepancy on readout replay")
    expected=[dict(l) for l in noisy]
    ctl=Controller()
    for i,l in enumerate(expected[:-1]):
        key=_key_for(l["name"])
        packet=l["raw"]^((word>>(14*i))&16383)
        ctl.latch(key[0],_signs(key,[(packet>>j)&1 for j in range(14)]))
        l.update(corrected=packet,x=ctl.x,z=ctl.z)
    if ctl.checks!=0 or (ctl.x,ctl.z)!=(clean[-1]["x"],clean[-1]["z"]):
        raise ValueError("readout replay changed the final state")
    result=verify_live(log,expected,other,codes)
    result["differing_laps"]=sig["differing_laps"]
    result["propagated"]=sig["propagated"]
    result["flips"]=sum((a^b).bit_count() for x,y in zip(clean,noisy,strict=True)
                        for a,b in zip(x["rows"],y["rows"],strict=True))
    result["p"]=1e-4
    result["laps_with_hits"]=len({t//112 for t,_ in other})
    return result
