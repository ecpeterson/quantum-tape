"""The logical gate timeline is independent of the commands the chip receives."""
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES, system_experiment
from php.s5_2_operations import compile_circuit
from php.s6_5_encoded import encoded_grid


class ProgramViewTests(unittest.TestCase):
    def test_occurrences_survive_routing_lowering_and_repetition(self):
        circuit = Circuit.parse("QUBITS 4\nH 0\nH 0\nCX 0 3\nM 3")
        program = compile_circuit(circuit)
        self.assertEqual(set(program.source_indices.values()), set(range(4)))
        self.assertEqual(sum(i == 2 for i in program.source_indices.values()), 4)
        self.assertGreater(len(program.pulses), len(program.source_indices))
        for tick, label in program.labels.items():
            if tick not in program.source_indices:
                self.assertTrue(label.startswith("Route · "))
            else:
                self.assertEqual(label, str(circuit.gates[program.source_indices[tick]]))
        self.assertEqual(program.source_indices[program.reads[0]], 3)

    def test_grid_separates_exchange_from_operation(self):
        circuit = Circuit.parse("QUBITS 8\nH 7\nH 7\nM 7")
        result = encoded_grid(circuit, side=2, levels=0)
        self.assertEqual(len(result["source_windows"]), 3)
        prior = result["setup_ticks"]
        events = {e["tick"]: e for e in result["events"]}
        for i, (start, first, last, end) in enumerate(result["source_windows"]):
            self.assertEqual(start, prior)
            self.assertLess(start, first)
            self.assertLess(last, end)
            self.assertEqual(first, last)
            self.assertEqual(events[first]["op"], circuit.gates[i].op)
            prior = end
        self.assertEqual(prior, result["ticks"])

    @unittest.skipUnless(shutil.which("node"), "Node.js is optional for interactive views")
    def test_source_diagram_and_selection(self):
        ring = system_experiment(Circuit.parse((EXAMPLES / "interference.phpq").read_text()),
                                 full=True, levels=0, seed=7)
        def replay(name):
            grid = encoded_grid(Circuit.parse((EXAMPLES / name).read_text()), levels=0, seed=7)
            grid.pop("physical")
            return grid

        runs = dict(ring=ring, grid=replay("broadcast.phpq"), near=replay("remote.phpq"))
        for script in ("program_view.cjs", "instruction_encoding.cjs"):
            with self.subTest(script=script):
                subprocess.run(["node", Path(__file__).with_name(script)],
                               input=json.dumps(runs), text=True, check=True, timeout=15)

