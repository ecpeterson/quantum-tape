"""Exercise signed block retirement independently of the scheduler and decoder."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory
from types import SimpleNamespace

RTL = Path(__file__).resolve().parents[1] / "rtl/walk_lake_frames.sv"
HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_factory_theory import signature
    from php.walk_lake_evolution import Evolution
    from php.walk_lake_machine import carry_gate
    from php.walk_lake_program import ROUTES


BENCH = """
module bench;
    reg clk = 0, rst, advance, early, inverse;
    wire cultivated = 0;
    reg [5:0] block_index;
    reg [4:0] route;
    reg [13:0] factory_packet;
    reg [10:0] data_packet;
    reg [3:0] raw;
    wire [3:0] correction, value, checks;
    wire head, dock, prefetched;
    wire [9:0] data_frame, known_frame, outframe;
    wire [13:0] prepared;
    walk_lake_frames dut(.*);
    integer f;
    initial begin
        f = $fopen("vectors", "r");
        while ($fscanf(f, "%h %h %h %h %h %h %h %h %h", rst, advance, block_index,
                       route, factory_packet, data_packet, raw, early, inverse) == 9) begin
            #1;
            $write("%h %h ", correction, value);
            clk = 1;
            #1;
            $display("%h %h %h %h %h %h %h %h", head, checks, dock, data_frame,
                     known_frame, outframe, prepared, prefetched);
            clk = 0;
        end
    end
endmodule
"""


def reset():
    return (1, 0, 0, 0, 0, 0, 0, 0, 0), (0,) * 10


def basis_vectors():
    for route, gate in enumerate(ROUTES):
        for i in range(10):
            yield reset()
            p = 1 << i
            q = carry_gate(gate, p) if gate else p
            yield (0, 1, 0, 0, 0, p, 0, 0, 0), (0, 0, 0, 0, 0, p, 0, p, 0, 0)
            yield (0, 1, 1, route, 0, 0, 0, 0, 0), (0, 0, 0, 0, 0, q, 0, q, 0, 0)


def sequence_vectors(*, packed=False):
    rng = Random(43750)
    bits = rng.getrandbits
    evolution = Evolution()
    prepared = None

    def expected(correction=0, value=0):
        data, known = evolution.frames[1], evolution.known
        return (
            correction,
            value,
            head,
            checks,
            dock,
            data,
            known,
            data ^ known,
            prepared or 0,
            int(prepared is not None),
        )

    yield reset()
    for request in range(16):
        for retry in range(request % 3, -1, -1):
            # Choose the outcomes first, then derive raw observations using
            # the full-batch signature, independent of RTL register updates.
            packets = [bits(14) for _ in range(34)]
            folded = packets.copy()
            if prepared is not None:
                folded[:2] = [0, prepared ^ packets[0] ^ packets[1]]
                prepared = None
            elif packed:
                # The cold preparation ends at the omitted route output.
                # INIT discards X on the five X+ stabilizers. Its Z signs
                # are already in the coordinates of the following HOLD.
                folded[:2] = [0, (packets[0] & 0x3E0) ^ packets[1]]
            branches = bits(15)
            sig = signature(folded + [0], branches)
            syndrome = request if retry else 0
            port = bits(2) if not syndrome else 0
            head = checks = dock = 0
            for block, f in enumerate(packets + [port]):
                raw = correction = value = 0
                if block in range(2, 31, 2):
                    j = block // 2 - 1
                    head = value = branches >> j & 1
                    correction = sig.selector >> j & 1
                    raw = value ^ correction
                elif block == 33:
                    checks = value = syndrome
                    correction = sig.z >> 1
                    raw = value ^ correction
                route, data = rng.randrange(len(ROUTES)), bits(10)
                evolution.route(ROUTES[route], (0, data))
                yield (
                    (0, 1, block, route, f, data, raw, 0, 0),
                    expected(correction, value),
                )

        # Select each combination of inverse and dock, then change the
        # inputs during the suffix. Only the early edge can choose the S.
        inverse, dock = request >> 1 & 1, request & 1
        zz = bits(1)
        correction = sig.x0 ^ (port & 1) ^ (evolution.frames[1] >> 4 & 1) ^ zz
        raw = dock ^ inverse ^ correction
        yield (0, 0, 35, 0, 0, zz << 10, raw, 1, inverse), expected(correction, dock)
        yield (0, 0, 35, 0, bits(14), bits(11), raw ^ 1, 0, inverse ^ 1), expected()
        prepared, data = bits(14), bits(10) | (zz << 10)
        resource = SimpleNamespace(amplitudes=(1, 1), x=0, z=sig.z & 1)
        evolution.dock(
            resource, raw, dock, inverse, (0, resource.z), (0, port), (0, data)
        )
        yield (0, 1, 35, 0, prepared, data, 0, 0, inverse ^ 1), expected()
        for k in range(request % 7):
            route, f, data = rng.randrange(1, len(ROUTES)), bits(14), bits(10)
            prepared ^= f
            evolution.route(ROUTES[route], (0, data))
            yield (0, 1, 36 + k, route, f, data, 0, 0, 0), expected()


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walk extras and Icarus"
)
class LakeFrameTests(unittest.TestCase):
    packed = False

    def check_vectors(self, vectors):
        defines = ["-DWALK_LAKE_FLYBY", "-DWALK_LAKE_FAST"] if self.packed else []
        rows = list(vectors)
        with TemporaryDirectory() as tmp:
            Path(tmp, "bench.sv").write_text(BENCH)
            Path(tmp, "vectors").write_text(
                "".join(" ".join(f"{x:x}" for x in row) + "\n" for row, _ in rows)
            )
            subprocess.run(
                ["iverilog", "-g2012", "-Wall", *defines, "-o", "sim", RTL, "bench.sv"],
                cwd=tmp,
                check=True,
            )
            output = subprocess.check_output(["vvp", "sim"], cwd=tmp, text=True)
        for i, ((row, expected), line) in enumerate(
            zip(rows, output.splitlines(), strict=True)
        ):
            self.assertEqual(
                tuple(int(x, 16) for x in line.split()), expected, (i, row)
            )

    def test_every_gate_on_each_pauli(self):
        self.check_vectors(basis_vectors())

    def test_feedback_retries_prefetch_and_tail(self):
        self.check_vectors(sequence_vectors(packed=self.packed))
