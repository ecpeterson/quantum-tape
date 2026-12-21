import math
import unittest

from php.circuit import Circuit, Gate
from php.s2_1_tapes import Figure1, slot_at, station, transport
from php.s5_2_operations import compile_circuit
from php.s5_3_processor import drive, run
from php.state import State


class TapeTests(unittest.TestCase):
    def test_transport(self):
        for w in (6, 7, 24):
            sites = list(range(2*w))
            for layer in transport(w):
                for i, j in layer:
                    sites[i], sites[j] = sites[j], sites[i]
            for i in range(2*w):
                self.assertEqual(sites[i], (i + (2 if i % 2 else -2)) % (2*w))
            for t in range(3*w):
                self.assertEqual(slot_at(station(5, t, w), t, w), 5)

    def test_equation_one(self):
        # Slot 0 enters and exits both flanks of each island. The externally
        # controlled switches simultaneously affect the two neighboring slots.
        device = Figure1(12)
        device.state.h(0)
        for t in range(1, 13):
            swaps = device.tick(t in (1, 3), t in (7, 9))
            if t in (1, 3, 7, 9):
                self.assertIn(0, swaps)
                self.assertEqual(len(swaps), 2)
        self.assertAlmostEqual(device.state.probability(0), (2 - math.sqrt(2)) / 4)

    def test_equation_24(self):
        c = Circuit.parse("QUBITS 3\nH 0\nCS 1 2\nM 2\nM 0")
        program = compile_circuit(c)
        self.assertEqual(program.reads, (34, 32))
        self.assertEqual(program.codes[:16], bytes([2])*16)
        self.assertEqual(program.codes[16:19], bytes([1, 3, 0]))
        self.assertEqual(program.codes[32:35], bytes([2, 0, 2]))
        self.assertFalse(program.extension)
        self.assertEqual(run(Circuit.parse("QUBITS 2\nCX 0 1\nM 1\nM 0")).output, "01")

    def test_extension(self):
        c = Circuit.parse("QUBITS 1\nH 0\nT 0\nH 0")
        r = run(c, trace=True)
        self.assertTrue(r.program.extension)
        self.assertEqual(r.extension.decoded[32], 1)
        self.assertEqual(r.inbound.decoded[32], 0)
        self.assertAlmostEqual(r.state.probability(0), (2 + math.sqrt(2)) / 4)
        self.assertEqual([e["tick"] for e in r.events[-3:]], [19, 38, 51])

    def test_cold_start_erases_arbitrary_state(self):
        state = State(16)
        for i in range(16):
            state.h(i)
            if i:
                state.cs(i - 1, i)
        drive(state, bytes([2])*16)
        self.assertEqual(state.probabilities(), {"1"*16: 1})

    def test_measurement_replaces_qubit_and_updates_entangled_spectator(self):
        c = Circuit.parse("QUBITS 2\nCX 0 1\nH 0\nCX 0 1\nM 0\nM 1\nM 0")
        results = set()
        for seed in range(12):
            r = run(c, seed=seed, trace=True)
            self.assertIn(1, r.events[-3]["bloch"])
            results.add(r.output)
        self.assertEqual(results, {"001", "111"})

    def test_corrupted_program_is_executed(self):
        c = Circuit.parse("QUBITS 1\nH 0")
        r = run(c, control_flips=[(0, i) for i in range(16, 19)])
        self.assertAlmostEqual(r.state.probability(0), .5)
        lost = run(c, control_flips=[(8, 16*i) for i in range(1, 9)])
        self.assertEqual(lost.state.probability(0), 0)
        self.assertGreater(lost.errors["control_errors"], 0)

    def test_readout_uses_host_decoder(self):
        c = Circuit.parse("QUBITS 1\nM 0")
        self.assertEqual(run(c).output, "1")
        r = run(c, readout_flips=[(0, i) for i in range(16, 32)])
        self.assertNotEqual(r.output, "1")
        self.assertEqual(r.outbound.expected[16], 1)

    def test_bad_programs(self):
        for bad in ("", "H 1", "QUBITS 0", "QUBITS 3\nH 3",
                    "QUBITS 1\nCS 0 0", "QUBITS 1\nBAD 0"):
            with self.assertRaises(ValueError):
                Circuit.parse(bad)
        with self.assertRaises(ValueError):
            compile_circuit(Circuit(16, (Gate("S", 0),)), width=16)
