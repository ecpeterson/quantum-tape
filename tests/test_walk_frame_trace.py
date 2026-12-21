"""Physical-report feedback and exhaustive two-wire RTL frame checks."""

import json
import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

HAVE = find_spec("stim") and find_spec("pymatching") and which("vvp") and which("iverilog")
if HAVE:
    import numpy as np
    import stim

    from php.walk_bus import CODES
    from php.walk_dual import DualMachine, sheet
    from php.walk_dual_live import Live
    from php.walk_frame_trace import run
    from php.walk_noisy import attempt
    from php.walk_program import ISA, PAIRS, pin_samples
    from tests.test_walk_frame import _job, _simulate


def _pairs():
    """Check folded signs for every Pauli input and every byproduct on the pair.

    A WAIT packet sets up each new input relative to the preceding result.
    Keep a nontrivial spectator Pauli on the other wires. Stim conjugates
    the entire physical Pauli, with signs discarded as global phases.
    """
    state = 0

    def word(op, signs, frame, syndrome=None):
        return dict(
            template=op,
            code=CODES.index(op),
            packet=signs,
            frame=(frame & 31, frame >> 5),
            branch=None,
            syndrome=syndrome,
        )

    yield word("INIT", 0, state)
    for op in PAIRS:
        i = int(op[-1])
        a, b = (i + 1, i) if op.startswith("XC") else (i, i + 1)
        gate = "SWAP" if op.startswith("SWAP") else "CX"
        circuit = stim.Circuit(f"{gate} {a} {b}")

        def embed(j):
            return ((j & 3) | (j >> 2) << 5) << i

        for j in range(16):
            start = (0b0110110110 & ~embed(15)) | embed(j)
            pauli = stim.PauliString(5)
            for q in range(5):
                pauli[q] = "IXZY"[((start >> q) & 1) | ((start >> (q + 4)) & 2)]
            xs, zs = pauli.after(circuit).to_numpy()
            moved = sum(int(bit) << k for k, bit in enumerate([*xs, *zs]))
            for mask in range(16):
                yield word("WAIT", state ^ start, start)
                state = moved ^ embed(mask)
                yield word(op, embed(mask), state)
    yield word("CHECK", state, 1, 0)
    yield word("WAIT_OUT", 0, 1, 0)
    yield word("ACCEPT", 0, 1, 0)


@unittest.skipUnless(HAVE, "requires Icarus and walk packages")
class FrameTraceTests(unittest.TestCase):
    def test_all_pair_inputs_and_byproducts(self):
        words = list(_pairs())
        self.assertEqual(sum(row["template"] in PAIRS for row in words), 12 * 16 * 16)
        serial = "0" + "".join(f"{row['code']:04b}" for row in words if row["template"] in ISA)
        samples = pin_samples(serial, 1, 56)
        _simulate(3, _job(3, samples, words))

    def test_one_row_at_a_time(self):
        # Deliberate stress patterns test state handoff independently of
        # the physical sampling distribution. Branch choices are fixed.
        d = 3
        keys = [(op, False, "") for op in ("INIT", "CX0", "XC1", "SWAP1", "SWAP2", "SWAP3", "T")]
        keys += [
            ("WAIT", True, "T"),
            ("S", False, ""),
            ("CHECK", False, ""),
            ("WAIT", False, "CHECK"),
            ("REJECT", False, ""),
        ]
        rng = np.random.default_rng(990)
        sheets = [sheet(d, k) for k in keys]
        records = [(rng.random(g.n) < 0.04).astype(np.uint8) for g in sheets]
        # Leave one isolated detector edge exactly on the INIT/CX cut.
        g = sheets[0]
        i, j = next((i, v - g.n) for i in range(g.cuts[-2], g.n) for v in g.near[i] if v >= g.n)
        records[0][g.cuts[-4] :] = 0
        records[1][: sheets[1].cuts[3]] = 0
        records[0][i] = records[1][j] = 1
        batch = DualMachine(d, 0.0001, 0.00001, 0)
        stream = Live(DualMachine(d, 0.0001, 0.00001, 0))
        stream.issue(keys[0])
        expected = []
        for j, (key, g, record) in enumerate(zip(keys, sheets, records, strict=True)):
            last = j + 1 == len(keys)
            following = None if last else keys[j + 1]
            events = (
                record
                if last
                else np.concatenate((record, records[j + 1][: sheets[j + 1].cuts[d]]))
            )
            result = batch.decode(key, following, events[None, :], len(g.outgoing))[0]
            expected.append(sum(int(b) << i for i, b in enumerate(result[:14])))
            for t in range(g.nt):
                if j and t == d:
                    self.assertEqual(stream.retire(keys[j - 1]), expected[j - 1])
                if t == g.nt // 2 - 6 and not last:
                    stream.issue(following)
                stream.push(record[g.cuts[t] : g.cuts[t + 1]])
        self.assertEqual(stream.retire(keys[-1]), expected[-1])
        self.assertEqual(stream.engine.stats, batch.stats)
        self.assertGreater(batch.stats["straddling_pairs"], 0)
        self.assertGreater(batch.stats["live_hits"], 0)

    def test_resident_feedback(self):
        # Same gates, all measurements, different number of bad T seeds.
        # The single injected Z changes the final CHECK decision.
        for rate in (0.0, 0.05):
            with self.subTest(rate=rate), TemporaryDirectory() as tmp:
                report = attempt(
                    DualMachine(3, 0, 0, 17, raw=True), 1, 17, raw_p=rate, capture=True
                )
                self.assertEqual(report["raw_faults"], int(bool(rate)))
                result = run(report, DualMachine(3, 0, 0, 0), tmp)
                self.assertEqual(result["laps"], 124)
                self.assertEqual(result["slices"], 124 * 56 + (0 if rate else 3))
                self.assertEqual(result["reply"][:2], "10" if rate else "11")
                self.assertEqual(result["events"], 0)
                self.assertGreater(result["templates"]["S"], 0)
                self.assertGreater(result["templates"]["DUMP"], 0)
                trace = json.loads(Path(tmp, "trace.json").read_text())
                self.assertEqual(trace[-1]["template"], "REJECT" if rate else "ACCEPT")
                for j, t in enumerate(trace):
                    if t["template"] == "T":
                        self.assertEqual(t["commit"] + 1, trace[j + 2]["dispatch"])
                        self.assertEqual(trace[j + 2]["template"], "S" if t["need_s"] else "DUMP")

    def test_service_deadline(self):
        # Exercise the clock adapter with a two-edge decoder stub. Extra
        # clocks after service are harmless. Omitting service poisons the job.
        rtl = Path(__file__).resolve().parents[1] / "rtl"
        sources = [
            str(rtl / f"walk_{name}.sv")
            for name in ("factory", "frame", "frame_trace", "dual_processor")
        ]
        bench = r"""
module walk_meter(input wire clk, rst, valid, input wire [5:0] code,
    input wire [7:0] step, input wire [270:0] bits, output wire [287:0] detectors,
    output wire [13:0] packet, output wire [15:0] count);
    assign detectors=0;
    assign packet=0;
    assign count=288;
endmodule
module walk_dual(input wire fast, rst, start, input wire [5:0] op, input wire [7:0] row,
    input wire [287:0] hits, output reg busy, valid, output wire failed,
    output wire [13:0] correction);
    assign failed=0;
    assign correction=valid ? 14'd64 : 'x;
    always @(posedge fast)
        if(rst) begin busy<=0; valid<=0; end
        else if(start) begin busy<=1; valid<=0; end
        else if(busy) begin busy<=0; valid<=op!=14 && row==4; end
endmodule
module bench;
    logic clk=0, rst=1, fast=0, din=0;
    wire [270:0] bits=0;
    wire [5:0] active;
    wire [7:0] step;
    wire busy,valid,fault,done,frame_done,dout;
    walk_dual_processor dut(.*);
    integer t;
    initial begin
        #1 clk=1; #1 clk=0; #1 fast=1; #1 fast=0; #1 rst=0;
        for(t=0;t<215;t=t+1) begin
            din=t==0;
            #1 clk=1; #1 clk=0;
            if(fault!==(t>=211) || dout!==0) $fatal(1,"bad fault at %0d",t);
            if(t==203 && dut.frame_z!==5'd2) $fatal(1,"missed held response");
            if(t!=210) repeat(5) begin #1 fast=1; #1 fast=0; end
        end
        $finish;
    end
endmodule
"""
        with TemporaryDirectory() as tmp:
            Path(tmp, "test.sv").write_text(bench)
            subprocess.run(
                ["iverilog", "-g2012", "-s", "bench", "-o", "sim", *sources, "test.sv"],
                cwd=tmp,
                check=True,
                timeout=30,
            )
            subprocess.run(["vvp", "sim"], cwd=tmp, check=True, timeout=30, capture_output=True)
