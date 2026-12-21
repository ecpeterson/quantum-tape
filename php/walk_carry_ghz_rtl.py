"""Generate the fixed-station feed-forward circuit and exercise all branches."""

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from .walk_carry_ghz import geometry
from .walk_carry_meter import read
from .walk_carry_rtl import ROOT, _bits, emit, parameters
from .walk_inline import pack


def prepare(g):
    # Keep one physical record per branch, no injected errors. Only the
    # test harness uses this selection. DUT receives raw unlabelled bits.
    rec = g.physical.compile_sampler(seed=701).sample(128)
    signs, pending = read(g, pack(rec))
    if pending:
        raise ValueError("unexpected unresolved shot")
    picks = {}
    for j in range(len(rec)):
        first, second, repeat, a, b, c = [s >> j & 1 for s in signs]
        if first != repeat or a ^ b != first or b ^ c != second:
            raise ValueError("wrong noiseless stabilizer")
        picks.setdefault(first + 2 * second, (rec[j], b * 7))
    if len(picks) != 4:
        raise ValueError("missing GHZ branch")
    return [picks[i] for i in range(4)]


def verify(d):
    g = geometry(d)
    spec, _, plan = parameters(g)
    m = spec["REPORTS"]
    src = emit(g) + (ROOT / "rtl/walk_ghz.sv.in").read_text().replace("@WIDTH@", str(m))
    samples = prepare(g)
    dest = ROOT / f"build/walk-rtl/ghz{d}.sv"
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.write_text(src)
    bench = f"""
module tb;
    localparam integer M={m}, NT={g.nt};
    reg clk=0, rst=0, en=1, in_valid=0;
    reg [M-1:0] reports;
    wire [1:0] corrections,received;
    wire [2:0] corrected_z;
    wire in_ready,repeat_disagrees,done,pending;
    walk_ghz dut(.*);
    reg [M-1:0] mem[0:4*NT-1];
    integer shot,t,cycles;
    task step; begin #1; clk=1; #1; clk=0; #1; end endtask
    initial begin
        $readmemh("data.hex",mem);
        for (shot=0; shot<4; shot=shot+1) begin
            rst=1;step();rst=0;t=0;cycles=0;
            while (!done && cycles<NT*200) begin
                in_valid=(t<NT);
                if (in_ready && in_valid) begin
                    if (t=={g.ring.starts[2]} && received<1) $fatal(1,"late first sign");
                    if (t==NT-1 && received!=3) $fatal(1,"readout before commits");
                    reports=mem[shot*NT+t];t=t+1;
                end
                step();cycles=cycles+1;
            end
            if (!done || pending || repeat_disagrees || received!=3 || t!=NT)
                $fatal(1,"incomplete GHZ frame");
            $display("%d %d",corrections,corrected_z);
        end
        $finish;
    end
endmodule
"""
    with TemporaryDirectory() as td:
        root = Path(td)
        (root / "tb.sv").write_text(bench)
        (root / "data.hex").write_text(
            "".join(f"{_bits(bits[ids]):x}\n" for bits, _ in samples for ids in plan.ids)
        )
        subprocess.run(
            ["iverilog", "-g2012", "-s", "tb", "-o", "sim", str(dest), "tb.sv"],
            cwd=root,
            check=True,
        )
        result = subprocess.run(
            ["vvp", "sim"], cwd=root, capture_output=True, text=True, check=False
        )
        if result.returncode:
            raise ValueError(result.stdout[-350:] + result.stderr[-350:])
    got = [
        list(map(int, line.split())) for line in result.stdout.splitlines() if "$finish" not in line
    ]
    if got != [[i, val] for i, (_, val) in enumerate(samples)]:
        raise ValueError(got)
    return {
        "d": d,
        "starts": g.ring.starts,
        "terminal": g.ring.steps,
        "branch_and_terminal_z_masks": got,
    }


if __name__ == "__main__":
    print(json.dumps([verify(d) for d in (5, 7)], indent=2))
