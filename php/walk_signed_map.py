"""Map the entire protected processor, counting its compiled ROMs separately."""
import json
from shutil import which
import subprocess

from .walk_autonomous_rtl import SOURCES
from .walk_early_rtl import save
from .walk_signed_rtl import ROOT, BUILD
from .walk_site_meter import emit


def map_processor():
    yosys = which("yosys") or which("yowasp-yosys")
    if not yosys:
        raise RuntimeError("need Yosys with ABC")
    if not (BUILD / "site_meter.sv").exists():
        (BUILD / "site_meter.sv").write_text(emit())
    # Check that Yosys reads the actual table initializers, then leave a
    # macro instance. All mutable state, including the FIFO, context bank
    # and candidate memory, is charged to the generic LUT + FF mapping.
    src = " ".join(f'"{ROOT}/rtl/walk_{s}.sv"' for s in SOURCES if s != "serial_vote")
    script = (f"read_verilog -sv -DWALK_SITE site_meter.sv {src}; "
              "hierarchy -check -top walk_autonomous; proc -norom; check -assert; "
              "tee -o memory.json stat -json walk_signed_tables; "
              "blackbox walk_signed_tables; synth -top walk_autonomous -noabc -nofsm; "
              "check -assert; abc -lut 6; clean; check -assert; "
              "tee -o logic.json stat -json; write_verilog -noattr mapped.v")
    with (BUILD / "synthesis.log").open("w") as output:
        subprocess.run([yosys, "-p", script], cwd=BUILD, stdout=output,
                       stderr=subprocess.STDOUT, check=True, timeout=900)


def summary():
    mem = json.loads((BUILD / "memory.json").read_text())["modules"]["\\walk_signed_tables"]
    tables = json.loads((BUILD / "rom.json").read_text())
    if (mem["num_memories"], mem["num_memory_bits"]) != (len(tables["tables"]), tables["bits"]):
        raise ValueError("ROM footprint disagrees with compiler")
    data = json.loads((BUILD / "logic.json").read_text())
    modules = {k.lstrip("\\"): v["num_cells_by_type"] for k, v in data["modules"].items()}
    blocks = {}
    instances = {}

    def count(name, n, group):
        for label in ("walk_early", "walk_signed_decoder", "walk_chart_bank", "walk_chart"):
            if name == label or ("\\" + label + "\\") in name:
                group = label
        instances[name] = instances.get(name, 0) + n
        block = blocks.setdefault(group, dict(luts=0, flip_flops=0))
        for cell, mult in modules[name].items():
            if cell in modules:
                count(cell, n * mult, group)
            elif cell == "$lut":
                block["luts"] += n * mult
            elif "DFF" in cell:
                block["flip_flops"] += n * mult
            elif cell != "walk_signed_tables":
                raise ValueError(f"unaccounted cell {cell}")

    count("walk_autonomous", 1, "walk_autonomous")
    totals = data["design"]["num_cells_by_type"]
    luts, ff = totals["$lut"], sum(v for k, v in totals.items() if "DFF" in k)
    if (sum(b["luts"] for b in blocks.values()) != luts or
            sum(b["flip_flops"] for b in blocks.values()) != ff or
            totals.get("walk_signed_tables") != 1 or
            any(instances.get(k) != 3 for k in ("walk_early_lane", "walk_meter",
                                                "walk_report_ring", "walk_event_sender"))):
        raise ValueError("logic totals or lane multiplicity disagree")
    return dict(tool=data["creator"], top="walk_autonomous", luts=luts, flip_flops=ff,
                blocks=blocks, rom=tables, lanes=3, depth=8, slots=8, cap=40, pairs=128)


if __name__ == "__main__":
    map_processor()
    report = summary()
    save(BUILD / "mapping.json", report)
    print(report)
