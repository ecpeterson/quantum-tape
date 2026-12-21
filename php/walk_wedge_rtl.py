"""Replay the revised T station on physical Stim reports in Icarus.

    python -m php.walk_wedge_rtl --synth > docs/walk-wedge-rtl.json
"""
import argparse
from functools import lru_cache
import json
from pathlib import Path
from shutil import which
from subprocess import PIPE, run
from tempfile import TemporaryDirectory

import numpy as np
import stim

from .walk_circuit import checks, data_sites, step
from .walk_faults import _wire
from .walk_lap import compile_lap
from .walk_port_rank import layout
from .walk_syndrome import _record_order
from .walk_tip_audit import origin, physical

RTL = Path(__file__).resolve().parents[1] / "rtl/walk_wedge.sv"


@lru_cache(maxsize=3)
def _reports(d):
    records, _, cuts = _record_order(compile_lap(d, "T", True), d, True)
    centers = sorted(checks(d, offset=origin(d)))
    merge = step(d, width=2*d+1, offset=origin(d)-(2*d+2))
    moving = []
    for q in centers:
        site, = merge.contract[q]
        moving.append(site)
    return tuple(tuple((_wire(d, q), records[t, q]-cuts[t])
                       for q in (moving if t == d+1 else centers)) for t in range(d+2))


def report_taps(d, t):
    """(Lab wire, packed row-local bit) in center order, including hidden baselines."""
    if not 0 <= t <= d+1:
        raise ValueError("outside station comparison window")
    return _reports(d)[t]


def packed_taps(d):
    """First T+Y comparisons as (slab detector ID, lab wire, packed row-0 bit)."""
    incoming, _, rows = layout(d, "T+Y")
    packed = dict(report_taps(d, 0))
    return tuple((i, _wire(d, q), packed[_wire(d, q)])
                 for i, q in enumerate(rows[0]) if i >= len(incoming))


def _forced(c, d):
    """One full clean lap per top Z (including the exposed seed), then a control."""
    clean = c.without_noise()
    sim = stim.FlipSimulator(batch_size=d+1, seed=487)
    ticks = (i for i, op in enumerate(clean) if op.name == "TICK")
    next(ticks)
    cut = next(ticks)
    sim.do(clean[:cut])
    faults = np.zeros((clean.num_qubits, d+1), dtype=bool)
    for i in range(d):
        faults[_wire(d, (origin(d)+1+2*i, 1)), i] = True
    sim.broadcast_pauli_errors(pauli="Z", mask=faults)
    sim.do(clean[cut:])
    labels = sim.get_observable_flips().T
    if not (labels[:d, 9].all() and labels.sum() == d):
        raise ValueError("unexpected physical top-row packet signature")
    # Icarus sees physical outcomes, including random signs. Stim's flip
    # simulator supplies deviations from its ideal stabilizer reference.
    return clean.reference_sample() ^ sim.get_measurement_flips().T, sim.get_detector_flips().T


def _bits(sites):
    return sum(1 << int(i) for i in sites)


def _station(c, d):
    """Inspect actual reset, CX and readout instructions in the joint T+Y lap."""
    patch = checks(d, offset=origin(d))
    ancilla = {_wire(d, q): b for q, (b, _) in patch.items()}
    data = {_wire(d, q) for q in data_sites(d, offset=origin(d))}
    exact = compile_lap(d, "T", True, "").exact
    seed, = [int(line.split()[1]) for line in exact.splitlines() if line.startswith("RT ")]
    if seed != _wire(d, (origin(d)+1, 1)):
        raise ValueError("unexpected raw input location")
    n = d+2
    steps = [[0]*9 for _ in range(6*n)]
    readings = [{} for _ in range(n)]
    tick, count = -1, 0
    stride = 7*(d+1)
    for op in c:
        if op.name == "TICK":
            tick += 1
            if tick == len(steps):
                break
        t, layer = divmod(tick, 6)
        if op.name in ("R", "RX", "M", "MX", "CX"):
            wires = [q.value for q in op.targets_copy()]
            if op.name in ("M", "MX"):
                if layer != 5:
                    raise ValueError("unexpected early readout")
                for i, wire in enumerate(wires):
                    if wire in readings[t]:
                        raise ValueError("two measurements on one site")
                    readings[t][wire] = count+i
            if t <= d:
                row = steps[tick]
                if op.name == "CX":
                    for u, v in zip(wires[::2], wires[1::2], strict=True):
                        if u in ancilla or v in ancilla:
                            a, b = (u, v) if u in ancilla else (v, u)
                            if b not in data or (u == a) != (ancilla[a] == "X"):
                                raise ValueError("unexpected gate across station")
                            direction = (stride, stride-1, -stride, -stride-1).index(b-a)
                            row[3+direction] |= 1 << a
                else:
                    for q in wires:
                        if q not in ancilla and q not in data:
                            continue
                        if q == seed:
                            # The slab substitutes RX and Pauli annotations
                            # for the open T input of the physical drive.
                            if tick or op.name != "RX":
                                raise ValueError("unexpected seed reset")
                            k = 2
                        else:
                            k = {"RX": 0, "R": 1, "MX": 7, "M": 8}[op.name]
                        row[k] |= 1 << q
        count += op.num_measurements

    incoming, _, rows = layout(d, "T+Y")
    outputs = []
    offset = 0
    for t, row in enumerate(rows[:n]):
        port = {_wire(d, q): offset+i for i, q in enumerate(row) if q in patch}
        if len(port) != (len(row)-len(incoming) if t == 0 else len(patch)):
            raise ValueError("incomplete detector geometry")
        outputs.append(port)
        offset += len(row)
    return seed, ancilla, steps, readings, outputs


def _readout_probes(d, clean):
    """One-hot errors in two disjoint comparison windows per shot.

    Flip one stationary outcome in the first row and that check's moving
    contraction in the handoff row. The stationary readout must persist
    even when its first comparison was random and therefore disabled.
    """
    records, _, _ = _record_order(compile_lap(d, "T", True), d, True)
    incoming, _, _ = layout(d, "T+Y")
    sites = sorted(checks(d, offset=origin(d)))
    merge = step(d, width=2*d+1, offset=origin(d)-(2*d+2))
    probes = np.tile(clean, (len(sites), 1))
    for row, q in zip(probes, sites, strict=True):
        moving, = merge.contract[q]
        for index in (records[0, q], records[d+1, moving]):
            # The slab prefixes the physical measurements with MPP probes.
            row[len(incoming)+index] ^= True
    return probes


def _bench(d, shots, mapped=False):
    return f"""
module tb;
    localparam D={d}, N=28*(D+1)*(D+1), ROWS=D+2;
    logic clk=0, rst=0, ce=1, start=0, t_lap=1;
    logic [N-1:0] reports;
    wire busy, valid, handoff;
    wire [N-1:0] reset_x,reset_z,seed,check_x,cx_se,cx_sw,cx_ne,cx_nw,meas_x,meas_z,mask,hits;
    wire [N-1:0] driven = reset_x|reset_z|seed|cx_se|cx_sw|cx_ne|cx_nw|meas_x|meas_z;
    walk_wedge {"" if mapped else "#(.D(D))"} dut(.*);
    logic [N-1:0] samples[0:ROWS*{shots}-1];
    integer i,j;
    task pulse;
        begin #1; clk=1; #1; clk=0; #1; end
    endtask
    task idle;
        begin
            #1;
            if (driven!=='0) $fatal(1,"spurious drive");
            pulse();
            if ({{valid,handoff,mask,hits}}!=='0) $fatal(1,"spurious comparison");
        end
    endtask
    initial begin
        $readmemh("reports.hex",samples);
        // During power-up an unknown busy bit can index a mapped LUT.
        // Clear busy, then its dependent state before enabling the drive.
        rst=1; start=1; repeat (2) pulse(); idle(); rst=0;
        t_lap=0; idle(); t_lap=1;
        if (busy!==0) $fatal(1,"started on another lap");
        $display("X %0h",check_x);
        // Abort halfway through a window, then run consecutive launches.
        pulse(); start=0; repeat (8) pulse(); rst=1; idle(); rst=0;
        for(i=0;i<ROWS*{shots};i=i+1) begin
            for(j=0;j<6;j=j+1) begin
                start = (i%ROWS==0 && j==0) || (i%ROWS==1 && j==3);
                reports='1;
                if ((i+j)%5==0) begin ce=0; idle(); ce=1; end
                reports = j==5 ? samples[i] : '1;
                #1;
                $display("G %0h %0h %0h %0h %0h %0h %0h %0h %0h",
                         reset_x,reset_z,seed,cx_se,cx_sw,cx_ne,cx_nw,meas_x,meas_z);
                pulse();
                if (busy!==(i%ROWS!=ROWS-1 || j!=5)) $fatal(1,"bad busy");
                if (valid!==(j==5) || handoff!==(j==5 && i%ROWS==ROWS-1))
                    $fatal(1,"bad output time");
                if (j==5) $display("D %0h %0h",mask,hits);
                else if ({{mask,hits}}!=='0) $fatal(1,"stale detector");
            end
        end
        start=0; idle();
    end
endmodule
"""


def _simulate(d, words, shots, synth):
    def simulate(root, source, mapped=False):
        (root/"tb.sv").write_text(_bench(d, shots, mapped))
        run(["iverilog", "-g2012", "-s", "tb", "-o", "sim", source, "tb.sv"],
            cwd=root, check=True)
        out = run(["vvp", "sim"], cwd=root, capture_output=True, text=True)
        if out.returncode:
            raise RuntimeError(out.stdout[-1000:] + out.stderr[-1000:])
        return out.stdout

    info = {}
    with TemporaryDirectory(prefix="wedge-") as path:
        root = Path(path)
        (root/"reports.hex").write_text("".join(f"{word:x}\n" for word in words))
        trace = simulate(root, str(RTL))
        if synth:
            from .walk_automaton_synth import statistics

            yosys = which("yosys") or which("yowasp-yosys")
            if not yosys:
                raise RuntimeError("need Yosys with ABC for --synth")
            (root/"station.sv").write_bytes(RTL.read_bytes())
            script = (f"read_verilog -sv station.sv; chparam -set D {d} walk_wedge; "
                      "synth -noabc -top walk_wedge; abc -lut 6; clean; check -assert; "
                      "stat -json; ltp -noff; write_verilog -noattr mapped.v")
            log = run([yosys, "-p", script], cwd=root, text=True, stdout=PIPE, check=True)
            if simulate(root, "mapped.v", mapped=True) != trace:
                raise ValueError("mapped gate replay differs from RTL")
            info["mapped"] = dict(**statistics(log.stdout), replay_shots=shots)
    return iter(trace.splitlines()), info


def _replay(d, c, measurements, detectors, synth=False):
    seed, ancilla, steps, readings, outputs = _station(c, d)
    for t, row in enumerate(readings):
        if any(row[q] != min(row.values())+k for q, k in report_taps(d, t)):
            raise ValueError("packed tap disagrees with physical report position")
    words = [_bits(q for q, i in row.items() if shot[i])
             for shot in measurements for row in readings]
    stream, info = _simulate(d, words, len(measurements), synth)

    def read(tag):
        name, *values = next(stream).split()
        if name != tag:
            raise ValueError(f"expected {tag}, got {name}")
        return [int(x, 16) for x in values]

    if read("X") != [_bits(q for q, b in ancilla.items() if b == "X")]:
        raise ValueError("wrong CX direction mask")
    results = []
    for shot, expected in enumerate(detectors):
        hits = []
        for t, ports in enumerate(outputs):
            for j in range(6):
                if read("G") != steps[6*t+j]:
                    raise ValueError(f"wrong station drive on shot {shot}, row {t}, layer {j}")
            mask, bits = read("D")
            if mask != _bits(ports) or bits != _bits(q for q, i in ports.items() if expected[i]):
                raise ValueError(f"wrong comparisons on shot {shot}, row {t}")
            hits.extend(i for q, i in ports.items() if bits >> q & 1)
        results.append(tuple(hits))
    if next(stream, None) is not None:
        raise ValueError("unexpected extra RTL output")
    return results, dict(**info, seed_wire=seed, first_detectors=len(outputs[0]),
                         parked_checks=len(ancilla), comparisons_per_shot=sum(map(len, outputs)))


def record(d, column=1):
    """Return the RTL detector IDs for one forced top-row Z in a clean T+Y lap."""
    if not 0 <= column < d:
        raise ValueError("top column outside station")
    c = physical(d, True, "inclusive")
    reports, detectors = _forced(c, d)
    rows, _ = _replay(d, c, reports[[column]], detectors[[column]])
    if rows[0] != tuple(np.flatnonzero(detectors[column])):
        raise ValueError("fault has detectors outside the station")
    return rows[0]


def verify(d, noisy=15, *, synth=False):
    """Compare every emitted bit with the revised physical lap and its detectors."""
    _, old = _forced(physical(d, True, "row"), d)
    if old.any():
        raise ValueError("legacy counterexample no longer silent")
    c = physical(d, True, "inclusive")
    forced, expected = _forced(c, d)
    probes = _readout_probes(d, forced[-1])
    reports = np.vstack([forced, probes, c.compile_sampler(seed=944).sample(noisy)])
    detectors = c.compile_m2d_converter().convert(measurements=reports, append_observables=False)
    if not np.array_equal(detectors[:d+1], expected):
        raise ValueError("physical records disagree with Stim flip signatures")
    rows, info = _replay(d, c, reports, detectors, synth)
    if rows[0] or rows[d] or any(len(r) != 1 for r in rows[1:d]):
        raise ValueError("wrong phase-fault visibility")
    if any(tuple(np.flatnonzero(expected[i])) != rows[i] for i in range(d+1)):
        raise ValueError("missed a full-lap detector")
    probe_hits = [len(r) for r in rows[d+1:d+1+len(probes)]]
    if set(probe_hits) != {2, 3} or probe_hits.count(3) != info["first_detectors"]:
        raise ValueError("lost first reports or handoff comparisons")
    return dict(d=d, template="T+Y", **info, shots=len(rows), noisy_shots=noisy,
                readout_probe_shots=len(probes), readout_probe_hits=sum(probe_hits),
                stationary_rounds=d+1, moving_handoff=d+1,
                phase_packet=512, legacy_silent_columns=list(range(d)),
                revised_top_z_ids=rows[:d],
                noisy_station_hits=sum(map(len, rows[d+1+len(probes):])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, nargs="+", default=[3, 5, 7])
    parser.add_argument("--synth", action="store_true", help="also map and replay with Yosys/ABC")
    args = parser.parse_args()
    print(json.dumps([verify(d, synth=args.synth) for d in args.d], indent=2))
