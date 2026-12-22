"""Physical pins, gate plans and fail-closed timing for a two-panel forward port."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_aperture import LENGTHS, rendezvous, seam_cycle
from php.walk_lake_flyby_gates import ALL, PORT, Request, check, expected, read_selected

ROOT = Path(__file__).resolve().parents[1]
HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))


def bits(*i):
    return sum(1 << j for j in i)


def requests(d, lengths):
    p = 2 * (d + 1)
    for t in range(7 * p, 9 * p):
        # Ordinary moving XX and horizontal wrap while other sites read or reset.
        yield Request(
            t, zz=bits(3, 13, 17, 24), xx=bits(1, 19), px=1, pz=bits(9),
            mx=bits(20), mz=bits(23), opening=t % 3 == 0, split=t % 3 == 1,
        )
    join = rendezvous(0, p, lengths)
    for t in range(join - 1, join + p + 1):
        yield Request(t, xx=PORT if join <= t < join + p else 0,
                      opening=t == join, split=t == join + p - 1)

    # Every installed appliance, including a stationary D0 MY spanning
    # the virtual D6 -> D0 cut. Exercise two distinct physical offsets.
    for kind, slot in ((0, 5), (1, 5), (1, 19), (0, 18), (1, 18),
                       (1, 25), (2, 18), (2, 14)):
        n = p // 2 if kind == 0 else p
        neighbour = (slot // 7) * 7 + (slot + (-1 if kind == 2 else 1)) % 7
        for cut in (6 * p + p - 2, 13 * p):
            for tick in range(n):
                t = cut + tick - (n if kind != 2 else 0)
                yield Request(t, live=ALL ^ bits(slot, neighbour),
                              appliance=(kind, slot, cut, tick))


def vectors(d, nf, nd):
    """Poison all spare columns. Check both sheets and a stale reader face."""
    rng = Random(22)
    p = d + 1
    pitch = 2 * p
    m, v = (2 * nf + 2 * nd) * p * p, 28 * p * p
    join = rendezvous(0, pitch, (nf, nd))

    def expected(data, t, half=0):
        packed = 0
        for row, length in enumerate((nf, nf, nd, nd)):
            start = (0, nf, 2 * nf, 2 * nf + nd)[row]
            for slot in range(7):
                logical = length + slot - 7 if row == 1 and slot >= 5 else slot
                for x in range(p):
                    u = x + (t + half) // 2
                    col = start * p + (logical * p + u) % (length * p)
                    virtual = row * 7 * p + (slot * p + u) % (7 * p)
                    packed |= (data >> (col * p) & ((1 << p) - 1)) << (virtual * p)
        return packed

    cut = None
    for t in range(join - pitch, join + 2 * pitch):
        bank, phase = divmod(t % (7 * pitch), pitch)
        position = (t % (nf * pitch)) | ((t % (nd * pitch)) << 16)
        old, new, late = (rng.getrandbits(m) for _ in range(3))
        incoming = expected(old, t)
        outgoing = expected(new, t, 1)
        # One reader reports after a whole pitch, the next immediately.
        ready = join - 2 <= t <= join + pitch + 1
        valid = t in (join + pitch, join + pitch + 1)
        if ready and cut is None:
            cut = t
        face = expected(late, cut) if valid else 0
        if valid:
            cut = None
        word = 0
        for value, width in (
            (ready, 1), (valid, 1), (position, 32),
            (bank, 3), (phase, (pitch - 1).bit_length()), (old | new << m, 2 * m),
            (late, m), (incoming | outgoing << v, 2 * v), (face, v),
        ):
            word = (word << width) | value
        yield word


BENCH = """
module bench #(parameter integer D=7,NF=8,ND=9,ROWS=1);
    localparam integer B=(D+1)*(D+1), V=28*B, M=(2*NF+2*ND)*B, G=$clog2(2*D+2);
    reg clk=0,rst=1,source_ready,source_valid;
    reg [31:0] position;
    reg [2:0] bank;
    reg [G-1:0] phase;
    reg [2*M-1:0] physical;
    reg [M-1:0] late;
    wire [2*V-1:0] mapped;
    wire [V-1:0] face;
    reg [2*V-1:0] expected;
    reg [V-1:0] expected_face;
    reg [2+32+3+G+3*M+3*V-1:0] vectors [0:ROWS-1];
    integer k;
    walk_lake_flyby_pins #(.D(D),.NF(NF),.ND(ND)) dut(.*);
    initial begin
        $readmemh("vectors", vectors);
        #1 clk=1; #1 clk=0; rst=0;
        for(k=0;k<ROWS;k=k+1) begin
            {source_ready,source_valid,position,bank,phase,
             physical,late,expected,expected_face}=vectors[k];
            #1;
            if(mapped[0+:V]!==expected[0+:V]) $fatal(1,"bad contraction at %0d",k);
            if(mapped[V+:V]!==expected[V+:V]) $fatal(1,"bad expansion at %0d",k);
            if(face!==expected_face) $fatal(1,"bad delayed face at %0d",k);
            clk=1; #1 clk=0;
        end
    end
endmodule
"""


@unittest.skipUnless(which("iverilog") and which("vvp"), "Icarus")
class FlybyPhysicalTests(unittest.TestCase):
    def test_protected_contact(self):
        top = "walk_lake_flyby_emitter_tb"
        with TemporaryDirectory() as tmp:
            modules = ["flyby", "motion", "seam", "emitter", "control_vote"]
            if HAVE:
                from php.walk_lake_station_gates import write_rom

                write_rom(Path(tmp) / "walk_lake_station.hex", 7)
                modules.extend(("gate_grid", "station_gates", "flyby_grid"))
            subprocess.run([
                "iverilog", "-g2012", "-Wall", "-DWALK_LAKE_FLYBY",
                *([] if HAVE else ["-DWALK_LAKE_DESCRIPTOR_ONLY"]), "-s", top, "-o", "sim",
                *(ROOT / f"rtl/walk_lake_{k}.sv" for k in modules),
                ROOT / f"tests/{top}.sv",
            ], cwd=tmp, check=True)
            sim = subprocess.run(["vvp", "sim"], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(sim.returncode, 0, sim.stdout[-300:] + sim.stderr)
            if HAVE:
                a = rendezvous(0, 16)
                live = bits(12, 14, 15, 16, 17, 18, 19)
                for t, row in zip(range(a - 1, a + 17), sim.stdout.splitlines(), strict=True):
                    req = Request(t, live=live, xx=PORT if a <= t < a + 16 else 0,
                                  opening=t == a, split=t == a + 15)
                    diff = int(row, 16) ^ expected(7, LENGTHS, req)
                    self.assertFalse(diff, f"incorrect physical plan at {t}")

    def test_pin_projection(self):
        for d, nf, nd in ((3, 7, 7), (7, 8, 9), (9, 11, 8)):
            with self.subTest(d=d, nf=nf, nd=nd), TemporaryDirectory() as tmp:
                words = list(vectors(d, nf, nd))
                Path(tmp, "vectors").write_text("".join(f"{w:x}\n" for w in words))
                Path(tmp, "bench.sv").write_text(BENCH)
                params = dict(D=d, NF=nf, ND=nd, ROWS=len(words))
                subprocess.run(
                    ["iverilog", "-g2012", "-s", "bench", "-o", "sim",
                     *(f"-Pbench.{k}={v}" for k, v in params.items()),
                     ROOT / "rtl/walk_lake_flyby_pins.sv", "bench.sv"],
                    cwd=tmp, check=True,
                )
                subprocess.run(["vvp", "sim"], cwd=tmp, check=True)

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_all_six_gate_layers(self):
        for d, lengths in ((3, (7, 7)), (5, (8, 9)), (7, LENGTHS)):
            p = 2 * d + 2
            with self.subTest(d=d, lengths=lengths):
                samples = [(r.descriptor(p, lengths), r) for r in requests(d, lengths)]
                links = {}
                self.assertGreater(check(d, lengths, samples, links=links), 0)
                self.assertEqual(len(links), p)
                edges = [sorted(set().union(*layers)) for _, _, layers in links.values()]
                self.assertEqual(set().union(*edges), set(range(1, 4 * d + 1)))
                if d == 7:
                    self.assertEqual(edges, [row[1] for row in seam_cycle()[:p]])


class FlybyLogTests(unittest.TestCase):
    def test_interpolation_and_corruption(self):
        reqs = {t: Request(t) for t in (5, 9, 16, 23, 24)}
        log = "".join(
            f"{t} 8 fffffff 0 0 0 0 0 0 0 0 0 0 0 0 {t*0x10001:08x} 0\n"
            for t in range(0, 32, 8)
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "gate.log"

            def read(data):
                path.write_text(data)
                return list(read_selected(path, reqs, 8, LENGTHS, 32))

            self.assertEqual(len(read(log)), 5)
            for old, new in (("0 0\n", "0 1\n"), ("00100010", "00100011"),
                             ("ffffff", "fffffa"), ("24 8", "24 4")):
                with self.subTest(old=old), self.assertRaises(ValueError):
                    read(log.replace(old, new))
