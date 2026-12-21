"""The standalone gates, terminal measurements and mixed programs as one instrument."""

import json
import unittest
from importlib.util import find_spec
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_address import crc8
from php.walk_lake_program import (
    CLIFFORD_ROUTES,
    H4,
    IDENTITY,
    Clifford,
    Image,
    Readout,
    compile_h,
    compile_phase,
    compile_toffoli,
    pack_sequence,
    rows_after,
    unpack_sequence,
)

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_pair import Run
    from php.walk_lake_rtl import RTLRun, compile_rtl
    from php.walk_lake_universal import MEASURED, SAVED

    H = np.array([[1, 1], [1, -1]]) / np.sqrt(2)


def encode(*images):
    return pack_sequence(im.to_bytes() for im in images)


class StandaloneTests(unittest.TestCase):
    def test_separate_route_spaces(self):
        for gate in CLIFFORD_ROUTES[1:]:
            job = Clifford((gate,) * 6)
            self.assertEqual(Clifford.from_bytes(job.to_bytes()), job)
        h = compile_h(4)
        self.assertEqual(h.to_bytes()[:2], b"\x61\x1f")
        with self.assertRaises(ValueError):
            Image.bind(tail=(H4,))
        with self.assertRaises(ValueError):
            rows_after(IDENTITY, H4)
        for gates in ((), (None,), (H4,) * 7, (("H", 0, 0),), (("H", 4, 4.0),)):
            with self.assertRaises(ValueError):
                Clifford(gates)
        for target in (-1, 5, 4.0, True):
            with self.assertRaises(ValueError):
                compile_h(target)
        for bad in (
            b"\x60",
            b"\x61\x00",
            b"\x61\x20",
            b"\x62\x1f",
            b"\x67" + bytes([31]) * 7,
            b"\x69\x1f",
        ):
            with self.assertRaises(ValueError):
                pack_sequence([h.to_bytes(), bad + bytes([crc8(bad)])])
        with self.assertRaises(ValueError):
            pack_sequence([h.to_bytes()[:-1] + b"\x00"])

    def test_toffoli_packet(self):
        program = compile_toffoli(0, 1, 2)
        wire = encode(*program)
        self.assertEqual(len(wire), 134)
        self.assertEqual(unpack_sequence(wire), program)
        self.assertEqual(program[0], program[-1])
        self.assertEqual(program[0].listing(), ["SWAP24", "H4", "SWAP24"])
        with self.assertRaises(ValueError):
            compile_toffoli(0, 1, 1)


@unittest.skipUnless(HAVE, "walking dependencies")
class UniversalTests(unittest.TestCase):
    def test_routed_h_without_factory(self):
        for i in range(5):
            sim = Run(p=0, seed=i)
            r = sim.execute(request=compile_h(i).to_bytes())
            target = np.kron(np.eye(1 << (4 - i)), np.kron(H, np.eye(1 << i)))
            np.testing.assert_allclose(
                sim.evolution.corrected_operator(), target, atol=1e-12
            )
            self.assertTrue(r["released"])
            self.assertIsNone(r["rows"])
            self.assertIsNone(r["powers"])
            self.assertEqual(r["attempts"], [])
            self.assertTrue(all(s["left"] == "EMPTY" for s in sim.steps))
            self.assertEqual(
                [sim.ch.geo.life[s["i"]].slot for s in sim.ch.sources],
                ["D5", "V4", "D5"],
            )

    def test_readout_distribution_uses_true_frame(self):
        # Read half of a Bell pair with an unreported X0 and Z4. In the
        # same basis the two outputs must disagree, in opposite bases all
        # four outcomes occur. Changing the estimate cannot affect raw bits.
        sim = Run(p=0)
        sim.execute(request=Clifford((H4, ("CX", 4, 0))).to_bytes())
        ev = sim.evolution
        ev.frames[0] = ev.known ^ 1 ^ 512
        for mask in range(32):
            expected = np.zeros(32)
            expected[[0, 1, 16, 17]] = 1 / 4
            if mask & 17 in (0, 17):
                expected[:] = 0
                expected[[1, 16]] = 1 / 2
            # A spectator measured in X on |0> is independently fair.
            for bit in (2, 4, 8):
                if mask & bit:
                    expected = (expected + expected[np.arange(32) ^ bit]) / 2
            for estimate in (0, 1023):
                ev.frames[1] = estimate
                np.testing.assert_allclose(
                    ev.read_probabilities(0, mask), expected, atol=1e-12
                )

    def test_all_basis_choices(self):
        for mask in range(32):
            gates = [compile_h(i) for i in range(5) if mask >> i & 1]
            label = mask ^ 21
            sim = Run(p=0, seed=mask, input_label=label)
            r = sim.execute_sequence(encode(*gates, Readout(mask)))
            self.assertEqual(r["readout"]["value"], label)
            self.assertFalse(sim.ch.active)
            self.assertNotIn("fidelity", r)
            self.assertIsNone(sim.known_frame)

    def test_measurement_exhaustion(self):
        wire = encode(compile_phase(16, limit=1), Readout())
        sim = Run(p=0)
        r = sim.execute_sequence(wire, strikes=(0,))
        self.assertTrue(r["exhausted"])
        self.assertNotIn("readout", r)
        self.assertEqual(len(r["requests"]), 1)

    def test_toffoli_recordings(self):
        images = compile_toffoli(0, 1, 2)
        for path, job in ((SAVED, images), (MEASURED, (*images, Readout()))):
            record = json.loads(path.read_text())
            self.assertEqual(record["wire"], encode(*job).hex())
            r = record["result"]
            self.assertTrue(r["released"])
            self.assertEqual(r["requests"][2]["checks"], [3, 0])
            self.assertEqual(record["rtl"]["pins"]["checked_hits"], r["hits"])
            self.assertEqual(record["rtl"]["spatial"]["stall_clocks"], 0)
            if path == SAVED:
                self.assertEqual(r["residual"], 0)
                self.assertLess(record["worst_entry_error"], 1e-12)
            else:
                self.assertEqual(
                    (r["input_label"], record["rtl"]["read_bits"]), (19, 23)
                )


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus"
)
class UniversalRTLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.exe = compile_rtl(protected=True, build=cls.temp.name)

    def run_machine(self, **options):
        return RTLRun(
            p=0, protected=True, executable=self.exe, delay_meters=True, **options
        )

    def test_frame_sensitive_injections(self):
        # The first H is cold. The middle H keeps the prefetched factory
        # alive. Both docks see X4 despite perfect syndrome data.
        h = compile_h(4)
        sim = self.run_machine()
        r = sim.execute_sequence(
            encode(h, compile_phase(16), h, compile_phase(16, inverse=True), h),
            coins=(None, 1, None, 0, None),
            strikes=(1,),
        )
        self.assertEqual(
            [s["prefetched"] for s in sim.requests], [False, False, True, True, True]
        )
        self.assertEqual(r["requests"][1]["checks"], [3, 0])
        self.assertEqual(
            [
                (d["raw"], d["correction"], d["value"])
                for d in sim.decisions
                if d["kind"] == "DOCK"
            ],
            [(0, 1, 1), (1, 1, 1)],
        )
        t = np.diag([1, np.exp(1j * np.pi / 4)])
        target = np.kron(H @ t.conj() @ H @ t @ H, np.eye(16))
        np.testing.assert_allclose(
            sim.evolution.corrected_operator(), target, atol=1e-12
        )
        self.assertEqual(sim.rtl["outframe"], r["known_frame"])

    def test_pending_corrections_arrive_during_readout(self):
        sim = self.run_machine(input_label=19)
        # Last idle on the H side of the cut. The two pending expansions
        # only show up on the next physical comparison.
        sim.ch.add_idle_fault(5935, "D1", (2, 6), "X")
        sim.ch.add_idle_fault(5935, "D4", (6, 0), "Z")
        r = sim.execute_sequence(encode(compile_h(4), Readout(16)))
        self.assertFalse(sim.ch.idle_faults)
        self.assertEqual([s["packets"][1] for s in sim.steps], [[514, 0], [0, 18]])
        self.assertEqual(
            r["readout"], {"x_mask": 16, "raw": 17, "correction": 2, "value": 19}
        )
        self.assertEqual(sim.rtl["read_bits"], 19)
        self.assertIsNone(sim.rtl["outframe"])

    def test_all_x_mask_does_not_issue_another_h(self):
        sim = self.run_machine(input_label=27)
        r = sim.execute_sequence(encode(*(compile_h(i) for i in range(5)), Readout(31)))
        self.assertEqual(sim.rtl["read_bits"], 27)
        self.assertEqual(len(sim.ch.sources), 15)
        self.assertEqual(r["attempts"], [])

    def test_rejected_receiver_suppresses_result(self):
        exe = compile_rtl(phase=1, build=self.temp.name)
        sim = RTLRun(executable=exe, phase=1, p=0, delay_meters=True)
        sim.ch.pending.add((sim.ch.active["D0"], 0, 4, 1))
        r = sim.execute(request=Readout().to_bytes())
        self.assertTrue(r["rejected"])
        self.assertNotIn("readout", r)
        self.assertNotIn("read_bits", sim.rtl)
        self.assertFalse(sim.decisions)
