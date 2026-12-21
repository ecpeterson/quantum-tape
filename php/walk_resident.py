"""Reproduce the four-bank resident decoder and audits from geometry.

    python -m php.walk_resident --synth > docs/walk-resident.json

See docs/walking-resident.md for the shorter individual checks.
"""
import argparse
import json
from shutil import which
import subprocess

from . import walk_resident_check as check, walk_resident_geometry as geometry
from . import walk_resident_live as live, walk_resident_shards as shards
from .walk_resident_geometry import RESIDENT, ROOT
from .walk_pool import bank_layout


def map_directory(root):
    from .walk_automaton_synth import statistics
    out=root/"directory"
    out.mkdir(parents=True,exist_ok=True)
    rtl=(ROOT/"rtl/walk_resident_directory.sv").read_text()
    (out/"design.sv").write_text(geometry.constants(root)+rtl)
    dims=geometry.sizes(root)
    counts,_=bank_layout(dims)
    params=dict(BANKS=counts[0],LEVELS=len(counts),PORTS=sum(counts),
                SIZE=dims["size"],PIN=dims["pin"],ID=dims["id"])
    options=" ".join(f"-set {name} {value}" for name,value in params.items())
    script=(f"read_verilog -sv design.sv; chparam {options} walk_resident_directory; "
            "hierarchy -top walk_resident_directory -check; "
            "synth -flatten -noabc; abc -lut 6; clean; check -assert; stat -json; ltp -noff")
    with (out/"log").open("w") as f:
        subprocess.run([which("yosys") or "yowasp-yosys","-p",script],cwd=out,
                       stdout=f,stderr=subprocess.STDOUT,check=True,timeout=300)
    return statistics((out/"log").read_text())


def memory(root):
    def stats(name):
        return json.loads((root/name/"stats.json").read_text())
    joint=stats("shards")
    xy=json.loads((root/"layout.json").read_text())["bits"]
    return dict(physical=stats("physical"),boxes=stats("boxes"),banks=joint,xy=xy,
                all_payload_bits=joint["stored_bits"]+xy,
                synchronous_payload_bits=joint["stored_bits"]+xy-joint["translation_bits"])


def main():
    from tests.test_walk_resident_channels import audit as physical_audit
    from tests.test_walk_resident_boxes import audit as box_audit
    from tests.test_walk_resident_directory import check as check_directory
    from tests.test_walk_resident_shards import audit as shard_audit,verify_physical_halo
    from .walk_stream_ring import synthesize
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synth",action="store_true")
    args=parser.parse_args()
    root=RESIDENT
    geometry.build(root)
    shards.build(root)
    check_directory(root)
    audits=dict(physical=physical_audit(root/"physical"),
                boxes=box_audit(root/"boxes",dict(geometry.templates())),
                shards=shard_audit(root),halo=verify_physical_halo(root))
    result=dict(d=7,seed=42,memory=memory(root),audits=audits,
                traces=check.run(root),live=live.run(root))
    if args.synth:
        mapped={name:synthesize(root/("final_map_"+name),check.config(name)) for name in check.SLOTS}
        result["maps"]=dict(**mapped,directory=map_directory(root),translation=shards.synthesize(root))
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    main()
