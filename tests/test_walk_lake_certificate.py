"""Boundary weights at physical walking cuts, including negative controls."""

import unittest
from importlib.util import find_spec

HAVE = all(find_spec(pkg) for pkg in ("numpy", "pymatching", "stim"))


@unittest.skipUnless(HAVE, "walking dependencies")
class BoundaryTests(unittest.TestCase):
    def test_both_templates(self):
        from php.walk_lake_certificate import audit

        for args in ((3, 4, 12, 4), (5, 5, 11, 3)):
            d = args[0]
            r = audit(*args)
            # d+1 condensing checks are born at each contact. At each
            # preparation/read half the stabilizers have the other basis.
            self.assertEqual(r["join"], 10 * (d + 1))
            self.assertEqual(r["split"], r["join"])
            self.assertEqual(r["prep"], 8 * (d**2 - 1) // 2)
            self.assertEqual(r["read"], r["prep"])
            self.assertGreater(r["nonzero_terms"], 0)

    def test_bad_output_sign(self):
        from php.walk_lake_certificate import audit
        from php.walk_lake_spaced import _layout

        data = list(_layout(3, 4, 12, 4, css_check=True))
        data[2] = list(data[2])
        data[2][0] += " rec[-1]"
        with self.assertRaisesRegex(ValueError, "boundary mismatch"):
            audit(3, layout=data)

    def test_bad_detector_even_when_its_tap_is_zero(self):
        from php.walk_lake_certificate import audit
        from php.walk_lake_compact import geometry
        from php.walk_lake_spaced import _layout, windows

        args = 3, 4, 12, 4
        data = list(_layout(*args, css_check=True))
        g = geometry(3, windows(*args))
        x, y = data[4][0]
        self.assertEqual(g.phi[g.vertex(0, x // 2, y // 2)], 0)
        lines = data[2] = list(data[2])
        i = next(i for i, line in enumerate(lines) if line.startswith("DETECTOR "))
        lines[i] += " rec[-1]"
        with self.assertRaisesRegex(ValueError, "boundary mismatch"):
            audit(3, layout=data)
