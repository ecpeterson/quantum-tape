from importlib.util import find_spec
from itertools import product
import unittest

from php.walk_local_lift import Column, LocalSpace, decode, peel


class LocalLiftTests(unittest.TestCase):
    def test_silent_space(self):
        cols = [Column((0,), frozenset(h), l)
                for h, l in [([1,2,3], 1), ([1,2], 2), ([3], 7), ([], 8)]]
        space = LocalSpace(enumerate(cols))
        self.assertEqual({l for l, _ in space.kernel}, {4, 8})
        self.assertIsNone(space.solve({1}))
        for l, f in space.kernel:
            h, expected = set(), 0
            for i in f:
                h ^= cols[i].detectors
                expected ^= cols[i].label
            self.assertEqual((h, expected), (set(), l))
        self.assertEqual(space.solve([3]), (3, [0,1]))
        self.assertEqual(decode([3], {3:(0,)}, cols, [1], tight=True)[1], [3])

    def test_open_ports(self):
        # An outside hit may never be silently dropped by a truncated row.
        p = [(x,) for x in range(12)]
        cols = [Column(p[x], frozenset([x, x+1]), x == 4) for x in range(11)]
        self.assertEqual(decode([0], p, cols, [1, 8])[1], [0])
        out, left, log = decode([0, 1, 4, 7, 10, 11], p, iter(cols), [1, 8])
        self.assertEqual((out, left), (1, []))
        self.assertEqual([v["scale"] for v in log], [1, 1, 8])

    def test_peeling(self):
        p = [(0,), (1,), (5,), (7,), (8,), (26,)]
        self.assertEqual(peel(p, 1, 3), p[2:5])
        self.assertEqual(peel(p[2:5], 16, 48), [])

    def test_correctable_strings(self):
        # In a chain with distinct boundary colors a local ambiguity needs
        # the entire width. Enumerate every subset of several isolated links.
        pos = [(x,) for x in range(128)]
        cols = [Column((0,), frozenset([0]), 0)] + [
            Column((x,), frozenset([x, x+1]), int(x == 64)) for x in range(127)
        ] + [Column((127,), frozenset([127]), 0)]
        for errors in product(range(2), repeat=6):
            hits, expected = set(), 0
            for i, bit in zip([0, 1, 64, 65, 67, 128], errors, strict=True):
                if bit:
                    hits ^= cols[i].detectors
                    expected ^= cols[i].label
            self.assertEqual(decode(hits, pos, iter(cols), [1, 12])[0:2], (expected, []))

    @unittest.skipUnless(all(find_spec(x) for x in ("stim", "numpy", "pymatching")),
                         "walking dependencies")
    def test_narrow(self):
        from php.walk_signed_distance import audit
        result = audit(5, "NARROW")
        self.assertEqual(result["open_signed_distance"], 5)
        self.assertEqual(result["repair"]["label"], 0)
        self.assertEqual(result["repair"]["silent_generators"], 0)
