"""Concurrent Y consumption and routing, including bit-accurate local controls."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_bus import decode, deliver, enables, opcode, receive
    from php.walk_drive import Window
    from php.walk_factory import run
    from php.walk_program import DOCK, SLOTS, parallel, sequence, windows, wiring
    from php.walk_route import MACROS
    from php.walk_syndrome import audit
    from tests.test_walk_frame import verify

RTL = Path(__file__).resolve().parents[1] / "rtl"
IVERILOG, VVP = which("iverilog"), which("vvp")


def _controls(d, template):
    """Expand expected physical drive requests at each of the d comparison clocks."""
    step = 0
    op = opcode(template)
    for w in windows(d, template):
        n = w.rounds or d
        vertical = sum(1 << i for i, j in w.joins if j - i == SLOTS)
        horizontal = sum(1 << i for i, j in w.joins if j - i == 1)
        for k in range(n):
            flags = enables(op, step, d)

            def mask(ports, axis):
                return sum(1 << i for i, b in ports.items() if b == axis)

            yield (
                op,
                step,
                1,
                *flags,
                int(DOCK in w.load and k == 0),
                vertical,
                horizontal,
                mask(w.prep, "X") if k == 0 else 0,
                mask(w.prep, "Z") if k == 0 else 0,
                mask(w.read, "X") if k == n - 1 else 0,
                mask(w.read, "Z") if k == n - 1 else 0,
            )
            step += 1


BENCH = """
module controls;
    localparam integer D = `DVAL;
    localparam integer W = 14*(D+1);
    logic [5:0] active;
    logic [$clog2(W)-1:0] step;
    wire valid, route_active, consume_dock, dock_zz, load_y;
    wire [6:0] xx;
    wire [13:0] zz, prep_x, prep_z, read_x, read_z;
    walk_route_controls #(.D(D)) local_drive(.*);
    integer i,j;
    initial begin
        for(i=0; i<64; i=i+1)
            for(j=0; j<W; j=j+1) begin
                active=i;
                step=j;
                #1;
                $display("%0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d %0d",
                    active, step, valid, route_active, consume_dock, dock_zz, load_y,
                    xx, zz, prep_x, prep_z, read_x, read_z);
            end
    end
endmodule
"""


@unittest.skipUnless(HAVE, "needs walking dependencies")
class OverlapTests(unittest.TestCase):
    def test_independent_control_fields(self):
        for variant, macro in enumerate(("ROUTE", "NARROW")):
            for fields, label in [(0, ""), (4, "DUMP+"), (6, "S+")]:
                word = 24 | fields | variant
                self.assertEqual(decode(word), label + macro)
                self.assertEqual(opcode(label + macro), word)
                parent, depth = wiring(7)
                self.assertEqual(len(deliver(word, parent, depth, 112)), 1792)
                self.assertEqual(enables(word, 0, 7), (1, int(bool(fields)), int(fields == 6)))
                self.assertEqual(enables(word, 7, 7), (1, 0, 0))
                self.assertEqual(enables(word, 49, 7), (0, 0, 0))
            with self.assertRaises(ValueError):
                decode(26 | variant)
        with self.assertRaises(ValueError):
            parallel(Window(((3, 4),)), Window(((4, 5),)))
        with self.assertRaises(ValueError):
            parallel(Window(prep={4: "X"}), Window(read={4: "Z"}))
        with self.assertRaises(ValueError):
            opcode("FIX+NARROW")

    def test_coissue_only_interior(self):
        for macro in MACROS:
            for slack in range(3):
                laps = list(sequence(macro=macro, slack=slack, overlap=True))
                self.assertEqual(laps, list(receive({0: 1}, slack, 112, macro=macro, overlap=True)))
                self.assertEqual(len(laps), 34 + 16 * slack)
                names = [s.name for s in laps]
                self.assertEqual(names[:3], ["INIT", macro, "T"])
                self.assertEqual(names.count("FIX+" + macro), 14)
                self.assertEqual(names.count("FIX"), 1)
                self.assertEqual(
                    names[-(slack + 3) :], ["FIX", "CHECK"] + ["WAIT"] * slack + ["EXIT"]
                )
        with self.assertRaises(ValueError):
            list(sequence(overlap=True))

    @unittest.skipUnless(IVERILOG and VVP, "needs Icarus")
    def test_controls(self):
        # Every output bit on every round of every possible six-bit word.
        # Other lap families must leave these particular lines inactive.
        for d in (3, 5, 7):
            with TemporaryDirectory() as tmp:
                Path(tmp, "bench.sv").write_text(BENCH)
                subprocess.run(
                    [
                        IVERILOG,
                        "-g2012",
                        "-o",
                        "sim",
                        f"-DDVAL={d}",
                        str(RTL / "walk_route_controls.sv"),
                        "bench.sv",
                    ],
                    cwd=tmp,
                    check=True,
                )
                run = subprocess.run(
                    [VVP, "sim"], cwd=tmp, check=True, capture_output=True, text=True
                )
            actual = iter(run.stdout.splitlines())
            for word in range(64):
                if word in (16, 17, 24, 25, 28, 29, 30, 31):
                    expected = _controls(d, decode(word))
                else:
                    expected = ((word, i, *(0,) * 11) for i in range(14 * (d + 1)))
                for row in expected:
                    self.assertEqual(tuple(map(int, next(actual).split())), row)
            self.assertIsNone(next(actual, None))

    @unittest.skipUnless(IVERILOG and VVP, "needs Icarus")
    def test_controller_from_physical_measurements(self):
        for macro in MACROS:
            for overlap, faults in ((True, 0), (True, 1), (False, 0)):
                shot = run(
                    3, macro=macro, overlap=overlap, save_records=True, verify=True, faults=faults
                )
                self.assertEqual(len(shot["trace"]), 50 if overlap else 64)
                self.assertEqual(shot["accepted"], not faults)
                self.assertEqual(shot["phase"], None if faults else 1)
                self.assertEqual(shot["samples"], {0: 1})
                self.assertFalse(audit(shot)["events"])
                self.assertGreater(verify(shot), shot["rounds"])
