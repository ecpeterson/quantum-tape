"""Fixed-station GHZ preparation driven by three live decoded signs."""

import unittest
from importlib.util import find_spec
from shutil import which

HAVE = find_spec("stim") and find_spec("pymatching")


@unittest.skipUnless(HAVE, "needs walk extras")
class GHZTests(unittest.TestCase):
    def test_branches_and_x(self):
        from php.walk_carry_ghz import run

        r = run(5, 256, 113)
        first = r["rows"][0]
        self.assertEqual(sum(first["branches"]), 256)
        self.assertGreater(min(first["branches"]), 0)
        self.assertEqual(first["failed_z_or_repeat"], 0)
        self.assertEqual(first["failed_xxx"], 0)
        self.assertLess(r["commits"][0], r["starts"][2])
        self.assertLess(r["commits"][-1], r["terminal"])

    @unittest.skipUnless(which("iverilog") and which("vvp"), "needs Icarus")
    def test_frame_rtl(self):
        from php.walk_carry_ghz_rtl import verify

        paths = verify(5)["branch_and_terminal_z_masks"]
        self.assertEqual([r[0] for r in paths], [0, 1, 2, 3])
        self.assertTrue(all(z in (0, 7) for i, z in paths))
