"""Coarse synthesis and post-process simulation for the d=7 decoder.

    python -m php.walk_reconsider_synth build/walk-rtl/reconsider7 \
        --save docs/walk-reconsider-synth.json

Compile the graph ROMs first with php.walk_reconsider_rtl. Requires Yosys
or YoWASP Yosys and Icarus. Graph memories are black boxes during synthesis.
In the comparison bench they have the same combinational contents as the
RTL, addressed independently by the netlist. Work in a fresh directory.
"""

import argparse
import json
import re
import subprocess
from hashlib import sha256
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
RTL = ROOT / "rtl"
YOSYS_SCRIPT = (
    "read_verilog -sv walk_six.sv decoder.sv; hierarchy -check -top walk_reconsider; "
    "proc -norom; opt; check -assert; memory -nomap; opt; check -assert; "
    "stat; write_json net.json; write_verilog -noattr coarse.v"
)


def _prepare(work, source, six, lanes):
    # Only replace the ROM declarations, initializers and reads. Restrict
    # this transformation to the known combinational interface.
    start = source.index("    logic [19:0] rows")
    end = source.index("    logic [5:0] previous", start)
    shadow = source[:start] + source[end:]
    blackboxes = []
    ports = []
    reference = [
        source.replace("walk_reconsider", "orig_reconsider").replace("walk_six", "orig_six"),
        six.replace("walk_six", "orig_six"),
    ]
    for name, expr, ab, db in [
        ("rows", "page+slot[v][11:9]", 12, 20),
        ("sites", "address", 20, 60),
        ("routes", "pc", 24, 53 * lanes),
    ]:
        read = f"{name}[{expr}]"
        if shadow.count(read) != 1 or f'$readmemh("{name}.hex",{name})' not in source[start:end]:
            raise ValueError(f"unexpected interface for {name}")
        shadow = shadow.replace(read, f"{name}_data")
        decl = f"module graph_{name}(input wire [{ab - 1}:0] addr, output wire [{db - 1}:0] data);"
        blackboxes.append(f"(* blackbox *) {decl} endmodule")
        reference.append(f"{decl} assign data=bench.reference.{name}[addr]; endmodule")
        ports.append(
            f"wire [{db - 1}:0] {name}_data; graph_{name} rom_{name}(.addr({expr}), .data({name}_data));"
        )
    point = shadow.index("    function automatic")
    (work / "decoder.sv").write_text(
        "\n".join([*blackboxes, shadow[:point], *ports, shadow[point:]])
    )
    (work / "walk_six.sv").write_text(six)
    (work / "reference.sv").write_text("\n".join(reference) + "\n")


def _inventory(net):
    memories = {}
    ff = 0
    for mod in ("walk_reconsider", "walk_six"):
        for name, cell in net["modules"][mod]["cells"].items():
            kind = cell["type"]
            params = cell["parameters"]
            if kind == "$mem_v2":
                memories[name] = {
                    k.lower(): int(params[k], 2) for k in ("WIDTH", "SIZE", "RD_PORTS", "WR_PORTS")
                }
            if "dff" in kind:
                ff += int(params["WIDTH"], 2)
    if not ff or not memories:
        raise ValueError("unexpected Yosys cell inventory")
    return dict(
        standalone_ff_bits=ff,
        memory_bits=sum(m["width"] * m["size"] for m in memories.values()),
        read_ports=sum(m["rd_ports"] for m in memories.values()),
        write_ports=sum(m["wr_ports"] for m in memories.values()),
        memories=memories,
    )


def _run(cmd, cwd):
    result = subprocess.run(
        cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600
    )
    if result.returncode:
        raise RuntimeError(result.stdout[-2500:])
    return result.stdout


def verify(target):
    target = Path(target).resolve()
    yosys = which("yosys") or which("yowasp-yosys")
    if not yosys:
        raise RuntimeError("need yosys or yowasp-yosys on PATH")
    meta = json.loads((target / "rom.json").read_text())
    if meta["d"] != 7:
        raise ValueError("d=7 ROMs required")
    decoder = target / "decoder.sv"
    six = RTL / "walk_six.sv"
    bench = RTL / "walk_reconsider_equiv.sv"
    paths = [decoder, six, bench] + [target / f"{name}.hex" for name in ("rows", "sites", "routes")]
    hashes = {f.name: sha256(f.read_bytes()).hexdigest() for f in paths}
    with TemporaryDirectory() as folder:
        work = Path(folder)
        _prepare(work, decoder.read_text(), six.read_text(), meta["lanes"])
        log = _run([yosys, "-p", YOSYS_SCRIPT], work)
        if not (work / "coarse.v").exists():
            raise RuntimeError(log[-2500:])
        summary = _inventory(json.loads((work / "net.json").read_text()))
        _run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "bench",
                "-o",
                "sim",
                "reference.sv",
                "coarse.v",
                str(bench),
            ],
            work,
        )
        output = _run(["vvp", str(work / "sim")], target)
        found = re.search(r"^passed (\d+) (\d+) (\d+)$", output, re.M)
        if not found:
            raise RuntimeError(output[-1000:])
        rows, clocks, packets = map(int, found.groups())
    return dict(
        d=7,
        scope="Decoder and walk_six only. Three combinational graph ROMs are black boxes. Memory ports are logical ports before physical mapping. No placement or frequency inference.",
        excluded_graph_rom_bits=meta["rom_bits"],
        tool=next((s for s in log.splitlines() if s.startswith("Yosys ")), Path(yosys).name),
        script=YOSYS_SCRIPT,
        warnings=[s for s in log.splitlines() if s.startswith("Warning:")],
        **summary,
        replay=dict(
            scope="Synthetic INIT, CX0, XC1 and SWAP1 prefix. RTL and coarse netlist read the same ROM arrays using their own addresses. Compare outputs each clock including reset, packet banks and live occupancy each row. Finite simulation only.",
            rows=rows,
            clocks=clocks,
            packets=packets,
        ),
        sha256=hashes,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path, nargs="?", default=ROOT / "build/walk-rtl/reconsider7")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    report = json.dumps(verify(args.target), indent=2)
    if args.save:
        args.save.write_text(report + "\n")
    print(report)
