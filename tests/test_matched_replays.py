"""Run the same remote interference experiment on the §5 tape and §6 grid."""
from pathlib import Path
import shutil
import subprocess
import unittest

from php.circuit import Circuit, Gate
from php.experiments import EXAMPLES, grid_experiment, matched_replays, system_experiment, tape_experiment
from php.s6_5_encoded import encoded_grid
from php.viewer import render


SOURCE = Circuit.parse((EXAMPLES / "remote-interference.phpq").read_text())


class LogicalInterference(unittest.TestCase):
    def test_logical_distribution_before_readout(self):
        self.assertEqual(SOURCE.gates[-2:], (Gate("M", 0), Gate("M", 5)))
        prefix = Circuit(SOURCE.n, SOURCE.gates[:-2])
        tape = tape_experiment(prefix)
        grid = grid_experiment(prefix, side=2, slots=4)
        self.assertEqual(tape["probabilities"], grid["probabilities"])
        # Only q0 and q5 vary. Every other slot must return to |1⟩.
        self.assertEqual(tape["probabilities"], {
            "0111101111111111": 1/8, "0111111111111111": 3/8,
            "1111101111111111": 1/8, "1111111111111111": 3/8,
        })


class MatchedReplays(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.match = matched_replays(seed=7)
        cls.tape, cls.grid = cls.match["tape"], cls.match["grid"]

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for interactive views")
    def test_open_matched_circuits_in_export(self):
        source = Circuit.parse((EXAMPLES / "interference.phpq").read_text())
        html = render(dict(systems={"Original": system_experiment(source, full=True, seed=7)},
                           grids={"Original": encoded_grid(source, side=2, levels=0)},
                           match=self.match))
        subprocess.run(["node", Path(__file__).with_name("comparison.cjs")],
                       input=html, text=True, check=True, timeout=60)

    def test_matched_inputs_and_capacity(self):
        options = dict(seed=7, levels=1, broadcast=True, p=.001,
                       physical_p=2e-6, logic_p=2e-8, swap_p=1e-8)
        for device in (self.tape, self.grid):
            self.assertEqual(device["circuit"], list(map(str, SOURCE.gates)))
            self.assertEqual({k: device[k] for k in options}, options)
            self.assertEqual((device["n"], device["width"]), (16, 16))
        self.assertEqual((self.grid["side"], self.grid["slots"]), (2, 4))
        self.assertEqual(len(self.tape["tracks"]), self.grid["side"]**2 * self.grid["slots"])

    def test_tape_routes_and_restores(self):
        steps = self.tape["comparison_steps"]
        inward = [("route", [i, i+1]) for i in range(4, 0, -1)]
        self.assertEqual([(s["kind"], s["slots"]) for s in steps],
                         inward + [("apply", [0, 1])] + inward[::-1])
        self.assertEqual((steps[0]["start"], steps[-1]["end"]), (48, 1600))
        self.assertEqual(steps[4]["pulse"], 826)
        for step in steps:
            track = self.tape["tracks"][step["slot"]]
            visit = next(e for e in track if e["tick"] == step["pulse"])
            a, b = step["slots"]
            if step["kind"] == "route":
                self.assertEqual(visit["source"], f"Route · SWAP {a} {b}")
            else:
                self.assertEqual((visit["issue"], visit["op"], visit["source"]),
                                 (816, "CS", "CS 0 5"))

    def test_grid_fetches_without_neighbor_swaps(self):
        steps = self.grid["source_steps"]
        self.assertFalse(any(s["kind"] in ("align", "undo") for group in steps for s in group))
        cs = steps[self.grid["circuit"].index("CS 0 5")]
        self.assertEqual([s["kind"] for s in cs], ["fetch", "apply", "return"])
        self.assertEqual((cs[0]["start"], cs[-1]["end"]), (116, 142))
        for move in (cs[0], cs[2]):
            self.assertEqual((move["cell"], move["slots"]), ((1, 0), (1,)))
        gates = [e for e in self.grid["events"] if e.get("op") == "CS"]
        self.assertEqual([(e["tick"], e["slots"]) for e in gates], [(128, [0, 1])])

    def test_recorded_costs(self):
        self.assertEqual((self.grid["tape_routing_swaps"], self.grid["grid_routing_swaps"]), (8, 0))
        self.assertEqual((self.tape["ticks"], self.tape["elapsed"]), (1632, 1647))
        self.assertEqual((self.grid["ticks"], self.grid["setup_ticks"]), (206, 78))
        self.assertEqual((self.grid["accesses"], self.grid["exchanges"]), (14, 32))
        for device, swaps in ((self.tape, 2_239_900_852), (self.grid, 30_489_858)):
            self.assertEqual(device["stats"]["quantum_swaps"], swaps)
            self.assertEqual(device["swap_counts"][device["levels"]], swaps)
