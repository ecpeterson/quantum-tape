"""Compile raw reports, local cancellation, timed layers and result registers."""

import argparse
import json
import subprocess
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from . import walk_stack_rtl
from .walk_carry import Carry, CarryGeometry
from .walk_carry_meter import CarryMeter, Taps
from .walk_surgery_meter import hidden_inputs
from .walk_surgery_rtl import Layout

ROOT = Path(__file__).resolve().parents[1]


def parameters(g):
    dec = Carry(g)
    plan = Taps(g)
    hw = Layout(dec.compiled)
    width = max(map(len, plan.ids))
    program = defaultdict(list)
    prev = {}
    k = dec.offset
    for t, row in enumerate(g.slices):
        current = {q: f"reports[{i}]" for i, q in enumerate(plan.ids[t])}
        taps = prev | current

        def xor(ms, taps=taps):
            return " ^ ".join(taps[q] for q in ms) or "1'b0"

        lines = [f"events[{hw.site[v]}] = {xor(plan.checks[v])};" for v in row.sites]
        for p, ms in enumerate(plan.out[t]):
            if ms:
                lines.append(f"next_raw[{p + k}] = raw[{p + k}] ^ {xor(ms)};")
        if t in dec.start:
            j = dec.start[t]
            a = g.ring.pairs[j] + k
            slot = dec.slot(j)
            lines.append(f"next_raw[{slot}] = raw[{a}] ^ raw[{a + 1}] ^ {xor(plan.extra[t])};")
            lines.append(f"next_frame[{slot}] = frame[{a}] ^ frame[{a + 1}];")
        prev = {q: f"prior[{i}]" for i, q in enumerate(plan.ids[t])}
        program[tuple(sorted(lines))].append(t)
    rows = []
    for lines, times in program.items():
        rows.append(f"            {', '.join(map(str, times))}: begin")
        rows.extend("                " + s for s in lines)
        rows.append("            end")
    verdict = [f"            {t}: commit[{dec.slot(j)}] = 1;" for t, j in dec.deadline.items()]
    spec = {
        "PATCHES": g.ring.slots,
        "BANK": k,
        "REPORTS": width,
        "SITES": hw.n,
        "ROUNDS": g.nt,
        "LIMIT": dec.last,
        "FINAL": max(g.nt + 1, max(dec.deadline)),
        "TAPS": "\n".join(rows),
        "COMMIT": "\n".join(verdict),
    }
    return spec, hw, plan


def emit(g):
    spec, hw, _ = parameters(g)
    src = (ROOT / "rtl/walk_carry.sv.in").read_text()
    for key, value in spec.items():
        src = src.replace("@" + key + "@", str(value))
    return "\n".join([hw.emit(), walk_stack_rtl.emit(hw.g), src])


def bench(spec, shots):
    return f"""
module tb;
    localparam integer M={spec["REPORTS"]}, NT={spec["ROUNDS"]}, SHOTS={shots},
        S={spec["PATCHES"] + spec["BANK"]}, P={spec["PATCHES"]}, LIMIT={spec["LIMIT"]};
    reg clk=0,rst=0,en=1,in_valid=0;
    reg [M-1:0] reports;
    wire in_ready, zz, zz_valid, done, pending, retired, promoted, occupied;
    wire [P-1:0] z;
    wire [S-1:0] raw, frame;
    reg [M-1:0] mem[0:NT*SHOTS-1];
    walk_carry dut(.*);
    integer s,t,j;
    task cycle; begin
        #1; clk=1; #1; clk=0; #1;
    end endtask
    initial begin
        $readmemh("reports.hex",mem);
        for (s=0; s<SHOTS; s=s+1) begin
            rst=1; en=1; cycle(); rst=0;
            for (t=0; t<LIMIT && !done; t=t+1) begin
                if (in_ready!==(t<NT)) $fatal(1,"request error at %d",t);
                if (t<NT && t%7==2) begin
                    in_valid=0; reports='1; cycle();
                    if (!in_ready || retired || zz_valid) $fatal(1,"input bubble");
                end
                in_valid=(t<NT);
                reports=t<NT?mem[s*NT+t]:'1;
                cycle(); j=1; reports='1;
                while (!retired && j<100) begin
                    if (in_ready || done || zz_valid) $fatal(1,"early pulse");
                    if ((j+t)%23==0) begin
                        en=0; cycle(); en=1;
                        if (retired) $fatal(1,"advanced while disabled");
                    end
                    cycle(); j=j+1;
                end
                if (!retired) $fatal(1,"missed retirement");
                $display("%d %d %d %h %h %h %h %h %h %h %h %h",s,t,j,raw,frame,
                           promoted,occupied,zz_valid,zz,done,pending,z);
            end
            if (!done) $fatal(1,"cleanout deadline");
            cycle();
            if (retired || zz_valid || in_ready || !done) $fatal(1,"terminal protocol");
        end
        $finish;
    end
endmodule
"""


def _bits(xs):
    return sum(int(b) << i for i, b in enumerate(xs))


def stimuli(g, shots, seed):
    """Hidden-input clean and noisy records, then dense report stress."""
    import numpy as np

    samples = []
    for s in range(shots):
        if s == 0 and g.ring.distance == 7 and g.ring.after == 32 and g.ring.starts == (16, 32, 48):
            from .walk_carry_demo import sample

            record, _ = sample(g)
        elif s % 4 < 3:
            p = (0, 0.001, 0.01)[s % 4]
            record = hidden_inputs(g, p).compile_sampler(seed=seed + s).sample(1)[0]
        else:
            record = np.random.default_rng(seed + s).integers(
                0, 2, size=g.circuit.num_measurements, dtype=np.uint8
            )
        samples.append(record[: g.circuit.num_measurements])
    return samples


def expected(g, rec):
    dev = CarryMeter(g)
    dec = dev.decoder
    while not dev.closed:
        t = dec.t
        result = dev.clock(rec[dev.plan.ids[t]] if t < g.nt else None)
        occ = int(bool(dec.stack.occupied()))
        yield (
            _bits(dev.raw),
            _bits(dec.frame),
            int(bool(dec.up)),
            occ,
            int(result is not None),
            0 if result is None else result[1],
            int(dev.closed),
            int(dev.closed) * occ,
            _bits(dec.frame[dec.offset :]) ^ _bits(dev.raw[dec.offset :]),
        )


def verify(g, shots=4, seed=1041, *, mapped=None):
    spec, hw, plan = parameters(g)
    data = stimuli(g, shots, seed)
    with TemporaryDirectory() as td:
        root = Path(td)
        (root / "carry.sv").write_text(emit(g) if mapped is None else Path(mapped).read_text())
        (root / "tb.sv").write_text(bench(spec, shots))
        (root / "reports.hex").write_text(
            "".join(f"{_bits(rec[ids]):x}\n" for rec in data for ids in plan.ids)
        )
        subprocess.run(
            ["iverilog", "-g2012", "-s", "tb", "-o", "sim", "carry.sv", "tb.sv"],
            cwd=root,
            check=True,
        )
        proc = subprocess.run(["vvp", "sim"], cwd=root, capture_output=True, text=True, check=False)
        if proc.returncode:
            raise ValueError(proc.stdout[-600:] + proc.stderr[-600:])
    results = iter(line for line in proc.stdout.splitlines() if "$finish" not in line)
    tests = []
    cycles = hw.cycles + walk_stack_rtl.CYCLES + 1
    for i, rec in enumerate(data):
        signs = []
        promotions = occupied = 0
        for t, want in enumerate(expected(g, rec)):
            fields = next(results).split()
            if list(map(int, fields[:3])) != [
                i,
                t,
                cycles if t < g.nt + 2 else walk_stack_rtl.CYCLES + 1,
            ]:
                raise ValueError(("timing", i, t, fields))
            got = tuple(int(v, 16) for v in fields[3:])
            if want != got:
                raise ValueError(("state mismatch", i, t, want, got))
            if got[4]:
                signs.append([t, got[5]])
            promotions += got[2]
            occupied += got[3]
        if len(signs) != len(g.ring.pairs):
            raise ValueError("dropped sign")
        tests.append(
            {
                "retirements": t + 1,
                "promoting_rounds": promotions,
                "occupied_rounds": occupied,
                "emitted": signs,
                "pending": got[7],
                "terminal_z_bit_mask": got[8],
            }
        )
    if next(results, None) is not None:
        raise ValueError("extra output")
    return {
        "d": g.ring.distance,
        "starts": g.ring.starts,
        "results": tests,
        "mapped": mapped is not None,
        "seed": seed,
        "reports": spec["REPORTS"],
        "slots": spec["BANK"],
        "enabled_clocks_per_round": cycles,
        "enabled_clocks_per_extra_drain": walk_stack_rtl.CYCLES + 1,
    }


def cases():
    from .walk_sequence import single_station

    yield "base5", CarryGeometry(5), 4
    yield "trace7", CarryGeometry(7, after=32), 4
    pairs = (0, 1, 0, 1, 0, 1)
    yield "fixed6", CarryGeometry(5, pairs=pairs, gap=single_station(5, pairs), after=36), 3
    yield "tight", CarryGeometry(7, gap=0), 3


def synthesize(g, root):
    """Map the combined design. Simulate an exported copy of this mapping."""
    from shutil import which

    from .walk_automaton_synth import statistics

    tool = which("yosys") or which("yowasp-yosys")
    if not tool:
        raise RuntimeError("synthesis requires Yosys with ABC")
    root.mkdir(exist_ok=True, parents=True)
    src = emit(g)
    (root / "combined.sv").write_text(src)
    cmd = "read_verilog -sv combined.sv; proc -norom; synth -top walk_carry -flatten -noabc -nofsm; abc -lut 6; clean -purge; check -assert; stat -json; ltp -noff; splitnets; clean -purge; write_verilog -noattr mapped.v"
    with (root / "combo.log").open("w") as log:
        subprocess.run(
            [tool, "-p", cmd], cwd=root, stdout=log, stderr=subprocess.STDOUT, check=True
        )
    return {
        "map": statistics((root / "combo.log").read_text()),
        "replay": verify(g, 2, mapped=root / "mapped.v"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case", choices=["base5", "trace7", "fixed6", "tight", "all"], default="base5"
    )
    parser.add_argument("--out", type=Path, default=Path("build/walk-rtl/carry"))
    parser.add_argument("--synth", action="store_true")
    parser.add_argument("--emit-only", action="store_true")
    args = parser.parse_args()
    tests = {}
    for name, g, shots in cases():
        if args.case not in ("all", name):
            continue
        root = args.out / name
        root.mkdir(parents=True, exist_ok=True)
        (root / "combined.sv").write_text(emit(g))
        if not args.emit_only:
            tests[name] = synthesize(g, root) if args.synth else verify(g, shots)
    print(json.dumps(tests, indent=2))


if __name__ == "__main__":
    main()
