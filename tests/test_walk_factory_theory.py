"""Cross-check the binary error map against an independent state-vector evolution."""
from fractions import Fraction
from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("numpy"), "walking dependencies")
class FactoryProofTests(unittest.TestCase):
    def test_phase_formula(self):
        from php.walk_factory_theory import phase_only, MASKS
        q, success, bad = phase_only(7, Fraction(1, 32))
        distribution = [Fraction(1)] + [Fraction(0)]*31
        for label in MASKS:
            distribution = [(1-q)*p + q*distribution[i ^ label]
                            for i, p in enumerate(distribution)]
        self.assertEqual((success, bad), (sum(distribution[:2]), distribution[1]))

    def test_route_bursts(self):
        from php.walk_factory_theory import report
        data = report()
        self.assertEqual(data["single_bad_count"], 0)
        self.assertEqual((data["pair_bad_count"], data["pair_count"]), (7, 105))
        first = data["first_bad_pair"]
        self.assertEqual(first["laps"], [10, 18])
        self.assertEqual(first["inverted"], [5, 8, 11, 12, 14])
        self.assertEqual(first["amplitudes_over_16"], [[0, 4], [-4, 0]])
        self.assertEqual((first["acceptance"], first["accepted_infidelity"]),
                         ("1/16", "1/32"))

    def test_resource_support(self):
        from php.walk_factory_theory import MASKS, Signature, mass, odd_circuits
        from itertools import combinations, product
        self.assertEqual(odd_circuits(), {3: 35, 5: 168})
        self.assertEqual({p >> 1 for p in MASKS}, set(range(1, 16)))
        self.assertTrue(all(p.bit_count() % 2 for p in MASKS))
        for i, j in combinations(range(15), 2):
            for a, b in product(range(4), repeat=2):
                s = Signature((a & 1) << i | (b & 1) << j,
                              (a >> 1)*MASKS[i] ^ (b >> 1)*MASKS[j], 0)
                for branch in (0, 1 << i, 1 << j, (1 << i) | (1 << j)):
                    self.assertEqual(mass(s, branch)[1], 0)
        self.assertEqual(mass(Signature(0, 1, 0), 0), (1, 1))
        self.assertEqual(mass(Signature(0, 0, 1), 0), (1, Fraction(1, 2)))

    def test_against_logical_batch(self):
        import numpy as np
        from php.walk_factory_theory import canonical, mass, signature
        from php.walk_logical import LogicalBatch
        from php.walk_program import early_y_program

        class SelectAcceptance:
            # Ask the existing Born sampler for the accepting outcome when
            # it has positive probability. Its CDF is in raw readout order.
            def random(self, size):
                return self.draw

        class ConditionalBatch(LogicalBatch):
            def _project(self, physical, decoded):
                signs = (physical[:, 10:14] ^ decoded[:, 10:14]) @ (1 << np.arange(4))
                target = signs ^ (self.z >> 1)
                state = np.exp(1j * np.pi/4 * self._phase).reshape(self.shots, 16, 2)
                walsh = np.array([[(-1)**(i & j).bit_count() for i in range(16)]
                                  for j in range(16)])
                p = (np.abs(walsh @ state)**2).sum(axis=2)/512
                p = np.take_along_axis(p, (self._true_z[:, None] >> 1) ^ np.arange(16), axis=1)
                self.prob = p[np.arange(self.shots), target]
                self._rng = SelectAcceptance()
                self._rng.draw = np.where(self.prob > 1e-12,
                                          (p * (np.arange(16) < target[:, None])).sum(axis=1)
                                          + self.prob / 2, .5)
                super()._project(physical, decoded)

        n = 512
        batch = ConditionalBatch(n)
        rng = np.random.default_rng(7795)
        packets = [[] for _ in range(n)]
        branches = np.zeros(n, dtype=int)
        i = 0
        for lap in early_y_program():
            name = "T+Y" if lap.name == "T" else lap.name
            raw = rng.integers(2, size=(2, n, 14), dtype=np.uint8)
            # Circuit signatures already fold b and x into their recipient.
            if name != "CHECK":
                raw[:, :, 11:13] = 0
            if name in ("CHECK", "WAIT", "EXIT"):
                raw[:, :, [1, 2, 3, 4, 6, 7, 8, 9]] = 0
            delta = (raw[0] ^ raw[1]) @ (1 << np.arange(14))
            for row, m in zip(packets, delta, strict=True):
                row.append(int(m))
            batch.apply(name, *raw)
            if name == "T+Y":
                branches |= batch.need_s.astype(int) << i
                i += 1
        self.assertEqual(i, 15)
        for j, (row, branch) in enumerate(zip(packets, branches, strict=True)):
            s = signature(row, int(branch))
            self.assertEqual(s.selector.bit_count(), batch.wrong_s[j])
            prob, bad = mass(s, int(branch))
            first = canonical(s, int(branch))
            self.assertEqual(mass(first, int(branch)), (prob, bad))
            self.assertAlmostEqual(float(prob), batch.prob[j])
            if prob:
                self.assertEqual(batch.checks[j], 0)
                self.assertAlmostEqual(1-float(bad/prob), batch.fidelity[j])
