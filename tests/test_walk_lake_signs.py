"""Gauge-invariant NARROW frame checks."""

import unittest
from importlib.util import find_spec
from unittest.mock import patch

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class SignTests(unittest.TestCase):
    def test_packed_faces(self):
        from php.walk_dual import sheet
        from php.walk_lake_route import Geometry
        from php.walk_lake_signs import audit_signs

        geo = Geometry(5, sheet(5, ("NARROW", False, "")))
        masks = audit_signs(geo)
        self.assertEqual(sorted(masks), list("abcdefghijklmnopqr"))
        self.assertEqual(masks["a"], (1 << 6) | (1 << 9))
        self.assertEqual(masks["r"], 1 << 4)
        a, b = geo.contacts[:2]
        for key, message in (
            (("lip", a.a, 1, 1, 1), "a seam lips"),
            (("birth", a.b, 1), "birth face"),
            (("end", b.b, 0), "end face"),
            (("lip", b.b, 1, -1, 0), "c frame mask"),
        ):
            with (
                self.subTest(key=key),
                patch.dict(geo.faces, {key: geo.faces[key] ^ 1}),
                self.assertRaisesRegex(ValueError, message),
            ):
                audit_signs(geo)
