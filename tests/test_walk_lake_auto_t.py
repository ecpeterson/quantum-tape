"""Adaptive jobs across the host packet, two-ring instrument and RTL."""

import json
import unittest
from importlib.util import find_spec
from itertools import product
from shutil import which
from tempfile import TemporaryDirectory

HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_auto_t import SAVED, branch_score, encode, interference
    from php.walk_lake_pair import Run
    from php.walk_lake_program import (
        H4,
        Clifford,
        Measure,
        Readout,
        When,
        compile_auto_t,
        compile_h,
        unpack_sequence,
    )
    from php.walk_lake_rtl import RTLRun, compile_rtl


def compare_t(case, sim, wire, inverse):
    # Take all eight coherent input columns at once, checking for leakage
    # on *every* scratch output row and ignoring one common phase only.
    scratch = sorted(set(range(5)) - {wire})[-2:]
    columns = [x for x in range(32) if all(not x >> q & 1 for q in scratch)]
    op = sim.evolution.corrected_operator()[:, columns]
    goal = np.eye(32, dtype=complex)[:, columns] / 2
    for j, x in enumerate(columns):
        if x >> wire & 1:
            goal[:, j] *= np.exp((-1 if inverse else 1) * 1j * np.pi / 4)
    factor = np.vdot(goal, op) / 2
    case.assertAlmostEqual(abs(factor), 1)
    np.testing.assert_allclose(op, goal * factor, rtol=0, atol=1e-12)


@unittest.skipUnless(HAVE, "walking dependencies")
class AutoTests(unittest.TestCase):
    def test_all_targets_and_inverse(self):
        for i, inverse in product(range(5), (False, True)):
            for seed in (1, 3):
                with self.subTest(wire=i, inverse=inverse, seed=seed):
                    images = compile_auto_t(i, inverse=inverse)
                    wire = encode(images)
                    self.assertEqual(unpack_sequence(wire), images)
                    sim = Run(p=0, seed=seed)
                    r = sim.execute_sequence(wire)
                    self.assertTrue(r["released"])
                    self.assertAlmostEqual(r["branch_probability"], 0.25)
                    self.assertFalse(any(d["kind"] == "DOCK" for d in sim.decisions))
                    compare_t(self, sim, i, inverse)
        for target in (-1, True, 5):
            with self.assertRaises(ValueError):
                compile_auto_t(target)

    def test_both_controls_are_necessary(self):
        # Pin the basis to X on a run needing Z. Disable the virtual Z
        # on another run where the Y meter calls for it.
        images = list(compile_auto_t())
        for seed, pos, replacement in (
            (3, -2, Measure(4, "X", dest=1)),
            (1, -1, When(2, "Z", 1, True)),
        ):
            changed = images.copy()
            changed[pos] = replacement
            sim = Run(p=0, seed=seed)
            sim.execute_sequence(encode(changed))
            self.assertGreater(branch_score(sim)["max_entry_error"], 0.1)

    def test_bell_measurement_and_reset(self):
        # m3 is genuinely random. For either arm, X0^m3 leaves D0 at
        # zero and the replacement D4 must be a fresh X eigenstate.
        values = set()
        for seed in (1, 2):
            sim = Run(seed=seed, p=0)
            r = sim.execute_sequence(
                encode(
                    (
                        Clifford((H4, ("CX", 4, 0))),
                        Measure(4, "Z", "X", 3),
                        When(0, "X", 3),
                        Measure(4, "X", "Z", 0),
                        Readout(),
                    )
                )
            )
            self.assertEqual(r["readout"]["value"], 0)
            self.assertAlmostEqual(r["branch_probability"], 0.5)
            values.add(r["mid"])
        self.assertEqual(values, {0, 8})

    def test_saved_hardware_branches(self):
        recorded = json.loads(SAVED.read_text())
        self.assertEqual(len(recorded["branches"]), 4)
        seen = set()
        for r in recorded["branches"]:
            self.assertTrue(r["released"])
            self.assertEqual(r["wire"], encode(compile_auto_t()).hex())
            self.assertEqual(r["bytes"], 26)
            self.assertEqual(r["rtl"]["pins"]["checked_hits"], r["hits"])
            self.assertEqual(r["rtl"]["spatial"]["stall_clocks"], 0)
            _, a, b = [d for d in r["decisions"] if d["kind"] == "MR"]
            self.assertEqual(b["basis"], "Z" if a["value"] else "X")
            self.assertEqual(r["decisions"][-1]["value"], b["value"])
            seen.add((a["value"], b["value"]))
            self.assertLess(r["score"]["max_entry_error"], 1e-12)
            self.assertAlmostEqual(r["score"]["min_probability"], 0.25)
            self.assertAlmostEqual(r["score"]["max_probability"], 0.25)
        self.assertEqual(seen, set(product(range(2), repeat=2)))
        echo = recorded["reuse"]
        self.assertEqual(echo["wire"], encode(interference()).hex())
        self.assertEqual(echo["checks"], [3, 0, 0])
        self.assertEqual(echo["rtl"]["read_bits"], 5)


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus"
)
class AutoRTLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.exe = compile_rtl(protected=True, build=cls.temp.name)

    def run_machine(self, **kwargs):
        return RTLRun(
            p=0, protected=True, executable=self.exe, delay_meters=True, **kwargs
        )

    def test_mid_cut_and_stalls(self):
        # The last physical Z lands in the old D4 lifetime. The first
        # detection arrives in the next packet and flips its meter sign.
        sim = self.run_machine(input_label=16)
        sim.ch.add_idle_fault(5935, "D4", (6, 0), "Z")
        r = sim.execute_sequence(
            encode((compile_h(4), Measure(4, "X"), When(2, "X", 0), Readout()))
        )
        self.assertEqual(sim.steps[0]["packets"][1], [512, 0])
        self.assertEqual(sim.steps[1]["packets"][1], [0, 1024])
        self.assertEqual(r["mid"], 1)
        self.assertEqual(sim.rtl["read_bits"], 4)
        self.assertFalse(sim.ch.idle_faults)

    def test_retry_and_persistent_register(self):
        sim = self.run_machine(input_label=1)
        # The saved m3 survives an unsuccessful batch, a retry, and
        # three writes to the other measurement registers.
        job = (Measure(0, dest=3), *compile_auto_t(), When(1, "X", 3), Readout())
        r = sim.execute_sequence(encode(job), strikes=(1,))
        self.assertEqual(r["requests"][1]["checks"], [3, 0])
        self.assertEqual(r["mid"] >> 3, 1)
        self.assertEqual(sim.rtl["read_bits"], 2)
        self.assertEqual(sum(d["kind"] == "TAKE" for d in sim.decisions), 1)

    def test_exhaustion_does_not_overwrite_scratch(self):
        sim = self.run_machine()
        r = sim.execute_sequence(encode(compile_auto_t(limit=1)), strikes=(0,))
        self.assertTrue(r["exhausted"])
        self.assertNotIn("mid", r)
        self.assertNotIn("read_bits", sim.rtl)
        self.assertFalse(
            any(d["kind"] in ("TAKE", "MR", "WHEN") for d in sim.decisions)
        )

    def test_abort_while_retiring_an_old_lifetime(self):
        exe = compile_rtl(phase=1, build=self.temp.name)
        sim = RTLRun(executable=exe, p=0, phase=1, delay_meters=True)
        sim.ch.pending.add((sim.ch.active["D0"], 0, 4, 1))
        r = sim.execute_sequence(encode((Measure(0), When(1, "X", 0), Readout())))
        self.assertTrue(r["rejected"])
        self.assertFalse(sim.decisions)
        self.assertNotIn("readout", r)
        self.assertNotIn("mid", r)
