"""Replay sparse and crowded synthetic comparison rows through decoder RTL.

    python -m php.walk_reconsider_stress build/walk-rtl/reconsider7

Input rows use each actual template's comparison width. This diagnostic
tests decoder logic and capacity guards. It does not sample quantum faults.
Only the stimulus is supplied to RTL, then observations are compared with
the native delayed-decision stream after the simulation.
"""

import argparse
import json
import subprocess
from bisect import bisect_right
from collections import Counter
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

import numpy as np

from .walk_dual import MASK, WIDTH
from .walk_dual_rtl import _keys, _number
from .walk_dual_stress import _program
from .walk_reconsider import Reconsider

ROOT = Path(__file__).resolve().parents[1]
SEED = 19032
CAP = 64

BENCH = r"""
module stress;
    localparam integer D=@D@, K=12*(D*D-1), N=512*(D+1);
    logic fast=0, rst=0, start=0;
    logic [5:0] op, following;
    logic [7:0] row;
    logic [K-1:0] hits;
    wire busy, valid, failed;
    wire [13:0] correction;
    walk_reconsider #(.CAP(64)) dut(.*);
    integer fd, reset_first, i, clocks, solves, rc;
    task tick;
        begin #1 fast=1; #1 fast=0; #1; end
    endtask
    initial begin
        fd=$fopen("@STIMULUS@","r");
        for(i=0; i<@COUNT@; i=i+1) begin
            rc=$fscanf(fd,"%d %d %d %d %h",reset_first,op,following,row,hits);
            if(rc!=5) $fatal(1,"unexpected end at %0d",i);
            if(reset_first) begin
                rst=1; tick(); rst=0;
                if(busy!==0 || failed!==0 || valid!==0) $fatal(1,"reset");
            end
            start=1; tick(); start=0;
            if(busy!==1) $fatal(1,"request %0d",i);
            clocks=1; solves=0;
            while(busy===1 && clocks<100000) begin
                if(dut.exact_done) solves=solves+1;
                tick(); clocks=clocks+1;
            end
            if(busy!==0) $fatal(1,"timeout %0d",i);
            // The low 512-bit lane is the expired row, discarded by
            // the next shift. All other lanes are live decoder state.
            $display("row %0d %0d %0d %h %h %h %d %d %d",i,failed,valid,
                     correction,dut.packet,dut.occupied[N-1:512],dut.n,solves,clocks);
            if(failed) begin
                repeat(3) tick();
                if(failed!==1 || valid!==0) $fatal(1,"failure not held");
            end
        end
        $finish;
    end
endmodule
"""


def _pattern(rng, dense, t, count, d, w):
    # One full 64-vertex component budget between two quiet guards each lap.
    if abs(t - w // 2) <= d:
        if t == w // 2:
            return list(range(min(count, CAP)))
        return []
    if dense:
        # Exercise many competing links, truncations and large groups.
        # At most eight live rows of at most eight detections each.
        n = min(count, rng.randint(4, 8))
        if count >= 18 and rng.random() < 0.65:
            return rng.sample(range(18), n)
    else:
        n = min(count, rng.choice([0, 0, 0, 0, 1, 1, 2, 3, 4]))
    return rng.sample(range(count), n)


def _occupied(buffer, cuts, t, d):
    value = 0
    for hit in buffer.tolist():
        r = bisect_right(cuts, hit) - 1
        lane = r - t + d - 1
        if not 0 <= lane < d:
            raise ValueError("native hit survived too long")
        value |= 1 << (512 * lane + hit - cuts[r])
    return value


def _cut_probe(table, cuts):
    """Find an actual crossing path that charges the successor packet."""
    arcs = np.empty((table.links, 5), np.int32)
    ntags = table.fn.arcs(table.ptr, arcs.ctypes.data)
    labels = np.empty((ntags, 5), np.uint64)
    boundary = np.empty(table.size, np.int32)
    table.fn.masks(table.ptr, labels.ctypes.data, boundary.ctypes.data)
    src, dst = arcs[:, :2].T
    crossings = arcs[(src < table.n) & (dst >= table.n) & (dst < table.end)]
    for a, b, _, _, tag in crossings.tolist():
        if int(labels[tag, 0]) >> WIDTH:
            rows = {}
            for v in (a, b):
                t = bisect_right(cuts, v) - 1
                rows[t] = [v - cuts[t]]
            return rows
    return None


def _cases(d, stats):
    rng = Random(SEED)
    w = 7 * (2 * d + 2)
    seen = set()
    tables = {}
    for dense, program in enumerate(_program()):
        mode = "dense" if dense else "sparse"
        stat = stats[mode]
        engine = Reconsider(d, 0.001, 0.0001, 0, six=True, weighted="bounded")
        engine.decoders = tables
        line = engine.stream()
        line.issue(program[0][0])
        correction = 0
        for lap, (key, nxt) in enumerate(program):
            seen.add((key, nxt))
            probe = None
            if line.key != key:
                raise ValueError("bad program")
            for t in range(line.t, w + d):
                if t == w // 2 - 6 and line.following is ...:
                    line.issue(nxt)
                cuts = line.g.cuts.tolist()
                length = cuts[t + 1] - cuts[t]
                hits = _pattern(rng, dense, t, length, d, w)
                if t == w - 2 * d and key[0] in ("SWAP3", "WAIT"):
                    probe = _cut_probe(line.g, cuts)
                    stat["isolated_cut_probes"] += int(probe is not None)
                if probe is not None:
                    hits = probe.get(t, [])
                bits = np.zeros(length, np.uint8)
                bits[hits] = 1
                line.push(bits)
                active = _number(key if t < w else nxt)
                following = _number(nxt) if w // 2 - 6 <= t < w else 63
                stimulus = (
                    int(lap == 0 and t == 0),
                    active,
                    following,
                    t % w,
                    sum(1 << i for i in hits),
                )
                valid = int(t == w + d - 1)
                occupied = _occupied(line.buffer, cuts, t, d)
                packet = int(line.banks[0])
                stat["rows"] += 1
                stat["hits"] += len(hits)
                stat["high_bank_nonzero_rows"] += int(bool(packet >> WIDTH))
                if valid:
                    correction = packet & MASK
                    packet >>= WIDTH
                    if probe is not None and (line.buffer.size or not packet):
                        raise ValueError("isolated cut probe missed")
                    stat["rotations"] += 1
                    stat["hits_across_rotations"] += len(line.buffer)
                    if nxt is None:
                        # REJECT's d empty rows were clocked individually above.
                        if occupied or packet:
                            raise ValueError("nonempty rejection")
                    elif line.retire(key) != correction:
                        raise ValueError("native packet shift")
                yield mode, stimulus, (0, valid, correction, packet, occupied)
        stat["native_port_truncations"] = int(engine.service[1])
        stat["pairs_across_laps"] = int(engine.service[15])
    if seen != set(_keys()):
        raise ValueError("missing transition")
    stats["joins"] = len(seen)
    # Overrun first the expiring set, then the closure of a legal
    # 64-hit expiring set by adding one younger occupied neighbor.
    # INIT's second row has space for the burst at both d=5 and d=7.
    for mode, roots in (("overflow_roots", CAP + 1), ("overflow_neighborhood", CAP)):
        for t in range(d + 2):
            hits = ((1 << roots) - 1) if t == 1 else int(t == 2 and roots == CAP)
            yield mode, (int(t == 0), 14, 63, t, hits), (int(t == d + 1), 0, 0, 0, None)


def _compare(observed, expected, stats):
    for i, (text, (mode, stimulus, want)) in enumerate(zip(observed, expected, strict=True)):
        tag, index, failed, valid, corr, banks, live, size, solves, clocks = text.split()
        if tag != "row" or int(index) != i:
            raise ValueError("unexpected RTL transcript")
        actual = (int(failed), int(valid), int(corr, 16), int(banks, 16), int(live, 16))
        for name, x, y in zip(
            ("failed", "valid", "correction", "banks", "live"), actual, want, strict=True
        ):
            if y is not None and x != y:
                raise ValueError((i, mode, stimulus, name, hex(x), hex(y)))
        stat = stats[mode]
        stat["max_closure"] = max(stat["max_closure"], int(size))
        stat["peak_cycles"] = max(stat["peak_cycles"], int(clocks))
        stat["six_solver_calls"] += int(solves)
        stat["capacity_faults"] += int(failed)


def verify(target):
    target = Path(target).resolve()
    d = json.loads((target / "rom.json").read_text())["d"]
    stats = {
        name: Counter() for name in ("dense", "sparse", "overflow_roots", "overflow_neighborhood")
    }
    expected = list(_cases(d, stats))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        stimulus = root / "stimulus.txt"
        with stimulus.open("w") as file:
            for _, (reset, op, following, row, hits), _ in expected:
                print(reset, op, following, row, f"{hits:x}", file=file)
        bench = BENCH.replace("@D@", str(d)).replace("@COUNT@", str(len(expected)))
        (root / "bench.sv").write_text(bench.replace("@STIMULUS@", str(stimulus)))
        sim = root / "sim"
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "stress",
                "-o",
                str(sim),
                "decoder.sv",
                str(ROOT / "rtl/walk_six.sv"),
                str(root / "bench.sv"),
            ],
            cwd=target,
            check=True,
        )
        proc = subprocess.run(
            ["vvp", str(sim)], cwd=target, capture_output=True, text=True, timeout=600
        )
        if proc.returncode:
            raise RuntimeError(proc.stdout[-1000:] + proc.stderr[-1000:])
        _compare((s for s in proc.stdout.splitlines() if "$finish" not in s), expected, stats)
    return dict(
        d=d,
        seed=SEED,
        scope="Synthetic comparison rows. Verify live occupancy, both banks, validity and held correction against the native decoder after every service. Two separate overload tests check sticky capacity failure.",
        **stats,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    print(json.dumps(verify(parser.parse_args().target), indent=2))
