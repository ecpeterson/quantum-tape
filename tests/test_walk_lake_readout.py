"""Check the two raw report panels against the walking Clifford flows."""

import subprocess
import unittest
from functools import lru_cache
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_circuit import checks, data_sites, step

RTL = Path(__file__).resolve().parents[1] / "rtl/walk_lake_readout.sv"


@lru_cache(maxsize=64)
def stencil(d, phase, axis, split, read):
    """Derive the actual supports, including the last-layer reads in walk_tile."""
    h = 2 * d + 1 if axis == 1 else d
    w = 2 * d + 1 if axis == 0 else d
    circuit = step(h, phase, width=w)
    expand = circuit.expand
    extra = set()
    out = phase + 1
    if split:
        # Compare each surviving check on the joint to its counterpart
        # on the residual squares. The data lost in the split is measured.
        dx, dy = (2 * d + 2, 0) if axis == 0 else (0, 2 * d + 2)

        def peer(q):
            return q[0] + dx, q[1] + dy

        data = data_sites(d, out)
        extra = data_sites(h, out, width=w) - data - set(map(peer, data))
        assert len(extra) == d
        joint = checks(h, out, width=w)
        squares = {q: s for q, (_, s) in checks(d, out).items()}
        squares.update({peer(q): set(map(peer, s)) for q, s in squares.items()})
        expand = {
            q: expand[q] ^ (joint[q][1] - support) for q, support in squares.items()
        }
    if read is not None:
        extra = data_sites(d, out)
        expand = {
            q: expand[q] ^ support
            for q, (basis, support) in checks(d, out).items()
            if basis == "ZX"[read]
        }
    assert extra.isdisjoint(circuit.measure)
    return set(circuit.measure), extra, circuit.contract, expand


def vectors(d):
    rng = Random(924 + d)
    p = d + 1
    m = 28 * p**2
    # Include F6–F0, D6–D0, two vertical seams, and W5–D5. The eight
    # simultaneous operations populate even the highest instruction bits.
    joints = (
        (6, 0, 0),
        (20, 14, 0),
        (12, 19, 1),
        (1, 8, 1),
        (9, 10, 0),
        (17, 24, 1),
        (21, 22, 0),
        (4, 5, 0),
    )
    prep = ((0, 0, 0), (6, 0, 1), (12, 0, 2), (19, 0, 3))
    reads = ((0, 0, 0), (6, 0, 1), (12, 0, 1), (19, 0, 0), (21, 0, 1), (27, 0, 0))

    def row(t, remaining, kind, ops, pattern="random", walk=True):
        phase = t % 2
        pairs = ops if walk and kind == 1 and remaining > 328 else ()
        axes = {a: s for a, _, s in pairs}
        peers = {b for _, b, _ in pairs}
        retiring = {a: s for a, _, s in ops} if walk and kind == 2 else {}
        occupied = set()
        reports = expected = 0
        for slot in range(28):
            if slot in peers or (slot in retiring and remaining < 329):
                continue
            axis = axes.get(slot)
            split = axis is not None and remaining == 329
            read = retiring.get(slot) if remaining == 329 else None
            departing, extra, contract, expand = stencil(d, phase, axis, split, read)
            r, c = divmod(slot, 7)

            def pin(q, r=r, c=c):
                x = (q[0] + t - phase + 2 * p * c) % (14 * p)
                y = q[1] + 2 * p * r
                assert x % 2 == y % 2
                col, i = divmod(x // 2, p)
                band, j = divmod(y // 2, p)
                return ((7 * band + col) * p + i) * p + j

            measured = set()
            for q in sorted(departing | extra):
                upper = q[0] % 2 != phase
                k = pin(q) + m * upper
                assert k not in occupied and 0 <= k < 2 * m
                occupied.add(k)
                if pattern == "extra":
                    bit = q in extra and rng.getrandbits(1)
                elif pattern in ("upper", "lower"):
                    bit = upper == (pattern == "upper") and rng.getrandbits(1)
                elif pattern == "all":
                    bit = True
                else:
                    bit = rng.getrandbits(1)
                if bit:
                    measured.add(q)
                    reports |= 1 << k
            for offset, mapping in ((0, contract), (m, expand)):
                for q, support in mapping.items():
                    if len(measured & support) % 2:
                        expected |= 1 << (offset + pin(q))

        word = sum(
            (a | (b << 5) | (s << 10)) << (12 * i) for i, (a, b, s) in enumerate(ops)
        )
        packed = 0
        for value, width in (
            (int(walk), 1),
            (t, 32),
            (remaining, 10),
            (kind, 2),
            (len(ops), 4),
            (word, 96),
            (reports, 2 * m),
            (expected, 2 * m),
        ):
            assert 0 <= value < 1 << width
            packed = (packed << width) | value
        return packed

    # Every alignment of the old and new footprints relative to a
    # physical panel. Wrap through the last column on both gaits.
    for t in range(12 * p, 14 * p + 2):
        yield row(t, 656 - (t - 12 * p), 1, joints)
    for t in (0, 1, 14 * p - 2, 14 * p - 1):
        yield row(t, 328, 0, prep)
        yield row(t, 327, 0, prep, "all")
        yield row(t, 330, 2, reads)
        yield row(t, 328, 2, reads)
        yield row(t, 328, 1, joints)
        for kind, ops in ((1, joints), (2, reads)):
            for pattern in ("random", "extra", "lower", "upper", "all"):
                yield row(t, 329, kind, ops, pattern)
            yield row(t, 329, kind, ops, walk=False)


BENCH = """
module bench #(parameter integer D=7, ROWS=1, P=D+1, M=28*P*P);
    reg walk;
    reg [31:0] now;
    reg [9:0] remaining;
    reg [1:0] kind;
    reg [3:0] count;
    reg [95:0] ops;
    reg [2*M-1:0] reports, expected;
    wire [2*M-1:0] pins;
    walk_lake_readout #(.D(D)) dut(.*);

    reg [1+32+10+2+4+96+4*M-1:0] rows [0:ROWS-1];
    integer k,i;
    initial begin
        $readmemh("vectors", rows);
        for(k=0;k<ROWS;k=k+1) begin
            {walk,now,remaining,kind,count,ops,reports,expected}=rows[k];
            #1;
            if(pins!==expected) for(i=0;i<2*M;i=i+1) if(pins[i]!==expected[i])
                $fatal(1,"row %0d t=%0d walk=%0d kind=%0d rem=%0d plane=%0d panel=%0d (%0d,%0d) got=%b want=%b",
                       k,now,walk,kind,remaining,i/M,(i%M)/(P*P),(i/P)%P,i%P,pins[i],expected[i]);
        end
        $display("checked %0d raw rows",ROWS);
        $finish;
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class ReadoutTests(unittest.TestCase):
    def test_raw_reports(self):
        for d in (7, 9, 17):
            with self.subTest(d=d), TemporaryDirectory() as tmp:
                rows = list(vectors(d))
                Path(tmp, "vectors").write_text("".join(f"{x:x}\n" for x in rows))
                Path(tmp, "bench.sv").write_text(BENCH)
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-s",
                        "bench",
                        f"-Pbench.D={d}",
                        f"-Pbench.ROWS={len(rows)}",
                        "-o",
                        "sim",
                        RTL,
                        "bench.sv",
                    ],
                    cwd=tmp,
                    check=True,
                )
                run = subprocess.run(
                    ["vvp", "sim"], cwd=tmp, check=False, capture_output=True, text=True
                )
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                self.assertIn(f"checked {len(rows)} raw rows", run.stdout)
