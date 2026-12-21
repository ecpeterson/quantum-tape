"""Check the compiled ribbon against fresh, fully traced Python visits."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES, system_experiment
from php.s4_3_steane import encoder
from php.s4_4_transport import timeline


@unittest.skipUnless(shutil.which("node"), "Node.js is optional for visualization tests")
class CompiledTests(unittest.TestCase):
    def replay(self, runs):
        subprocess.run(["node", Path(__file__).with_name("compiled.cjs")],
                       input=json.dumps(dict(encoder=encoder(), runs=runs)),
                       text=True, timeout=30, check=True)

    @staticmethod
    def visits(run, cases):
        # Preserve the station indices, but send only the visits the
        # independent physical replay needs to Node.
        ticks = {row[0] for row in cases}
        tracks = [[v if v["tick"] in ticks else None for v in track]
                  for track in run["tracks"]]
        header = {k: run[k] for k in ("levels", "lanes", "width", "pins", "ticks", "swap_p",
                                      "broadcast")}
        return dict(header, tracks=tracks, cases=cases)

    def test_physical_columns_and_replay(self):
        circuit = Circuit.parse((EXAMPLES / "interference.phpq").read_text())
        runs = []
        for level in range(5):
            # Deliberately leave a nontrivial input frame, then hit each
            # transport layer and the last parity gate of an outer decoder.
            faults = ["17:q0:z.correct:2:Y", "18:q0:move1:2:X", "18:q0:move2:1:Z",
                      "58:CS.b1:tdg.ancilla:0:X", "58:CS.a0:cx2:0:Y",
                      "9:edge:t.magic.encode:1:Z"] if level else []
            if level:
                last = 36 * ((7**level - 1) // 6) - 1
                faults += [f"58:CS.b1:tdg.logic:{last}:X", "58:CS.a0:x.measure:0:X",
                           "58:CS.a0:x.logic:3:X", f"58:CS.a0:z.logic:{last-12}:X"]
            rate = .001 if level <= 1 else 0
            run = system_experiment(circuit, levels=level, seed=7, full=True, faults=faults,
                                    physical_p=rate, logic_p=rate / 10, p=.012)
            cases = [(58, "CS.b1"), (18, "H0"), (56, "q0"), (57, "q1")]
            if level < 3:
                cases += [(1, "meter"), (9, "edge"), (105, "edge")]
            if level < 2:
                cases += [(0, "q0"), (16, "q0"), (19, "H0"), (20, "q0"),
                          (37, "q0"), (38, "T0"), (39, "T0"),
                          (60, "q0"), (61, "q1"), (81, "meter")]
            runs.append(self.visits(run, cases))
        self.replay(runs)

    def test_noisy_swaps_at_physical_microsteps(self):
        # Hit every transfer on bare circuits. At higher levels include
        # waits, repeated hits on one lane, encoder and readout faults.
        circuit = Circuit.parse((EXAMPLES / "interference.phpq").read_text())
        runs = []
        for level, probability in enumerate((1, .0001, .000001)):
            run = system_experiment(circuit, levels=level, seed=7, full=True,
                                    swap_p=probability, physical_p=1e-4, logic_p=1e-6)
            probes = [(58, "CS.b1", "CS"), (56, "q0", "enter.CS"),
                      (1, "meter", "mr"), (9, "edge", "edge.a")]
            if level < 2:
                probes += [(105, "edge", "edge.b"), (0, "q0", "prepare"), (16, "q0", "mem"),
                           (18, "H0", "enter.H"), (19, "H0", "H"), (20, "q0", "exit.H"),
                           (37, "q0", "enter.T"), (38, "T0", "T"), (39, "T0", "exit.T"),
                           (60, "q0", "exit.CS")]
            cases = []
            for t, name, kind in probes:
                line = timeline(level, kind)
                cases.append((t, name, line.width, line.opportunities))
            runs.append(self.visits(run, cases))
        self.replay(runs)

    def test_fast_classical_wires_and_grouped_broadcasts(self):
        circuit = Circuit.parse((EXAMPLES / "interference.phpq").read_text())
        runs = []
        # Include remote controls, multilevel repair fanout and the paths
        # with destructive readout. Quantum gates must remain adjacent.
        for levels, swap_p in enumerate((.07, .00003, .0000002)):
            run = system_experiment(circuit, levels=levels, seed=7, full=True, broadcast=True,
                                    swap_p=swap_p, physical_p=1e-4, logic_p=1e-6,
                                    faults=["16:q0:x.logic:0:X"] if levels else [])
            cases = []
            for t, name, kind in [(16, "q0", "mem"), (1, "meter", "mr"),
                                  (38, "T0", "T"), (56, "q0", "enter.CS"),
                                  (58, "CS.b1", "CS"), (105, "edge", "edge.b")]:
                local = timeline(levels, kind)
                fast = timeline(levels, kind, broadcast=True)
                cases.append((t, name, fast.width, fast.opportunities, local.width))
            runs.append(self.visits(run, cases))
        self.replay(runs)
