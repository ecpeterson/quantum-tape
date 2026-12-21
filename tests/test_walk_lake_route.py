"""Local rule, signed exits and the time of a moving surgery operation."""

import unittest
from importlib.util import find_spec
from random import Random

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class SeamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_lake_seam import Head

        cls.head = Head(7, 140)

    def test_straddler(self):
        from php.walk_lake_seam import decode

        h = self.head
        witness = next(c for c in h.temporal(4) if h.pos[c[0][0]] == (4, 6, 0))
        self.assertEqual(h.pos[witness[0][1]], (7, 6, 0))
        self.assertEqual(witness[1], 1)
        for mode, wrong, second in (
            ("simultaneous", 1, [147, 2, "split", "new"]),
            ("early_join", 1, [177, 2, "split", "new"]),
            ("no_cap", 0, [17, 1, "arrival", "old"]),
            ("staged", 0, [17, 1, "arrival", "old"]),
        ):
            with self.subTest(mode=mode):
                trace = []
                result = decode(h, [witness], phase=5, mode=mode, trace=trace)
                self.assertEqual(result, (wrong, 0, 0, 0))
                self.assertEqual(trace, [[6, 0, "drift", "old"], second])

    def test_first_and_last_seam_singletons(self):
        from php.walk_lake_seam import decode

        h = self.head
        first, last = (
            [
                ((v,), h.signatures[v,])
                for v in h.bound
                if h.pos[v][0] == t and h.pos[v][1] not in (1, 14)
            ]
            for t in (8, 146)
        )
        self.assertEqual((len(first), len(last)), (15, 15))
        for phase in range(10):
            for mode in ("staged", "no_cap", "early_join", "simultaneous"):
                expected = (
                    (1 << 15) - 1 if mode in ("early_join", "simultaneous") else 0
                )
                result = decode(h, first + last, phase=phase, mode=mode)
                self.assertEqual(result, (expected, 0, 0, 0))

    def test_cap_repairs_single_fault(self):
        from php.walk_lake_seam import Head, decode

        h = Head(7, 42)
        hits = (764, 859)
        self.assertEqual([h.pos[v] for v in hits], [(8, 6, 6), (9, 5, 5)])
        cases = [(hits, h.signatures[hits])]
        for mode, expected, second in (
            ("no_cap", (1, 0, 0, 0), [58, 2, "split", "new"]),
            ("staged", (0, 0, 0, 1), [30, 3, "cap", "old"]),
        ):
            trace = []
            result = decode(
                h, cases, timers=(3, 6, 12), phase=2, mode=mode, trace=trace
            )
            self.assertEqual(result, expected)
            self.assertEqual(trace, [[11, 1, "arrival", "old"], second])

    def test_cap_absorbs_or_rejects(self):
        from php.walk_lake_route_trials import early_cases
        from php.walk_lake_seam import Head, decode

        h = Head(7, 28)
        cases = early_cases(h)
        self.assertEqual(len(cases), 248)
        timers = (2, 4, 8)
        for phase, count in ((1, 16), (2, 24)):
            params = {"timers": timers, "phase": phase}
            wrong, busy, rejected, cap = decode(h, cases, **params)
            self.assertEqual((wrong, busy, rejected), (0, 0, 0))
            self.assertEqual(cap.bit_count(), count)
            self.assertEqual(decode(h, cases, mode="no_cap", **params), (cap, 0, 0, 0))
        wrong, busy, rejected, _ = decode(
            h, h.signatures.items(), timers=timers, phase=5
        )
        self.assertEqual((wrong & ~rejected, busy, rejected.bit_count()), (0, 0, 21))
        with self.assertRaisesRegex(ValueError, "split precedes"):
            decode(h, [])


@unittest.skipUnless(HAVE, "walking dependencies")
class PackedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_lake_route import geometry

        cls.geo = geometry(7)

    def test_witness_in_one_cell(self):
        from php.walk_lake_faults import reset_chain
        from php.walk_lake_route import batch

        case = reset_chain(7)
        geo = self.geo
        self.assertEqual(geo.site[2352], geo.site[3240])
        self.assertEqual(geo.components, 6)
        for phase in range(10):
            wrong, busy, ca = batch(geo, [(case.hits, case.actual)], phase=phase)
            self.assertEqual((wrong, busy, ca.reached), (0, 0, [1, 0, 0]))

    def test_controls_on_the_packed_window(self):
        from php.walk_lake_faults import reset_chains
        from php.walk_lake_route import batch

        cases = [(c.hits, c.actual) for c in reset_chains(7, cross=True)]
        for micro, expected in ((False, 16), (True, 32)):
            wrong, busy, _ = batch(self.geo, cases, phase=5, micro=micro)
            self.assertEqual((wrong.bit_count(), busy), (expected, 0))

    def test_rectangular_rule(self):
        """Every cell and wire agrees with the previous rectangular CA."""
        from php.walk_ca import _step
        from php.walk_lake_route import Plane, Route, update

        ca = Route(self.geo)
        plane = Plane(self.geo, ca.layout[0], 8, 0)
        (i, s), j = next(iter(plane.seams.items()))

        def site(q):
            x, y = q
            return (i, s, x, y) if x <= 7 else (j, s, x - 7, y)

        def transform(field):
            return {site(q): a for q, a in field.items()}

        rng = Random(28)
        grid = [(x, y) for x in range(1, 14) for y in range(4)]
        for timer in (10, None):
            fields = [{} for _ in range(4)]
            local = [{} for _ in range(4)]
            for t in range(48):
                extra = t % 3 != 0
                hits = (
                    {}
                    if extra
                    else {q: rng.randrange(1, 256) for q in rng.sample(grid, 6)}
                )
                fields, up, absorbed = _step(fields, hits, 7, True, timer, extra, True)
                local, sent = update(plane, local, transform(hits), timer, extra)
                self.assertEqual(absorbed, 0)
                self.assertEqual(local, list(map(transform, fields)))
                self.assertEqual(sent, transform(up))
