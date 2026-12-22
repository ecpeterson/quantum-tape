"""Keep a full-duration walking Bell contact inside two adjacent panels."""

from collections import defaultdict
from itertools import product
import unittest

from php.walk_circuit import _flows, checks, data_sites, logical_sites
from php.walk_lake_rect import WEST, Sampler, _plan
from php.walk_lake_shuttle import west_template
from tests.test_walk_lake_loop_bell import HAVE, _score_bell


class WestTemplateTests(unittest.TestCase):
    def test_independent_signed_flows(self):
        # Recompute the signed maps by propagating Paulis through the
        # physical CX layers, independent of the rotated flow tables.
        for d, shape, dy in product((3, 5, 7, 9), ("single", "vertical", "horizontal"), (1, -1)):
            with self.subTest(d=d, shape=shape, dy=dy):
                h = 2 * d + 1 if shape == "vertical" else d
                w = 2 * d + 1 if shape == "horizontal" else d
                g = west_template(h, w, dy)

                def moved(points):
                    return frozenset((x - 1, y + dy) for x, y in points)

                old = checks(h, width=w)
                data = data_sites(h, width=w)
                self.assertEqual(g.contract.keys(), old.keys())
                self.assertEqual(g.expand.keys(), moved(old))
                self.assertEqual(g.measure.keys(), (data | g.reset.keys()) - moved(data))
                for layer in g.cx:
                    self.assertEqual(2 * len(layer), len({q for pair in layer for q in pair}))
                    for (x, y), (u, v) in layer:
                        self.assertEqual((abs(x - u), abs(y - v)), (1, 1))

                for basis in "XZ":
                    propagate, parity = _flows(basis, g.cx, g.reset, moved(data))
                    for q, (letter, sites) in old.items():
                        if letter != basis:
                            continue
                        (shifted,) = moved([q])
                        self.assertEqual(g.contract[q], propagate(sites | {q}))
                        self.assertEqual(g.expand[shifted], parity(moved(sites)))
                        for r in g.contract[q] | g.expand[shifted]:
                            self.assertEqual(g.measure[r], basis)
                    for label in g.observable:
                        if label[0] != basis:
                            continue
                        line = logical_sites(h, label, width=w)
                        self.assertEqual(g.observable[label], parity(propagate(line) ^ moved(line)))
                    if shape == "vertical" and basis == "X":
                        lower = {(x, y + 2 * d + 2) for x, y in logical_sites(d, "X")}
                        taps = {q for q in lower if g.measure.get(q) == "X"}
                        self.assertEqual(taps, parity(propagate(lower) ^ moved(lower)))

    def test_westbound_noise_uses_both_half_steps(self):
        # At p=1 every active location, including every idle, emits a fault.
        for t, n in ((0, 5), (1, 4), (3, 1)):
            sampler = Sampler(3, 1, seed=5, idle=1)
            got = [(k, f.layer, f.op, f.sites) for k, f in
                   sampler.batch(t, n, "vertical", join=True, split=True, west=True)]
            expected = []
            for k in range(t, t + n):
                plan = _plan(3, "vertical", WEST + k % 2, None, None, k == t, k == t + n - 1)
                expected.extend((k, *loc) for loc in plan.locations)
            self.assertEqual(got, expected)
        with self.assertRaisesRegex(ValueError, "parked"):
            sampler.sample(0, stationary=True, west=True)


@unittest.skipUnless(HAVE, "walking dependencies")
class ShuttleBellTests(unittest.TestCase):
    def test_long_contact(self):
        for d, basis in product((3, 5, 7), "XZ"):
            with self.subTest(d=d, basis=basis):
                self._check(d, basis)

    def _check(self, d, basis):
        import stim
        from php.walk_lake_patient import Calendar

        p = 2 * d + 2
        lengths = (8, 9)
        duration = Calendar.scaled(d).slot if d == 7 else 4 * p + 4
        start, stop = 2, 2 + duration
        end = stop + 2
        if d == 7:
            self.assertEqual(duration, 328)
        edges = set()
        neighbors = defaultdict(set)

        def position(t):
            # The unrolled clock visits a pitch boundary at the join.
            # Sweep repeatedly between the two panels, then continue east.
            if t < start:
                return t
            x = (min(t, stop) - start) % (2 * p)
            return start + min(x, 2 * p - x) + max(0, t - stop)

        def place(i, t, x, y):
            return i, (position(t) - start + x) % (lengths[i] * p), y + t % 2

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
                edges.add((x, u))

        circuit, ids = _score_bell(
            d, basis, start, stop, end, place, check_edge, position=position
        )
        self.assertEqual(max(map(len, neighbors.values())), 4)
        self.assertEqual(len(edges), 4 * d + 1)
        self.assertEqual({min(edge) for edge in edges}, set(range(1, 4 * d + 2)))
        detectors, signs = circuit.reference_detector_and_observable_signs()
        self.assertFalse(detectors.any())
        self.assertEqual(signs.tolist(), [False])

        # After the split, a logical flip on either half toggles the Bell
        # sign without detection. The pair of flips cancels.
        regions = circuit.detecting_regions(ticks=[6 * stop])
        opposite = "Z" if basis == "X" else "X"
        probes = []
        for i in (0, 1):
            probe = stim.PauliString(circuit.num_qubits)
            for x, y in logical_sites(d, opposite):
                probe[ids[place(i, stop, x, y)]] = opposite
            probes.append(probe)
        a, b = probes
        logical = {stim.target_logical_observable_id(0)}
        for probe, expected in ((a, logical), (b, logical), (a * b, set())):
            flips = {target for target, r in regions.items()
                     if 6 * stop in r and not r[6 * stop].commutes(probe)}
            self.assertEqual(flips, expected)
        dem = circuit.detector_error_model(decompose_errors=True)
        self.assertEqual(len(dem.shortest_graphlike_error()), d)
