"""Run the live controller from raw reports with bank-private, immutable ROMs."""
import json
from shutil import copyfile
import subprocess

from .walk_resident_check import RESIDENT, ROOT, code, config, design
from .walk_stream_channels import pages
from .walk_stream_check import stitch
from .walk_stream_feedback import combined, tap_module, verify_live, check_readout, witness_ids


def build(out,meter,root=RESIDENT):
    files=design(out,config("low"),root)
    (out/"meter.sv").write_text(meter)
    (out/"taps.sv").write_text(tap_module())
    copyfile(root/"xy.hex",out/"xy.hex")
    tb=(ROOT/"tests/walk_stream_factory_tb.sv").read_text()
    (out/"tb.sv").write_text(tb.replace("IDS_PARAM","956088").replace("WORDS_PARAM","1"))
    rtl=[ROOT/"rtl"/f"walk_{s}.sv" for s in
         ("early_control","early","dock_tree","stream_receiver","stream_factory")]
    subprocess.run(["iverilog","-g2012","-DWALK_RESIDENT","-s","bench","-o","sim",
                    *files,*rtl,"meter.sv","taps.sv","tb.sv"],cwd=out,check=True,timeout=300)


def simulate(out,name,laps):
    records=[r for l in laps for r in l["rows"]]
    if len(records)!=3927 or any(r.bit_length()>507 for r in records):
        raise ValueError("unexpected raw input")
    (out/"reports.hex").write_text("".join(f"{r:x}\n" for r in records))
    log=out/f"{name}.log"
    with log.open("w") as f:
        subprocess.run(["vvp","sim"],cwd=out,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=850)
    return log.read_text()


def replay(out,slabs,clean,laps,noisy,ids):
    codes=[code(l["name"]) for l in laps]
    # Assertions only. The DUT selects memory from its own dispatch.
    (out/"templates.hex").write_text("".join(f"{op:x}\n" for op in codes))
    s=stitch(slabs)
    if s.laps!=tuple(l["name"] for l in laps):
        raise ValueError("expected reference branch")
    witness=[(s.pos[v][0],v) for v in witness_ids(pages(7,slabs))]
    readout=[(s.pos[v][0],v) for v in ids]
    result=verify_live(simulate(out,"combined",laps),laps,witness,codes)
    second=check_readout(simulate(out,"readout",noisy),clean,noisy,readout,codes,slabs)
    return dict(combined=result,readout=second)


def run(root=RESIDENT):
    from .walk_box_job import job
    from .walk_meter_rtl import emit
    from .walk_stream_inputs import fixed_continuation
    from .walk_stream_reports import readout
    out=root/"live_checked"
    build(out,emit(7,narrow=True),root)
    clean=job(42)
    data=replay(out,list(fixed_continuation(7,0,42)),clean,combined(),*readout(clean))
    (out/"report.json").write_text(json.dumps(data,indent=2)+"\n")
    return data


if __name__=="__main__":
    print(json.dumps(run(),indent=2))
