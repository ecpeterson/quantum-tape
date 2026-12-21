"""§6 Compilation A, live grid runs and cross-layout comparisons."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from php.browser_runtime import simulate
from php.circuit import Circuit
from php.experiments import EXAMPLES, grid_experiment, tape_experiment
from php.s6_demo import simulate_grid
from php.viewer import render


DISTANT = (EXAMPLES / "broadcast.phpq").read_text()
NEAR = (EXAMPLES / "remote.phpq").read_text()


class GridRunTests(unittest.TestCase):
    def test_compilation_a_cs_walkthrough(self):
        # The source CS has one pulse. All other CS pulses in the same
        # instruction are parts of logical SWAPs on the primary tape.
        for text, bounds, swaps in ((DISTANT, (260, 370, 370, 480), 4),
                                    (NEAR, (284, 298, 298, 312), 0)):
            run = simulate_grid(Circuit.parse(text), seed=7)
            self.assertEqual(tuple(run["source_windows"][2]), bounds)
            start, pulse, _, stop = bounds
            steps = run["source_steps"][2]
            self.assertEqual([s["start"] for s in steps] + [stop],
                             [start] + [s["end"] for s in steps])
            self.assertEqual([(s["kind"], s["end"] - s["start"]) for s in steps],
                             [("fetch", 12)] + [("align", 48)] * (swaps // 2) +
                             [("apply", 4)] + [("undo", 48)] * (swaps // 2) + [("return", 12)])
            gates = [e for e in run["events"] if e["kind"] == "gate" and start <= e["tick"] < stop]
            self.assertEqual([(e["op"], list(e["slots"])) for e in gates if e["tick"] == pulse],
                             [("CS", [2, 3])])
            self.assertEqual(sum(e["op"] == "CS" for e in gates), 6 * swaps + 1)
            self.assertEqual(sum(e["op"] == "H" for e in gates), 6 * swaps)

    def test_cs_fetch_and_return(self):
        run = simulate_grid(Circuit.parse(DISTANT), seed=7, levels=1, physical_p=2e-5,
                            logic_p=2e-7, swap_p="auto", p=.012)
        groups = run["physical"]
        self.assertEqual([len(groups[t]) for t in (266, 267, 268, 271)], [9, 25, 9, 9])
        events = {e["tick"]: e for e in run["events"]}
        for t in (267, 475):
            self.assertEqual((events[t]["kind"], events[t]["slot"]), ("exchange", 3))
            self.assertEqual((events[t+4]["kind"], events[t+4]["slot"]), ("fixup", 3))
        for direction, xx, fix in (("primary", "0110", [1, 0]), ("remote", "0100", [1, 1])):
            reports = events[267]["to_" + direction]
            self.assertEqual("".join(str(m["zz"]) for m in reports), "1110")
            self.assertEqual("".join(str(m["xx"]) for m in reports), xx)
            self.assertEqual(events[271][direction + "_fix"], fix)

    def test_same_logical_program_on_two_layouts(self):
        for text, tape, grid in ((DISTANT, 29556, 516), (NEAR, 180, 396)):
            circuit = Circuit.parse(text)
            run = simulate_grid(circuit, seed=7)
            self.assertEqual((run["tape_ticks"], run["ticks"]), (tape, grid))
            self.assertEqual((run["tape_setup"], run["setup_ticks"]), (36, 228))
            # Also check the unmeasured, coherent state at the end of the circuit.
            c = Circuit.parse(text.split("\nM ")[0])
            self.assertEqual(simulate_grid(c)["probabilities"], tape_experiment(c)["probabilities"])

    def test_live_grid_chooses_smallest_tape_and_replays(self):
        for side, slots in ((2, 9), (3, 4), (4, 4), (5, 6), (6, 6)):
            request = dict(device="grid", circuit=DISTANT, side=side, slots=None, seed=7)
            run = json.loads(simulate(json.dumps(request)))
            self.assertEqual((run["side"], run["slots"]), (side, slots))
            expected = grid_experiment(Circuit.parse(DISTANT), side=side, slots=slots,
                                       seed=7, trace=True)
            self.assertEqual(run, json.loads(json.dumps(expected)))
            self.assertGreater(run["exchanges"], 0)

    def test_live_grid_limits(self):
        c = Circuit.parse(DISTANT)
        for side, slots in ((1, None), (7, None), (2, 8), (6, 5), (3, 65), (3, 4.5)):
            with self.assertRaises(ValueError):
                simulate_grid(c, side=side, slots=slots)
        with self.assertRaisesRegex(ValueError, "events"):
            grid_experiment(Circuit.parse("QUBITS 36"), trace=True, max_events=10)
        with self.assertRaisesRegex(ValueError, "events"):
            grid_experiment(c, trace=True, max_events=250)

    def test_explicit_slots_fit_the_primary_cell(self):
        run = simulate_grid(Circuit.parse(NEAR), side=2, slots=36)
        self.assertEqual((run["accesses"], run["exchanges"]), (0, 0))
        self.assertEqual(run["setup_ticks"], 36)
        self.assertTrue(all(e["kind"] == "gate" for e in run["events"]))

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for interactive tests")
    def test_html_grid_form(self):
        options = dict(levels=1, physical_p=2e-5, logic_p=2e-7, swap_p="auto", p=.012, seed=7)
        grids = dict(distant=simulate_grid(Circuit.parse(DISTANT), **options),
                     nearby=simulate_grid(Circuit.parse(NEAR), **options))
        subprocess.run(["node", Path(__file__).with_name("grid_run.cjs")],
                       input=render(dict(grids=grids)), text=True, check=True, timeout=100)
