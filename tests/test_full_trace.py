"""Physical paths and protected bit streams consumed by the circuit drawing."""
import unittest

from php.circuit import Circuit
from php.experiments import EXAMPLES, system_experiment
from php.s4_3_steane import Steane
from php.s5_2_operations import Program
from php.s5_3_system import run


def visits(shot):
    return (v for track in shot.tracks for v in track)


def protected_count(shot):
    return sum(len(wire) for bank in (shot.signals, shot.routing)
               for wires in bank.values() for wire in wires)


class FullTraceTests(unittest.TestCase):
    def test_all_branches_and_edge_gates_are_recorded_once(self):
        circuit = Circuit.parse((EXAMPLES / "interference.phpq").read_text())
        shot = run(circuit, full=True)
        self.assertTrue(shot.full)
        self.assertEqual(shot.protection, [])
        self.assertEqual(protected_count(shot), shot.stats["protected_bits"])
        self.assertEqual(shot.signals["extra.out"][0], "".join(map(str, shot.extension.decoded)))
        self.assertEqual(set(shot.routing), {"MR", "H", "T", "CS"})
        recoveries = injections = meters = 0
        for visit in visits(shot):
            s = visit["station"]
            blocks = [visit, *visit.get("parallel", {}).values()]
            paths = {"mem"}
            if s in (2, 3):
                paths.add("H")
            if s in (5, 6):
                paths.add("T")
            if 8 <= s < 12:
                paths.update(("CS.a", "CS.b"))
            self.assertEqual({b["path"] for b in blocks}, paths)
            for block in blocks:
                self.assertEqual(len(block["recovery"]), 2)
                self.assertEqual(block["recovery"][1]["after"], block["after"])
                recoveries += 1
                injections += len(block["injections"])
            if "edge" in visit:
                injections += len(visit["edge"]["injections"])
            meters += visit["meter"] is not None
        self.assertEqual(recoveries, shot.stats["recoveries"])
        self.assertEqual(injections, shot.stats["injections"])
        self.assertEqual(meters, shot.program.ticks)

    def test_saving_full_detail_preserves_the_noisy_run(self):
        circuit = Circuit.parse("QUBITS 1\nH 0\nT 0\nM 0")
        opts = dict(seed=78, p=.04, physical_p=.0003, logic_p=.0001)
        sparse = run(circuit, trace=True, **opts)
        full = run(circuit, full=True, **opts)
        self.assertFalse(sparse.full)
        self.assertIsNone(sparse.routing)
        self.assertIsNone(sparse.signals)
        self.assertIsNone(sparse.protection)
        self.assertEqual(full.stats, sparse.stats)
        self.assertEqual(full.outbound, sparse.outbound)
        self.assertTrue(full.classical == sparse.classical)
        self.assertEqual(full.state.probabilities(), sparse.state.probabilities())
        for a, b in zip(visits(sparse), visits(full), strict=True):
            self.assertEqual(a["recovery"], b["recovery"])
            self.assertEqual(a["faults"], b["faults"])
            for name, block in a.get("parallel", {}).items():
                self.assertEqual(b["parallel"][name], block)
            for tap in b["switches"]:
                delay = b["tick"] - tap["source"]
                wire = full.routing[tap["line"]][delay]
                self.assertEqual(int(wire[tap["source"]]), tap["active"])

    def test_protected_planes_reproduce_every_sampled_change(self):
        code = Steane(2)
        shot = run(Circuit.parse("QUBITS 1"), levels=2, seed=7, full=True,
                   physical_p=.0003, logic_p=.0001)
        expected = {(b["stage"], b["tick"]): int(b["changes"], 16) for b in shot.classical}
        flips = 0
        for batch in shot.protection:
            words = {}
            for lane, indices in batch["planes"]:
                if isinstance(indices, str):
                    mask = int(indices, 16)
                    indices = [i for i in range(mask.bit_length()) if mask >> i & 1]
                for i in indices:
                    self.assertLess(i, batch["width"])
                    words[i] = words.get(i, 0) | 1 << lane
                    flips += 1
            changes = sum(code.decode(bits & code.mask, fault=bits >> code.n) << i
                          for i, bits in words.items())
            self.assertEqual(changes, expected.pop((batch["stage"], batch["tick"])))
        self.assertFalse(expected)
        self.assertEqual(flips, shot.stats["classical_faults"])

    def test_protected_dense_planes_and_cancelling_flips(self):
        # Eight control wires, 16 ticks each. Hit the last parity XOR in
        # the outer decoder on wire 1, tick 5, and cancel two other flips.
        faults = [f"0:pins:control.inject:{49*i+4}:X" for i in range(8)]
        faults += [f"0:pins:control.inject.logic:{287*128+21}:X"]
        faults += ["0:pins:control.inject:12:X", "0:pins:control.inject.logic:1:X"] * 2
        shot = system_experiment(Circuit.parse("QUBITS 1"), levels=2, full=True, faults=faults)
        self.assertEqual(shot["protection"], [dict(stage="control.inject", tick=0, width=128,
                         size=16, planes=[[4, "0xff"], [49+287, [21]]])])
        self.assertEqual(shot["classical"][0]["changes"], hex(1 << 21))

    def test_meter_and_magic_decoder_flip_masks(self):
        circuit = Circuit.parse("QUBITS 1\nT 0")
        faults = [f"{t}:{name}:{prefix}measure:3:X" for t, name, prefix in
                  [(1, "meter", ""), (6, "T0", ""), (9, "edge", "t.")]]
        faults += [fault.replace("measure:3", "logic:35") for fault in faults]
        shot = system_experiment(circuit, full=True, faults=faults)
        track = shot["tracks"][0]
        code = Steane(1)
        for gate in (track[1]["meter"], track[6]["parallel"]["T0"]["injections"][0],
                     track[9]["edge"]["injections"][0]):
            self.assertEqual(gate["flips"], "0x8")
            self.assertEqual(gate["logic"], hex(1 << 35))
            word = int(gate["word"], 16)
            self.assertEqual(code.decode(word ^ 8), gate["ideal"])
            self.assertEqual(code.decode(word, fault=1 << 35), gate["decoded"])

    def test_padded_signal_histories_cross_batch_boundary(self):
        # 289 issued symbols become 304 wire ticks, plus 240 clock samples.
        # The clock, protected inputs and switch controls all have different tails.
        program = Program(17, 289, {}, {}, (), False)
        shot = run(program, levels=0, full=True, faults=[
            "256:pins:control.inject:0:X", "256:pins:route.H.3:0:X",
            "512:pins:clock.inject:20:X"])
        self.assertEqual(shot.protection, [
            dict(stage="clock.inject", tick=512, width=32, size=32, planes=[[0, [20]]]),
            dict(stage="control.inject", tick=256, width=384, size=48, planes=[[0, [0]]]),
            dict(stage="route.H.3", tick=256, width=33, size=33, planes=[[0, [0]]]),
        ])
        self.assertEqual(protected_count(shot), shot.stats["protected_bits"])
        self.assertEqual(set(shot.routing), {"MR", "H", "CS"})
        self.assertEqual(len(shot.signals["clock.inject"][0]), 544)
        self.assertEqual(shot.signals["clock.vote"][0], shot.inbound.pulses)
        self.assertEqual(len(shot.signals["control.inject"][0]), 304)
        self.assertEqual(shot.signals["control.inject"][0][255:258], "010")
        self.assertEqual(tuple(shot.signals["readout.out"]), shot.outbound.sent)
        self.assertEqual(len(shot.routing["H"][0]), 289)
        self.assertEqual("".join(line[256] for line in shot.routing["H"]), "00011")
        self.assertEqual("".join(line[257] for line in shot.routing["H"]), "00000")
