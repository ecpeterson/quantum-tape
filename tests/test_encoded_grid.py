"""§6 physical contractions, pending corrections, gates and noisy pins."""
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES, grid_experiment
from php.s6_1_transport import grid_timeline
from php.s6_5_encoded import encoded_grid
from php.s6_demo import simulate_grid


class EncodedGridTests(unittest.TestCase):
    small = Circuit.parse("QUBITS 3\nM 2")

    def test_ideal_teleportation_preserves_nonclifford_correlations(self):
        for side, slots in ((2, 2), (2, 3), (3, 4)):
            c = Circuit.parse("QUBITS 8\nH 0\nH 7\nCS 0 7\nT 7\nH 0\nH 7")
            ideal = grid_experiment(c, side=side, slots=slots, trace=True, seed=8)
            for level in (0, 1, 2):
                grid = encoded_grid(c, side=side, slots=slots, seed=8, levels=level)
                self.assertEqual(grid["probabilities"], ideal["probabilities"])
                self.assertEqual(grid["stats"]["fixup_changes"], 0)
                self.assertEqual(grid["stats"]["physical_faults"], 0)
                self.assertEqual(len(grid["physical"]), grid["ticks"])
                self.assertEqual(grid["stats"]["quantum_swaps"], grid["swap_counts"][level])
                for before, after in zip(ideal["events"], grid["events"], strict=True):
                    for key in before:
                        self.assertEqual(before[key], after[key], key)

    def test_destructive_readout_and_outer_decoder_control_real_fixup(self):
        # Fetch q2 = |1> into the primary for M. The ZZ report controls
        # a logical X at tick 20, before the primary read at tick 22.
        for level, fault, bit in ((0, "measure:0", "0"), (1, "measure:0", "1"),
                                  (1, "logic:35", "0"), (2, "logic:35", "1"),
                                  (2, "logic:287", "0")):
            run = encoded_grid(self.small, side=2, levels=level, seed=7,
                               faults=[f"18:m.i0a:{fault}:X"])
            self.assertEqual(run["ideal_output"], "1")
            self.assertEqual(run["output"], bit)
            self.assertEqual(run["stats"]["fixup_changes"], int(bit == "0"))
            exchange = next(e for e in run["events"] if e["tick"] == 18)
            measurement = run["physical"][18][2]["regs"][1]["meter"]
            self.assertEqual(measurement["decoded"], int(bit))
            self.assertEqual(exchange["to_primary"][0]["zz"], int(bit))
            self.assertEqual(run["physical"][20][0]["bits"], exchange["primary_fix"])

    def test_surviving_half_and_fixup_errors_reach_data_recovery(self):
        for fault, tick in (("18:i0b:cx:0:X", 18), ("20:q0:fix.x:0:X", 20)):
            for level in (0, 1):
                r = encoded_grid(self.small, side=2, levels=level, faults=[fault])
                self.assertEqual(r["output"], str(level))
                self.assertEqual(r["stats"]["report_changes"], 0)
                reg = next(g for g in r["physical"][tick] if
                           g.get("dir") == "primary" and g["kind"] in ("mem", "fix"))["regs"][0]
                self.assertEqual(reg["before"][0], "0x1")
                self.assertEqual(reg["after"][0], "0x0" if level else "0x1")

    def test_each_link_of_two_hop_chain_preserves_frame_signs(self):
        for axis, basis, access in (("X", "", 0), ("Z", "H 7\nH 7\n", 2)):
            # A logical error on either half of either link appears at the
            # receiver, even on a relay which keeps its own memory intact.
            c = Circuit.parse(f"QUBITS 8\n{basis}M 7")
            ideal = grid_experiment(c, side=2, slots=2, seed=7, trace=True)
            moves = [e for e in ideal["events"][ideal["setup"]:] if e["kind"] == "exchange"]
            # The first H prepares the X basis. Inject during the fetch
            # for the second H so that the final read is sensitive to Z.
            t = moves[access]["tick"]
            for link in ("i0a", "i0b", "i1a", "i1b"):
                got = encoded_grid(c, side=2, levels=0, seed=7,
                                   faults=[f"{t}:{link}:cx:0:{axis}"])
                self.assertEqual(got["output"], "0")

    def test_noisy_commands_do_not_overwrite_pending_corrections(self):
        c = Circuit.parse((EXAMPLES / "remote.phpq").read_text())
        for seed, p in ((7, .2), (0, .32)):
            opts = dict(seed=seed, p=p, levels=0)
            run = encoded_grid(c, **opts)
            short = encoded_grid(c, trace=False, **opts)
            for key in ("output", "accesses", "setup", "exchanges", "stats", "errors"):
                self.assertEqual(short[key], run[key])
            self.assertGreater(run["errors"]["command_errors"], 0)
            by_tick = {e["tick"]: e for e in run["events"]}
            for t, e in by_tick.items():
                if e["kind"] == "exchange":
                    self.assertEqual(by_tick[t+run["slots"]]["kind"], "fixup")
                    self.assertEqual(by_tick[t+run["slots"]]["cell"], e["cell"])
                if e["kind"] == "address":
                    for i in range(t+1, t+e["duration"]):
                        self.assertNotEqual(by_tick.get(i, {}).get("kind"), "exchange")

    def test_explicit_transport_and_stochastic_volume(self):
        c = self.small
        hit = encoded_grid(c, side=2, levels=0, faults=["18:i0b:swap.5.1.d:0:X"])
        self.assertEqual(hit["output"], "0")
        self.assertEqual(hit["stats"]["swap_faults"], 1)
        with self.assertRaisesRegex(ValueError, "no live quantum SWAP"):
            encoded_grid(c, side=2, levels=0, faults=["18:m.i0a:swap.11.1.d:0:X"])
        r = encoded_grid(c, side=2, levels=0, swap_p=1.)
        count = sum(grid_timeline(0, g["kind"]).opportunities for row in r["physical"] for g in row)
        self.assertEqual(r["stats"]["swap_faults"], count)
        self.assertEqual(r["stats"]["physical_faults"], count)

    def test_single_advance_swap_changes_a_bell_report_and_fixup(self):
        circuit = Circuit.parse((EXAMPLES / "broadcast.phpq").read_text())
        run = encoded_grid(circuit, seed=7, levels=1, faults=["511:i1b:swap.727.2.d:0:X"])
        self.assertEqual(run["stats"]["physical_faults"], 1)
        self.assertEqual(run["stats"]["report_changes"], 1)
        self.assertEqual(run["stats"]["fixup_changes"], 1)
        groups = run["physical"][511]
        self.assertEqual(groups[1]["regs"][1]["after"], ["0x7f", "0x0"])
        measurement = next(g for g in groups if g["label"] == "Measure · primary · 3")
        meter = measurement["regs"][1]["meter"]
        self.assertEqual((meter["ideal"], meter["decoded"]), (0, 1))
        self.assertEqual(run["physical"][515][0]["bits"], [0, 0])
        self.assertLess(max(run["reads"]), 511)
        self.assertEqual(run["output"], run["ideal_output"])

    def test_recompile_changes_only_transfers_with_ideal_transport(self):
        opts = dict(seed=5, levels=1, side=2, p=.01, physical_p=.0001, logic_p=.0001)
        fast = encoded_grid(self.small, **opts)
        local = encoded_grid(self.small, **opts, broadcast=False)
        self.assertEqual(fast["physical"], local["physical"])
        self.assertEqual(fast["events"], local["events"])
        self.assertLess(fast["stats"]["quantum_swaps"], local["stats"]["quantum_swaps"])
        with self.assertRaisesRegex(ValueError, "grid trace"):
            simulate_grid(self.small, side=2, levels=4, swap_p=.001)
