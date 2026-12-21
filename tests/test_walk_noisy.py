"""Tests at the quantum channels, guard and full digital boundary."""

import unittest
from importlib.util import find_spec
from itertools import product
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    import pymatching

    from php.walk_faults import augmented, slab
    from php.walk_graph import (
        ComponentMachine,
        Graph,
        GraphMachine,
        GuardedMachine,
        WalkingMachine,
    )
    from php.walk_noisy import Machine, attempt
    from php.walk_processor import run, windows


@unittest.skipUnless(HAVE, "needs optional walk packages")
class NoisyTests(unittest.TestCase):
    def test_all_cuts(self):
        m = Machine(3, 0.001, 0.0001, 1)
        self.assertEqual(len(windows()), 18)
        for key, following in windows():
            c = slab(3, key, 0, 0)
            det, obs = c.compile_detector_sampler(seed=3).sample(4, separate_observables=True)
            self.assertFalse(det.any())
            self.assertFalse(obs.any())
            g = augmented(3, key, following, 0.0001, 0.00001, 3)
            _, no, _ = m.geometry(key)
            more = m.geometry(following)[2] if following else 0
            self.assertEqual(g.num_detectors, c.num_detectors - no + more)
            dem = g.detector_error_model(decompose_errors=True)
            self.assertGreater(dem.num_errors, 0)
            if no:
                self.assertEqual(dem.num_observables, 14 + no)

    def test_idle_noise_and_seed(self):
        key = ("T", False, "")
        c = slab(3, key, p=0, idle=0.001)
        self.assertIn("DEPOLARIZE1", str(c))
        self.assertNotIn("DEPOLARIZE2", str(c))
        self.assertGreater(c.detector_error_model().num_errors, 0)
        with self.assertRaises(ValueError):
            slab(3, key, p=-1)
        clean = Machine(3, 0, 0, 3)
        poisoned = attempt(clean, shots=8, seed=3, raw_p=1)
        self.assertEqual(poisoned["raw_faults"], 120)
        self.assertEqual(poisoned["orthogonal"], 8)
        self.assertEqual(poisoned["events"], 0)

    def test_certificate_on_all_patterns(self):
        m = pymatching.Matching()
        for v in range(8):
            m.add_boundary_edge(v, weight=1 + 0.3 * (v % 4), fault_ids=v)
            m.add_edge(v, (v + 1) % 8, weight=1.1 + 0.27 * (v % 5), fault_ids=8 + v)
        g = Graph(m)
        found = 0
        for hits in product((0, 1), repeat=8):
            ids = np.flatnonzero(hits).tolist()
            mask = g.certified(ids)
            if mask is not None:
                found += 1
                self.assertEqual(mask, g.correct(ids))
                self.assertEqual(
                    mask, sum(int(x) << j for j, x in enumerate(m.decode(np.array(hits))))
                )
        self.assertGreater(found, 10)
        self.assertLess(found, 250)

    def test_guarded_windows(self):
        # Compare both packet and all outgoing endpoints to the same
        # weighted matcher. No physical outcome or fault label is needed.
        g = GuardedMachine(3, 0.0001, 0.00001, 8, check=True)
        split = ComponentMachine(3, g.p, g.idle, 8, check=True)
        for target in [("T", False, ""), ("WAIT", True, "T")]:
            following = ("WAIT", True, "T") if target[0] == "T" else ("S", False, "")
            c = augmented(3, target, following, g.p, g.idle, 3)
            ds, _ = c.compile_detector_sampler(seed=52).sample(256, separate_observables=True)
            n = g.geometry(target)[1]
            np.testing.assert_array_equal(
                g.decode(target, following, ds, n), split.decode(target, following, ds, n)
            )
        self.assertGreater(g.certified, 0)
        self.assertLess(g.certified, g.calls)
        self.assertEqual(split.certified, g.certified)
        self.assertGreater(split.sent, 0)
        self.assertLess(split.sent, g.sent)

    @unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
    def test_walking_t_controller(self):
        from php.walk_blind import verify

        g = WalkingMachine(3, 0.001, 0.0001, 432, raw=True, check=True)
        r = attempt(g, shots=1, seed=432, raw_p=0.001, capture=True)
        self.assertEqual(r["head"]["decisions"], 15)
        self.assertEqual(len(verify(r, g)), 124)
        with TemporaryDirectory() as tmp:
            summary = run(r, Path(tmp), fast=64)
            self.assertTrue(summary["walking"] and summary["assisted"])
            self.assertLess(summary["max_cycles"], summary["budget"])

    @unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
    def test_measurement_to_controller(self):
        g = GraphMachine(3, 0.0001, 0.00001, 420, True)
        r = attempt(g, shots=4, seed=420, capture=True)
        with TemporaryDirectory() as tmp:
            summary = run(r, Path(tmp), fast=12)
            self.assertEqual(summary["laps"], 124)
            self.assertLess(summary["max_cycles"], summary["budget"])
            self.assertEqual(summary["reply"][1], str(int(r["first"]["accepted"])))
