"""Physical-location accounting and the stationary / walking one-sector graph."""

import unittest
from collections import Counter
from importlib.util import find_spec
from itertools import combinations
from shutil import which

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np

    from php.walk_bottom_circuit import audit, locations, weights
    from php.walk_lake_path import physical


@unittest.skipUnless(HAVE, "needs walk extras")
class CircuitFaults(unittest.TestCase):
    def test_exclusion_per_physical_location(self):
        # 3 equally likely outcomes at one gate, a binary gate and a
        # 15-outcome gate. Signature zero is silent in this sector.
        gates = [
            (0.03, Counter({0: 1, 1: 2})),
            (0.01, Counter({2: 1})),
            (0.15, Counter({1: 7, 3: 8})),
        ]
        single, pairs, a, b = weights(4, gates, 0.15)
        expected = {}
        for i, j in combinations(range(3), 2):
            p, h = gates[i]
            q, g = gates[j]
            r = gates[3 - i - j][0]
            for x in h.elements():
                for y in g.elements():
                    k = tuple(sorted((x, y)))
                    expected.setdefault(k, np.zeros(3))
                    conditional = p * q / (h.total() * g.total())
                    expected[k] += (1, conditional * (1 - r), conditional / 0.15**2)
        self.assertEqual(set(zip(a, b)), set(expected))
        for i, j, data in zip(a, b, pairs):
            np.testing.assert_allclose(data, expected[i, j])
        self.assertEqual(single[0, 0], 1)
        self.assertAlmostEqual(single[0, 1], 0.01 * 0.99 * 0.85)
        self.assertEqual(single[1, 0], 9)

    def test_projected_circuit(self):
        for stage, nsites, noutcomes in (("static_idle", 2898, 21462), ("idle", 3143, 22589)):
            exp = physical(7, 0.001, stage)
            sigs, gates = locations(exp.circuit)
            self.assertEqual(len(gates), nsites)
            self.assertEqual(sum(h.total() for q, h in gates), noutcomes)
            self.assertEqual(len(sigs), 884)
            # All unordered pairs of signatures are realized by distinct
            # physical locations, even identical signature pairs.
            _, pair, a, b = weights(len(sigs), gates, 0.001)
            self.assertEqual(len(pair), 884 * 885 // 2)
            self.assertEqual(np.count_nonzero((a > 0) & (a != b)), 389403)
            self.assertEqual(
                pair[:, 0].sum(), (noutcomes**2 - sum(h.total() ** 2 for _, h in gates)) // 2
            )
            # Independent Poisson-binomial recurrence for the total mass
            # of shots with exactly two failed locations.
            zero, one, two = 1.0, 0.0, 0.0
            for q, h in gates:
                zero, one, two = zero * (1 - q), one * (1 - q) + q * zero, two * (1 - q) + q * one
            self.assertAlmostEqual(pair[:, 1].sum(), two, places=12)
            # Check every physical location's contribution to single-bit
            # marginals via an independent Stim detector error model.
            nde = exp.circuit.num_detectors
            vectors = np.zeros((len(sigs), nde + 1), bool)
            for i, (hits, flip) in enumerate(sigs):
                vectors[i, list(hits)] = True
                vectors[i, -1] = flip
            predicted = np.ones(nde + 1)
            for q, h in gates:
                p = np.zeros(nde + 1)
                for k, m in h.items():
                    p[vectors[k]] += q * m / h.total()
                predicted *= 1 - 2 * p
            actual = np.ones(nde + 1)
            for op in exp.circuit.detector_error_model():
                if op.type == "error":
                    for target in op.targets_copy():
                        actual[nde if target.is_logical_observable_id() else target.val] *= (
                            1 - 2 * op.args_copy()[0]
                        )
            np.testing.assert_allclose(predicted, actual, rtol=1e-11)
            for hits, flip in sigs[1:]:
                t, x, y = np.unravel_index(hits, exp.shape)
                x += 1
                if len(hits) == 1:
                    self.assertEqual(int(x[0]), 6 if flip else 1)
                    continue
                self.assertEqual(len(hits), 2)
                self.assertFalse(flip)
                dx, dy, dt = x[1] - x[0], y[1] - y[0], t[1] - t[0]
                self.assertIn(dt, (0, 1))
                odd = x[0] % 2
                if dt == 0:
                    self.assertEqual(dx, 1)
                    self.assertIn(dy, (0, 1 - 2 * odd))
                else:
                    parity = t[0] % 2 if stage == "idle" else 0
                    self.assertIn(dx, (-1, 0, 1))
                    if dx:
                        self.assertEqual(dy, parity - odd)
                    else:
                        self.assertIn(dy, (0, 2 * parity - 1))

    @unittest.skipUnless(which("c++"), "needs C++17")
    def test_exhaustive_spacetime(self):
        for stage, total in (("static_idle", 230171361), ("idle", 254988097)):
            with self.subTest(stage=stage):
                result = audit(stage, ["spacetime"], threads=2)
                self.assertEqual(result["pairs"]["outcomes"], total)
                row = result["rules"]["spacetime"]
                for kind in ("single_wrong", "single_unfinished", "pair_wrong", "pair_unfinished"):
                    self.assertEqual(row[kind]["signatures"], 0)
                    self.assertEqual(row[kind]["outcomes"], 0)
