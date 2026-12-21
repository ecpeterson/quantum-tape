import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from php.circuit import Circuit
from php.experiments import EXAMPLES, gallery, grid_experiment, tape_experiment, two_tapes
from php.s5_2_operations import compile_circuit
from php.s5_3_processor import ideal, run
from php.viewer import render


class Experiments(unittest.TestCase):
    def test_two_tapes_route(self):
        active = two_tapes()["events"]
        bypass = two_tapes(route=False)["events"]
        self.assertEqual(active[1]["switches"], [0, 10])
        self.assertEqual(active[2]["acted"][0], 0)
        self.assertEqual(active[8]["acted"][1], 0)
        self.assertAlmostEqual(active[8]["bloch"][2], 2**-.5)
        self.assertEqual(bypass[8]["bloch"], (1, 0, 0))

    def test_sparse_and_expanded_agree(self):
        for example in EXAMPLES.glob("*.phpq"):
            circuit = Circuit.parse(example.read_text())
            program = compile_circuit(circuit)
            state, bits, ticks = ideal(program, seed=123)
            self.assertNotIn("codes", vars(program))
            r = run(program, seed=123)
            self.assertEqual((ticks, bits), (r.elapsed, r.output))
            for i in range(state.n):
                self.assertEqual(state.bloch(i), r.state.bloch(i))
            self.assertEqual(state.probabilities(), r.state.probabilities())

    def test_sparse_wide_route(self):
        c = Circuit.parse("QUBITS 256\nX 0")
        r = tape_experiment(c)
        self.assertGreater(r["ticks"], 1_000_000)
        self.assertEqual(r["probabilities"], {"0" + "1"*255: 1})
        with self.assertRaisesRegex(ValueError, "ticks"):
            tape_experiment(c, trace=True)
        with self.assertRaisesRegex(ValueError, "budget"):
            tape_experiment(c, max_ops=1_000)

    def test_pair_drain_and_shared_tick(self):
        pair = tape_experiment(Circuit.parse("QUBITS 17\nCS 15 16"), trace=True)
        self.assertEqual((pair["ticks"], pair["elapsed"]), (34, 46))
        c = Circuit.parse("QUBITS 10\nCS 0 1\nH 7\nM 9")
        r = tape_experiment(c, trace=True)
        self.assertEqual([e["op"] for e in r["events"] if e["tick"] == 26], ["MR", "H", "CS"])

    def test_boundary_noise_between_laps(self):
        c = Circuit.parse("QUBITS 1\nM 0")
        raw = tape_experiment(c, trace=True, memory_p=1, levels=0)
        self.assertEqual(raw["errors"]["memory_residuals"], 32)
        faults = [e for e in raw["events"] if e["source"] == "Memory fault"]
        self.assertEqual([e["tick"] for e in faults], list(range(14, 46)))
        self.assertEqual(raw["output"], "1" if faults[0]["op"]=="Z" else "0")
        protected = tape_experiment(c, trace=True, memory_p=.01, levels=3)
        self.assertEqual(protected["output"], "1")
        self.assertEqual(protected["errors"]["memory_residuals"], 0)
        self.assertLess(protected["residual_channel"]["X"], 1e-6)

    def test_grid_and_tape(self):
        c = Circuit.parse("QUBITS 10\nH 1\nH 9\nT 9\nCS 1 9\nH 1")
        a, b = grid_experiment(c), tape_experiment(c)
        self.assertEqual(a["probabilities"], b["probabilities"])

    def test_cli_and_trace(self):
        with tempfile.TemporaryDirectory() as d:
            trace = Path(d) / "sample.json"
            result = subprocess.run([sys.executable, "-m", "php", "run", "-", "--trace", str(trace)],
                                    input="QUBITS 1\nH 0\nT 0\nH 0", capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            short, full = json.loads(result.stdout), json.loads(trace.read_text())
            self.assertEqual(short["probabilities"], full["probabilities"])
            self.assertEqual(len(full["extra"]["received"]), 4)
            self.assertAlmostEqual(full["probabilities"]["1"], .8535533905932737)

    def test_gallery_is_self_contained(self):
        data = gallery(EXAMPLES / "phase.phpq")
        self.assertIn("phase", data["grids"])
        self.assertEqual(data["systems"]["phase · Seed 7"]["pins"], 17)
        self.assertEqual(set(data), {"systems", "grids"})
        self.assertTrue(all(grid["physical"] for grid in data["grids"].values()))
        self.assertGreater(len(data["grids"]["Remote pair"]["events"]), 0)
        data["untrusted"] = "</script>"
        html = render(data)
        self.assertNotIn("<script src=", html)
        self.assertNotIn("/* TRACE */", html)
        self.assertNotIn("/* REPLAY */", html)
        self.assertEqual(html.count("</script>"), 2)
        embedded = html.split('type="application/json">')[1].split("</script>")[0]
        self.assertEqual(json.loads(embedded)["untrusted"], "</script>")
