"""Off-board timing choices with the existing serial instruction set."""

import unittest
from importlib.util import find_spec
from itertools import product

from php.walk_lake_gallery import compile_examples, interference
from php.walk_lake_program import (
    Parity, TakeT, compile_auto_t, compile_parity_t, pack_sequence, unpack_sequence,
)

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_flyby import _FlybyRun


def encode(job):
    return pack_sequence(op.to_bytes() for op in job)


class CompilerTimingTests(unittest.TestCase):
    def test_opt_in_only(self):
        reference = compile_examples()
        optimized = compile_examples(optimized=True)
        self.assertEqual({k for k in reference if reference[k] != optimized[k]}, {"reuse"})
        self.assertEqual(optimized["reuse"], encode(interference(direct=True, use_copy=True)))
        self.assertEqual((len(reference["reuse"]), len(optimized["reuse"])), (56, 44))
        self.assertNotEqual(optimized["conditional"], optimized["direct-factory"])
        self.assertEqual(compile_auto_t(direct=True), compile_parity_t(direct=True))
        with self.assertRaises(ValueError):
            compile_auto_t(direct=1)
        with self.assertRaises(ValueError):
            interference(use_copy=1)

    def test_target_and_factory_budget(self):
        for target, inverse in product(range(5), (False, True)):
            job = compile_auto_t(target, inverse=inverse, limit=2, direct=True)
            self.assertEqual(unpack_sequence(encode(job)), job)
            self.assertIn(TakeT(2), job)
            self.assertIn(Parity(inverse, direct=True), job)


@unittest.skipUnless(HAVE, "walking dependencies")
class CompilerOperatorTests(unittest.TestCase):
    def check_branch(self, sim, cols, expected, amplitude):
        # One global phase across all coherent inputs. Check every output,
        # including leakage onto scratch wires, with the branch weight intact.
        actual = sim.evolution.corrected_operator()[:, cols]
        factor = np.vdot(expected, actual) / len(cols)
        self.assertAlmostEqual(abs(factor), amplitude)
        np.testing.assert_allclose(actual, factor * expected, rtol=0, atol=1e-12)

    def test_direct_injection_restores_spectators(self):
        for target, inverse in product(range(5), (False, True)):
            with self.subTest(target=target, inverse=inverse):
                job = compile_auto_t(target, inverse=inverse, direct=True)
                sim = _FlybyRun(reverse=False, p=0, seed=3)
                result = sim.execute_sequence(encode(job))
                self.assertTrue(result["released"])
                scratch = sorted(set(range(5)) - {target})[-2:]
                cols = [x for x in range(32) if all(not (x >> q & 1) for q in scratch)]
                expected = np.eye(32, dtype=complex)[:, cols]
                for j, x in enumerate(cols):
                    if x >> target & 1:
                        expected[:, j] *= np.exp((-1 if inverse else 1) * 1j * np.pi / 4)
                self.check_branch(sim, cols, expected, 1 / 4)

    def test_reuse_phase_on_copy(self):
        # T then the inverse phase and the two uncomputations leave H2.
        expected = np.zeros((32, 8), complex)
        expected[:8] = np.kron([[1, 1], [1, -1]], np.eye(4)) / np.sqrt(2)
        durations = {}
        for direct, use_copy in product((False, True), repeat=2):
            with self.subTest(direct=direct, use_copy=use_copy):
                sim = _FlybyRun(reverse=False, p=0, seed=3, input_label=5)
                job = interference(direct=direct, use_copy=use_copy)
                result = sim.execute_sequence(encode(job))
                self.assertTrue(result["released"])
                self.assertEqual([a["syndrome"] for a in sim.attempts], [0, 0])
                self.assertEqual(result["readout"]["value"], 5)
                self.check_branch(sim, list(range(8)), expected, 1 / 4 if direct else 1 / 2)
                durations[direct, use_copy] = result["terminal_tick"]
        for flag in (False, True):
            self.assertLess(durations[True, flag], durations[False, flag])
            self.assertLess(durations[flag, True], durations[flag, False])
