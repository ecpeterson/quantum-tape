"""Independent checks of the auction, local exchange and end-to-end drive."""

import unittest
from importlib.util import find_spec
from shutil import which
from unittest.mock import patch

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    import pymatching

    from php.walk_blind import verify
    from php.walk_noisy import attempt
    from php.walk_offers import LocalMachine, LocalWalkingMachine, Offers
    from php.walk_pressure import requests
    from php.walk_seed_effect import seed_effect


@unittest.skipUnless(HAVE, "requires walk dependencies")
class SeedTests(unittest.TestCase):
    def test_reference_clock_and_message_priority(self):
        from php.walk_ca import _step
        from php.walk_slices import depth

        # The authors load the first sample before the first split.
        self.assertEqual([t for t in range(13) if depth(5, True).splitting(t)], [1, 11])
        self.assertEqual([t for t in range(13) if depth(5).splitting(t)], [0, 10])
        # Three packed shots with younger left, equal, and younger down.
        left, down = (1, 1), (2, 0)
        state = [{(2, 1): {0: 7}}, {left: {0: 1, 1: 6}}, {}, {down: {0: 4, 1: 3}}]
        for limit, prefer, expected in [
            (4, True, {left: 3, down: 4}),
            (4, False, {left: 7}),
            (None, True, {left: 7}),
        ]:
            fields, _, _ = _step(state, {}, 5, False, limit, False, prefer)
            self.assertEqual({q: sum(ages.values()) for q, ages in fields[0].items()}, expected)

    def test_memory_drift(self):
        from php.walk_ca import SeamCA
        from php.walk_memory_ca import ClearingCA

        # A lone charge to the right of the central cut can stay
        # pinned by the copy of its own message in the untimed layer.
        old, new = SeamCA(5, 100), ClearingCA(5, 100)
        for t in range(80):
            for decoder in old, new:
                decoder.push({(3, 1): 1} if t == 1 else {})
        self.assertTrue(old.layers[1][0])
        self.assertEqual(old.sign, 0)
        self.assertFalse(any(layer[0] for layer in new.layers))
        self.assertEqual(new.sign, 1)

    def test_seed(self):
        r = seed_effect(5)
        self.assertEqual(r["qubit"], 75)
        self.assertEqual(len(r["cases"]), 30)
        self.assertEqual({x["nonzero_syndrome"] for x in r["cases"]}, set(range(1, 16)))
        for x in r["cases"]:
            self.assertEqual(x["acceptance"], 0.5)
            self.assertEqual(x["fidelity"], 1)


@unittest.skipUnless(HAVE and which("c++"), "requires walk dependencies and a C++ compiler")
class OfferTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Every fault ID is a unit vector on a distinct edge. The chosen
        # XOR then exposes the full proposed physical chain to the test.
        m = pymatching.Matching()
        cls.n = 12
        for u in range(cls.n):
            m.add_boundary_edge(u, weight=4 + (u % 2), fault_ids=u)
        tag = cls.n
        for u in range(cls.n):
            for v in range(u):
                m.add_edge(u, v, weight=1 + (u + 2 * v) % 5, fault_ids=tag)
                tag += 1
        cls.graph = m

    def test_all_syndromes_and_improvement(self):
        m = self.graph
        rows = np.arange(1 << self.n)[:, None]
        ds = ((rows >> np.arange(self.n)) & 1).astype(np.uint8)
        # Radius one with these priors means exact cost of every
        # termination and direct path is its edge weight (ties included).
        before = Offers(m, 1, refine=0)
        after = Offers(m, 1, refine=2)
        a = before.decode_batch(ds)
        b, choices = after.decode_batch(ds, trace=True)
        incidence = np.zeros((m.num_fault_ids, self.n), np.uint8)
        for u, v, data in m.edges():
            (i,) = data["fault_ids"]
            incidence[i, u] = 1
            if v is not None:
                incidence[i, v] = 1
        for result in (a, b):
            np.testing.assert_array_equal((result @ incidence) & 1, ds)
        # Compare savings in the actual precomputed candidate metric.
        gain = {(i, j): int(g) for i, j, g, *_ in after.arcs()}

        def scores(rows):
            return np.array(
                [sum(gain[i, j] for i, j in row if j is not None and i < j) for row in rows]
            )

        x = scores(before.decode_batch(ds, trace=True)[1])
        y = scores(choices)
        self.assertTrue(np.all(y >= x))
        self.assertTrue(np.any(y > x))
        self.assertGreater(after.stats[1], 0)
        for row in choices:
            peers = dict(row)
            self.assertTrue(all(j is None or peers[j] == i for i, j in row))

    def test_shortcut_causality_and_labels(self):
        g = pymatching.Matching()
        for i in range(12):
            g.add_boundary_edge(i, weight=8, fault_ids=20 + i)
            if i:
                g.add_edge(i - 1, i, weight=1, fault_ids=i)
        t = Offers(g, 3)
        paths = t.arcs()
        self.assertEqual(len(paths), t.links)
        np.testing.assert_array_equal(t.routes(), paths[:, :2])
        labels = t.labels()
        for i, j, gain, cost, label in paths:
            self.assertTrue(1 <= abs(i - j) <= 3)
            self.assertEqual(cost, 32 * abs(i - j))
            self.assertEqual(gain + cost, 16 * 32)
            self.assertEqual(
                labels[label], sum(1 << k for k in range(min(i, j) + 1, max(i, j) + 1))
            )
        self.assertEqual([labels[k] for k in t.terminations()], [1 << (i + 20) for i in range(12)])

    def test_finite_reach(self):
        from php.walk_range import witness

        case = witness()
        self.assertEqual(len(case["hits"]), 2)
        self.assertEqual(case["matching_flips"], [])
        self.assertEqual(case["local"]["3"]["logical_flips"], [0])
        self.assertEqual(case["local"]["4"]["logical_flips"], [])
        self.assertEqual(case["cells"], [(8, 0, 4), (4, 0, 4)])
        self.assertEqual(len(case["streaming"]), 9)
        for name, row in case["streaming"].items():
            self.assertFalse(row["residual"], name)
            self.assertEqual(row["logical_flips"], [0] if "filtered" in name else [], name)
        for r, paired in (("3", False), ("4", True)):
            mates = dict(case["local"][r]["chosen"])
            a, b = case["hits"]
            self.assertEqual(mates, {a: b if paired else None, b: a if paired else None})

    def test_no_runtime_matcher(self):
        # Graph extraction is permitted. Running a matching decoder, even
        # for a flagged T or the scored receiver, would fail this test.
        with (
            patch.object(pymatching.Matching, "decode", side_effect=AssertionError),
            patch.object(pymatching.Matching, "decode_batch", side_effect=AssertionError),
        ):
            engine = LocalWalkingMachine(3, 0.0001, 0.00001, 420, raw=True)
            seq = requests(3, 22)
            r = attempt(engine, 8, 420, 0.001, capture=True, requests=seq)
            self.assertEqual(r["head"]["decisions"], 120)
            self.assertEqual(r["laps"], 140)
            self.assertEqual(len(verify(r, engine, requests=seq)), 140)

    def test_noiseless(self):
        g = LocalMachine(3, 0, 0, 311)
        r = attempt(g, 16, 311)
        self.assertEqual(r["perfect"], 16)
        self.assertEqual(r["events"], 0)
