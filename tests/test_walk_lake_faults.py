"""Raw circuit fixtures for checks crossing a changing surgery boundary."""

import unittest
from collections import Counter
from importlib.util import find_spec
from itertools import pairwise

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class SingleFaultTests(unittest.TestCase):
    def test_intact_narrow_against_physical_locations(self):
        from php.walk_dual import sheet
        from php.walk_faults import slab
        from php.walk_lake_faults import single_faults

        key = ("NARROW", False, "")
        c = slab(3, key, 0.001, 0.0001)
        g = sheet(3, key)
        actual = list(single_faults(3))
        self.assertEqual(
            Counter(len(hits) for hits, _ in actual),
            {1: 2589, 2: 11590, 3: 12750, 4: 9266},
        )
        self.assertEqual(sum(h[0] < len(g.incoming) for h, _ in actual), 554)
        self.assertEqual(sum(h[-1] >= g.n for h, _ in actual), 540)
        # Check each intact effect against a single physical gate fault.
        expected = set()
        for error in c.explain_detector_error_model_errors(
            reduce_to_one_representative_error=True
        ):
            self.assertTrue(error.circuit_error_locations)
            terms = [t.dem_target for t in error.dem_error_terms]
            hits = tuple(sorted(t.val for t in terms if t.is_relative_detector_id()))
            mask = sum(1 << t.val for t in terms if t.is_logical_observable_id())
            expected.add((hits, mask))
        self.assertEqual(len(actual), len(expected))
        self.assertEqual(set(actual), expected)


@unittest.skipUnless(HAVE, "walking dependencies")
class ResetChainTests(unittest.TestCase):
    def test_original_obstruction_and_extension(self):
        from php.walk_lake_faults import reset_chain

        case = reset_chain(7)
        self.assertEqual(case.vertices, (2352, 2648, 2944, 3240))
        self.assertEqual(case.hits, (2352, 3240))
        self.assertEqual(case.positions, ((8, 4, 0), (11, 4, 0)))
        self.assertEqual(case.faults, ((49, 8), (55, 64), (61, 9)))
        self.assertEqual(case.basis, "Z")
        self.assertEqual(case.actual, 0)
        self.assertEqual(reset_chain(7, span=4).vertices[1:], case.vertices)

    def test_translations_and_handoffs(self):
        from php.walk_dual import sheet
        from php.walk_lake_faults import reset_chains

        g = sheet(7, ("NARROW", False, ""))
        internal = set(reset_chains(7))
        cases = list(reset_chains(7, cross=True))
        self.assertEqual(len(set(cases)), 840)
        self.assertEqual(Counter(c.basis for c in internal), {"X": 192, "Z": 216})
        self.assertEqual(Counter(c.actual for c in cases), {0: 768, 16: 72})
        for c in cases:
            (t, x, y), end = c.positions
            self.assertEqual(end, (t + 3, x, y))
            self.assertEqual(c in internal, 7 <= t and t + 3 < 14)
            self.assertLess(t, 14)
            self.assertGreaterEqual(t + 3, 7)
            for j, v in enumerate(c.vertices):
                self.assertEqual(g.pos[v], (t + j, x, y))
            self.assertEqual(
                tuple(g.near[u][v] for u, v in pairwise(c.vertices)), c.masks
            )

    def test_signed_chain_against_unmodified_circuit(self):
        import stim

        from php.walk_faults import slab
        from php.walk_lake_faults import reset_chains

        case = next(
            c for c in reset_chains(7, cross=True) if c.positions[0] == (4, 1, 1)
        )
        self.assertEqual(case.masks, (0, 0, 16))
        self.assertEqual(case.actual, 1 << 4)
        query = stim.DetectorErrorModel(
            "error(1) D1155 D1451\nerror(1) D1451 D1747\nerror(1) D1747 D2043 L4"
        )
        c = slab(7, ("NARROW", False, ""), 0.001, 0.0001)
        locations = set()
        for error in c.explain_detector_error_model_errors(dem_filter=query):
            for loc in error.circuit_error_locations:
                if loc.instruction_targets.gate == "X_ERROR":
                    (flip,) = loc.flipped_pauli_product
                    locations.add((loc.tick_offset, flip.gate_target.value))
        self.assertEqual(case.vertices, (1155, 1451, 1747, 2043))
        self.assertEqual(case.faults, ((25, 115), (31, 171), (37, 116)))
        self.assertTrue(set(case.faults) <= locations)

    def test_invalid_requests(self):
        from php.walk_lake_faults import reset_chains

        for kwargs in ({"span": 0}, {"span": 8}, {"template": "ROUTE"}):
            with self.assertRaises(ValueError):
                list(reset_chains(7, **kwargs))
