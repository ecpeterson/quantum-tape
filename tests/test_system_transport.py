"""Transport faults in the executed §5.3 ring, including sparse CLI runs."""

import unittest

from php.browser_runtime import _locations
from php.circuit import Circuit
from php.experiments import EXAMPLES
from php.s5_2_operations import compile_circuit
from php.s5_3_system import run
from php.s5_3_transport import count_swaps


class RingTransportTests(unittest.TestCase):
    circuit = Circuit.parse((EXAMPLES / "interference.phpq").read_text())

    def test_all_bare_swaps_exactly_once_including_edges(self):
        for circuit in (self.circuit, Circuit.parse("QUBITS 17\nCS 15 16")):
            program = compile_circuit(circuit)
            shot = run(program, levels=0, swap_p=1, full=True)
            n = count_swaps(program, 0)
            for key in ("quantum_swaps", "swap_faults", "physical_faults", "quantum_faults"):
                self.assertEqual(n, shot.stats[key])
            seen = set()
            for track in shot.tracks:
                for visit in track:
                    self.assertEqual(len(visit.get("swaps", [])), len(visit["faults"]))
                    for fault in visit.get("swaps", []):
                        name = fault["raw"].split(":")[0]
                        seen.add((visit["tick"], name, fault["x"], fault["phase"],
                                  fault["leaf"], fault["rail"]))
            self.assertEqual(len(seen), n)
            self.assertEqual({t for t, name, *_ in seen if name == "edge"}, {9, program.ticks+9})

    def test_explicit_zero_replaces_moves_and_preserves_other_draws(self):
        opts = dict(levels=1, physical_p=.003, logic_p=.0001, trace=True, seed=11)
        circuit = Circuit.parse("QUBITS 1")
        old = run(circuit, **opts)
        new = run(circuit, **opts, swap_p=0)
        self.assertEqual(new.stats["swap_faults"], 0)
        for before, after in zip(old.tracks, new.tracks):
            for a, b in zip(before, after):
                self.assertEqual([f for f in a["faults"] if ":move" not in f], b["faults"])
        self.assertGreater(old.stats["quantum_faults"], new.stats["quantum_faults"])
        program = compile_circuit(circuit)
        count, _ = _locations(program, 1, compiled=True)
        self.assertEqual(count, run(program, physical_p=1, logic_p=0, swap_p=0).stats["quantum_faults"])

    def test_isolate_sampled_ancilla_fault_then_watch_two_pass_repair(self):
        shot = run(self.circuit, seed=7, swap_p=4e-8, full=True)
        s = shot.tracks[5][43-5]
        fault, = s["swaps"]
        self.assertEqual(fault, dict(x=2500, phase=1, rail=2, leaf=3, raw="q5:z.prepare.encode:38:Y"))
        self.assertEqual(s["after"], ["0x8", "0x8"])
        isolated = run(self.circuit, seed=7, faults=["43:q5:swap.2500.1.a:3:Y"], trace=True)
        self.assertEqual(isolated.stats["physical_faults"], 1)
        self.assertEqual(isolated.tracks[5][38]["recovery"], s["recovery"])
        next_visit = isolated.tracks[5][39]
        self.assertEqual(next_visit["before"], s["after"])
        self.assertEqual([p["after"] for p in next_visit["recovery"]],
                         [["0x0", "0x8"], ["0x0", "0x0"]])

    def test_swap_faults_change_real_outcomes_with_or_without_tracing(self):
        opts = dict(levels=0, seed=7)
        clean = run(self.circuit, **opts, swap_p=0)
        noisy = run(self.circuit, **opts, swap_p=.00014)
        traced = run(self.circuit, **opts, swap_p=.00014, full=True)
        self.assertNotEqual(clean.output, noisy.output)
        self.assertEqual(traced.output, noisy.output)
        self.assertEqual(traced.stats, noisy.stats)
        self.assertEqual(traced.state.probabilities(), noisy.state.probabilities())
        self.assertGreater(noisy.stats["branch_changes"], 0)

    def test_reject_invalid_probability_and_nonquantum_links(self):
        for p in (-.1, 1.1, float("nan")):
            with self.assertRaisesRegex(ValueError, "SWAP probability"):
                run(self.circuit, swap_p=p)
        for site in ("swap.0.1.a", "swap.4175.2.d", "swap.0.0.d", "swap.1.1.s"):
            with self.assertRaisesRegex(ValueError, "SWAP|swap"):
                run(self.circuit, faults=[f"16:q0:{site}:0:X"])
