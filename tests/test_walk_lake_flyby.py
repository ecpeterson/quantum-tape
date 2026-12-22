"""A moving XX joint on adjacent main strips crossing a two-pitch aperture."""

import unittest
from collections import defaultdict
from itertools import product

from php.walk_circuit import logical_sites
from tests.test_walk_lake_loop_bell import HAVE, _score_bell


@unittest.skipUnless(HAVE, "walking dependencies")
class FlybyTests(unittest.TestCase):
    def test_direct_bell_signs_and_graphlike_distance(self):
        for d, basis in product((3, 5, 7), "XZ"):
            with self.subTest(d=d, basis=basis):
                self._check(d, basis)

    def _check(self, d, basis):
        import stim

        p = 2 * d + 2
        lengths, columns = (8, 9), (6, 5)  # Physical home panels of W5 and D5.
        # At global round 58P both left edges reach physical column zero.
        # Two prep rounds, one pitch joined, then walk past both wraps.
        start = 2
        birth = 58 * p - start
        stop, end = start + p, start + 9 * p + 4
        neighbors = defaultdict(set)
        aperture = set()

        def place(i, t, x, y):
            n = birth + t
            return i, (columns[i] * p + n + x) % (lengths[i] * p), y + n % 2

        def check_edge(t, a, b):
            neighbors[a].add(b)
            neighbors[b].add(a)
            (i, x, y), (j, u, v) = a, b
            if i == j:
                self.assertIn(abs(x - u), (1, lengths[i] * p - 1))
                self.assertEqual(abs(y - v), 1)
            else:
                self.assertTrue(start <= t < stop)
                self.assertEqual((y, v), (p - 1, 0))
                self.assertEqual(abs(x - u), 1)
                self.assertTrue(0 <= x < 2 * p and 0 <= u < 2 * p)
                aperture.add((x, u))

        circuit, ids = _score_bell(d, basis, start, stop, end, place, check_edge)
        self.assertEqual(max(map(len, neighbors.values())), 4)
        self.assertEqual(len(aperture), 4 * d)
        self.assertEqual({min(edge) for edge in aperture}, set(range(1, 4 * d + 1)))

        detectors, signs = circuit.reference_detector_and_observable_signs()
        self.assertFalse(detectors.any())
        self.assertEqual(signs.tolist(), [False])

        # Reconstruct the logical lines from the independent absolute clocks.
        # Test the split, the first strip's return, then the second's return.
        opposite = "Z" if basis == "X" else "X"
        cuts = (stop, start + 8 * p, start + 9 * p)
        # A single backward pass checks every Pauli probe against the
        # detectors and the signed observable over both full revolutions.
        regions = circuit.detecting_regions(ticks=[6 * at for at in cuts])
        for at in cuts:
            probes = []
            for i, (k, n) in enumerate(zip(columns, lengths)):
                line = logical_sites(d, opposite, birth + at, offset=k * p, circumference=n * p)
                probe = stim.PauliString(circuit.num_qubits)
                for x, y in line:
                    probe[ids[i, x, y]] = opposite
                probes.append(probe)
            logical = {stim.target_logical_observable_id(0)}
            a, b = probes
            for probe, expected in ((a, logical), (b, logical), (a * b, set())):
                flips = {
                    target for target, r in regions.items()
                    if 6 * at in r and not r[6 * at].commutes(probe)
                }
                self.assertEqual(flips, expected)
        dem = circuit.detector_error_model(decompose_errors=True)
        self.assertEqual(len(dem.shortest_graphlike_error()), d)
