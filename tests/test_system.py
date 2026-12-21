"""Integration at the pins, operand alignment, physical faults and recovery."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES
from php.s3_locations import Fault
from php.s4_3_gadgets import Gadgets
from php.s4_3_steane import Steane
from php.s5_2_operations import compile_circuit
from php.s5_2_reference import Figure12
from php.s5_3_processor import run as logical
from php.s5_3_system import run


def example(name):
    return Circuit.parse((EXAMPLES / (name + ".phpq")).read_text())


def pins(stage, bit, levels=1, lanes=(0, 1)):
    return [Fault(0, "pins", stage, 7**levels * bit + lane, "X") for lane in lanes]


class EncodedRingTests(unittest.TestCase):
    def test_sparse_gate_mask_matches_individual_faults(self):
        code = Steane(3)
        indices = [0, 14, 36*13+27, 36*49+35, 36*56+12]
        packed = sum(1 << k for k in indices)
        for operation in (code.decode, code.recover):
            counter = iter(range(36*57))
            a, b = [], []
            expected = operation(123456, fault=lambda *_: next(counter) in indices, trace=a)
            self.assertEqual(operation(123456, fault=packed, trace=b), expected)
            self.assertEqual(a, b)
        for invalid in [-1, 1 << (36*57)]:
            with self.assertRaises(ValueError):
                code.decode(0, fault=invalid)

    def test_large_replay_uses_sparse_syndromes(self):
        circuit = Circuit.parse("QUBITS 1\nM 0")
        r = run(circuit, trace=True, levels=4, faults=["14:q0:move1:2400:Z"])
        e = r.tracks[0][14]
        self.assertEqual(e["correction"], ["0x0", hex(1 << 2400)])
        self.assertEqual(e["checks"][0], [])
        self.assertEqual(e["checks"][1][0]["group"], 342)
        self.assertEqual(r.output, "1")

    def test_all_registers_and_wire_results_match_clean_reference(self):
        for levels, name in [(0, "interference"), (1, "bell"), (2, "phase"),
                             (1, "remote"), (1, "route")]:
            with self.subTest(levels=levels, name=name):
                p = compile_circuit(example(name))
                ring = run(p, levels=levels, seed=9)
                ref = Figure12(p.width, extension=p.extension, seed=9)
                self.assertEqual(tuple(ref.run(p.codes)), ring.outbound.expected)
                ideal = logical(p, seed=9)
                self.assertEqual(ideal.output, ring.output)
                self.assertEqual(ideal.state.probabilities(), ring.state.probabilities())
                self.assertEqual(ring.state.n, p.width)
                self.assertEqual(ring.elapsed, p.ticks + p.width - 1)
                self.assertEqual(ring.stats["physical_faults"], 0)

    def test_every_clock_and_fixed_bank(self):
        r = run(example("interference"), trace=True, seed=7)
        self.assertEqual(r.output, "11")
        self.assertEqual((r.program.ticks, r.elapsed), (96, 111))
        self.assertEqual(r.stats["recoveries"], 96 * (16 + 2 + 2 + 4 + 4))
        self.assertEqual(r.stats["injections"], 96 + 3*97)
        self.assertEqual(r.stats["protected_bits"], (2364 + 915 + 2 + 5 + 8 + 14)*96 + 240)
        for q, track in enumerate(r.tracks):
            self.assertEqual([e["tick"] for e in track], list(range(q, q+96)))
            for e in track:
                self.assertEqual(e["issue"] % 16, q)
                self.assertEqual(e["issue"] + e["station"], e["tick"])
                self.assertEqual(e["residual"], "I")
                self.assertEqual(e["correction"], ["0x0", "0x0"])
        a, b = r.tracks[:2]
        self.assertEqual([e["path"] for e in a[37:40]], ["T", "T", "mem"])
        self.assertEqual(len(a[38]["injections"]), 1)
        self.assertEqual((a[58]["path"], b[57]["path"]), ("CS.a", "CS.b"))
        self.assertEqual([a[58]["op"], b[57]["op"]], ["CS", "CS"])
        self.assertEqual(len(a[58]["injections"]) + len(b[57]["injections"]), 3)
        self.assertEqual(a[81]["meter"]["decoded"], int(r.output[0]))

    def test_interference_two_levels(self):
        c = example("interference")
        faults = ["38:T0:gate:0:Y", "38:T0:gate:1:Y"]
        for count, levels, mask, residual, output in [(1, 1, "0x1", "I", "11"),
                                                      (2, 1, "0x4", "Y", "01"),
                                                      (2, 2, "0x7b", "I", "11")]:
            r = run(c, levels=levels, seed=7, trace=True, p=.012, faults=faults[:count])
            e = r.tracks[0][38]
            self.assertEqual(r.output, output)
            self.assertEqual(e["faults"], [f[3:] for f in faults[:count]])
            self.assertEqual(e["residual"], residual)
            self.assertEqual(e["correction"], [mask, mask])
            self.assertEqual(r.stats["physical_faults"], count)
            self.assertEqual(r.errors["control_errors"], 0)
            if levels == 2:
                self.assertEqual([check["syndrome"] for check in e["checks"][0]],
                                 [3, 0, 0, 0, 0, 0, 0, 1])
                self.assertEqual(e["after"], ["0x78", "0x78"])

    def test_faulty_syndrome_is_carried_to_next_station(self):
        c = Circuit.parse("QUBITS 1\nM 0")
        for site in ("x.measure", "x.logic"):
            r = run(c, faults=[f"14:q0:{site}:0:X"], trace=True)
            track = r.tracks[0]
            self.assertEqual(track[14]["before"], ["0x0", "0x0"])
            self.assertEqual(track[14]["after"], ["0x1", "0x0"])
            self.assertEqual(track[15]["before"], track[14]["after"])
            self.assertEqual(track[15]["after"], ["0x0", "0x0"])
            self.assertEqual(r.output, "1")

    def test_logical_flip_circulates_through_lap_and_meter(self):
        c = Circuit.parse("QUBITS 1\nM 0")
        r = run(c, trace=True, faults=["14:q0:move1:0:X", "14:q0:move2:1:X"])
        self.assertEqual(r.output, "0")
        self.assertEqual(r.tracks[0][16]["after"], ["0x7", "0x0"])
        self.assertEqual(r.tracks[0][17]["meter"]["ideal"], 1)
        self.assertEqual(r.tracks[0][17]["meter"]["decoded"], 0)
        self.assertEqual(r.tracks[0][17]["after"], ["0x0", "0x0"])
        self.assertEqual(r.state.probability(0), 1)
        self.assertEqual(r.errors["readout_errors"], 0)

    def test_correlated_encoder_fault(self):
        # X on the source before encoding becomes X on all 49 fresh lanes.
        c = Circuit.parse("QUBITS 1\nM 0")
        r = run(c, trace=True, levels=2, faults=["1:meter:prepare.encode:0:X"])
        self.assertEqual(r.tracks[0][1]["after"][0], hex((1 << 49) - 1))
        self.assertEqual(r.output, "0")

    def test_corrected_and_uncorrected_control_errors(self):
        c = Circuit.parse("QUBITS 1\nM 0")
        # Corrupt the first MR into CS by flipping its low bit.
        for level, lanes, output in ((1, (0,), "1"), (1, (0, 1), "0"), (2, (0, 1), "1")):
            r = run(c, levels=level, faults=pins("control.out", 0, level, lanes), trace=True)
            self.assertEqual(r.output, output)
            self.assertEqual(r.errors["control_errors"], int(output == "0"))
            self.assertEqual(r.stats["classical_faults"], len(lanes))
        # Fault on last XOR of the Hamming parity on the same bit.
        r = run(c, faults=["0:pins:control.out.logic:2240:X"])
        self.assertEqual(r.errors["control_errors"], 1)
        self.assertEqual(r.output, "0")

    def test_fault_between_controlled_swap_gates(self):
        # An X after the second CX spreads to the other tape via the third.
        # The bypassed case has the same fault, but all three CXs are idle.
        for program, count in [("H 0", 2), ("H 1", 1)]:
            r = run(Circuit.parse("QUBITS 2\n" + program),
                    faults=["18:q0:enter.H.2:3:X"], trace=True)
            self.assertEqual(r.stats["corrected_lanes"], count)
            self.assertEqual(r.tracks[0][18]["correction"][0], "0x8")

    def test_pulse_corrupted_between_switches_loses_data(self):
        c = Circuit.parse("QUBITS 1\nH 0\nM 0")
        r = run(c, faults=pins("route.H.3", 16), trace=True)
        self.assertEqual(r.errors["control_errors"], 0)
        self.assertEqual(r.stats["switch_changes"], 1)
        self.assertEqual(r.stats["lost_blocks"], 1)
        self.assertEqual(r.tracks[0][19]["path"], "H")
        self.assertTrue(r.tracks[0][20]["lost"])
        self.assertEqual(r.output, "0")

    def test_wire_code_clock_and_readout_encoder(self):
        c = Circuit.parse("QUBITS 1\nM 0")
        r = run(c, control_flips=[(0, i) for i in range(3)],
                readout_flips=[(0, i) for i in range(16, 19)])
        self.assertEqual(r.output, "1")
        self.assertEqual(r.errors["wire_flips"], 6)
        r = run(c, faults=pins("readout.window", 16))
        self.assertEqual(r.output, "0")
        self.assertEqual(r.outbound.expected[16], 1)
        self.assertEqual(r.errors["wire_flips"], 0)
        self.assertEqual(r.errors["readout_errors"], 1)
        r = run(c, faults=pins("clock.vote", 0))
        self.assertEqual(r.errors["frame_errors"], 1)
        self.assertEqual(r.inbound.pulses[0], "0")
        self.assertEqual(r.output, "0")

    def test_noisy_trajectory_does_not_depend_on_observation(self):
        c = example("interference")
        options = dict(seed=124, physical_p=.0001, logic_p=.00002, p=.01)
        a, b = run(c, **options), run(c, trace=True, **options)
        self.assertEqual(a.stats, b.stats)
        self.assertEqual(a.outbound, b.outbound)
        self.assertEqual(a.state.probabilities(), b.state.probabilities())
        for k in ["quantum_faults", "logic_faults", "classical_faults"]:
            self.assertGreater(a.stats[k], 0)
        self.assertTrue(b.classical)

    def test_reject_unknown_locations_and_bounds(self):
        c = Circuit.parse("QUBITS 1")
        for spec in ("1:T0:gate:0:Y", "1:q0:move2:7:Y", "0:q0:z.logic:0:Z",
                     "0:pins:control.out:999:X", "0:q0:move1:0:bad", "typo"):
            with self.assertRaises(ValueError, msg=spec):
                run(c, faults=[spec])
        for options in [dict(physical_p=-.1), dict(levels=5), dict(logic_p=1.1),
                        dict(max_visits=255)]:
            with self.assertRaises(ValueError):
                run(c, **options)

    def test_cli_summary_and_trace(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "trace.json"
            out = subprocess.run([sys.executable, "-m", "php", "run",
                                  str(EXAMPLES / "interference.phpq"), "--device", "system",
                                  "--trace", str(path), "--fault", "38:T0:gate:0:X"],
                                 capture_output=True, text=True, check=True)
            brief, full = json.loads(out.stdout), json.loads(path.read_text())
            self.assertEqual(brief["device"], "system")
            self.assertNotIn("tracks", brief)
            self.assertEqual(brief["stats"]["corrected_lanes"], 1)
            self.assertEqual(full["tracks"][0][38]["correction"], ["0x1", "0x0"])


class PhaseFusionTests(unittest.TestCase):
    def test_fused_phase_matches_noisy_cnot_pair(self):
        for seed in range(12):
            chips = [Gadgets(["a", "b"], seed=seed, physical_p=.03, logic_p=.02)
                     for _ in range(2)]
            for g in chips:
                g.h(0)
                g.h(1)
            fused, raw = chips
            fused.cs(0, 1)
            raw.t(0, prefix="t.")
            raw.t(1, prefix="t.")
            raw.cx(0, 1, "cx1")
            raw.t(1, dagger=True, prefix="tdg.")
            raw.cx(0, 1, "cx2")
            for q in range(2):
                self.assertEqual(fused.frame(q), raw.frame(q))
                for g in chips:
                    g.h(q)
            self.assertEqual(fused.stats, raw.stats)
            self.assertEqual(fused.state.probabilities(), raw.state.probabilities())

    def test_large_diagonal_layer_stays_factorized(self):
        chip = Gadgets([f"q{i}" for i in range(128)], max_terms=2)
        for i in range(128):
            chip.h(i)
            if i:
                chip.cs(i-1, i)
        self.assertEqual(chip.state.largest_factor, 1)
        self.assertEqual(chip.state.term_count, 256)
        self.assertEqual(chip.stats["injections"], 381)
