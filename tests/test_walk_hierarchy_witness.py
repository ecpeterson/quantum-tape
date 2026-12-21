"""Regression for the finite part of the isolated-chart erasure argument."""
import unittest
from importlib.util import find_spec


HAVE = all(find_spec(p) for p in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_hierarchy import Hierarchy, levels
    from php.walk_hierarchy_factory import combine
    from php.walk_hierarchy_witness import _even_lanes, certificate, wider_example


@unittest.skipUnless(HAVE, "walking dependencies")
class IsolatedChartTests(unittest.TestCase):
    def test_patterns(self):
        masks = _even_lanes(16)
        # Read one column at a time using small runs of bytes.
        for i, mask in enumerate(masks[:-1]):
            block = 1 << i
            word = [int(x) for x in f"{mask:032768b}"[::-1]]
            self.assertEqual(word, ([0]*block + [1]*block) * (16384 // block))
        self.assertEqual(sum((m.bit_count() for m in masks)), 16 * 16384)
        p = 0
        for m in masks:
            p ^= m
        self.assertEqual(p, 0)

    def test_kernel(self):
        result = certificate()
        self.assertEqual(result["cases"], 2293760)
        self.assertEqual(result["promotions"], 0)
        maxima = result["last_charge_and_field_by_phase"].values()
        self.assertEqual([max(x) for x in zip(*maxima)], [8, 9])

    def test_width_matters(self):
        self.assertEqual(wider_example()["promotions"], [(-3, 1, 10), (-4, 0, 11)])

    def test_merge_on_first_parent_tick(self):
        # R = S = 2, with an input at depth 96 on either side. The two
        # individual charts are odd, and the combined chart is even.
        a, b = Hierarchy(193), Hierarchy(193)
        for j in range(12):
            a.advance({(96, 0): 1} if not j else {})
            b.advance({(97, 0): 1} if not j else {})
        self.assertTrue(a.pipes[0][0] and b.pipes[0][0])
        combine(a, b)
        for _ in range(23 * 16 + 1):
            busy = a.advance({})
        self.assertEqual((a.cut, busy), (0, 0))
        self.assertTrue(a.reached[1])
        self.assertFalse(any(any(level) for level in a.fields))

    def test_uneven_halves(self):
        for d in range(5, 258, 2):
            layout = levels(d)
            for l, parent in zip(layout, layout[1:]):
                for x in range(1, l.w+1):
                    p = parent.w//2
                    self.assertEqual(l.parent((x, 0))[0]-p-1, (x-l.w//2-1)//2)
                    r = min(x, l.w+1-x)
                    q = l.parent((x, 0))[0]
                    self.assertLessEqual(min(q, parent.w+1-q), 1+r//2)
