"""Readout-only stimuli. Exercise mixed M/MX, MPP probes and shared cuts."""

from importlib.util import find_spec
from types import SimpleNamespace
import unittest
from unittest.mock import patch


HAVE = all(find_spec(pkg) for pkg in ("numpy", "pymatching", "stim"))
if HAVE:
    import stim
    from php import walk_stream_reports as reports


@unittest.skipUnless(HAVE, "requires walking dependencies")
class ReportTests(unittest.TestCase):
    def test_shared_comparison(self):
        first = stim.Circuit("""
            R 0
            M 0
            OBSERVABLE_INCLUDE(0) rec[-1]
            DETECTOR rec[-1]
            MPP Z0
            DETECTOR rec[-2] rec[-1]
        """)
        second = stim.Circuit("""
            MPP Z0
            RX 0
            MX 0
            OBSERVABLE_INCLUDE(3) rec[-1]
            DETECTOR rec[-2] rec[-1]
            MPP X0
            DETECTOR rec[-2] rec[-1]
        """)
        clean = [dict(name=name, rows=[0], corrected=2, raw=2, x=1, z=0)
                 for name in ("INIT", "NARROW", "PARK")]
        group = SimpleNamespace(start=0, stop=1)

        def plan(d, op, source, wait):
            return SimpleNamespace(rounds=[group], incoming=[] if op == "INIT" else [0],
                                   outgoing=[0])

        with patch.object(reports, "_circuit", side_effect=[first, second]*2), \
                patch.object(reports, "_plan", side_effect=plan):
            laps, hits = reports.readout(clean, p=1)
            # The outgoing comparison of the first slab and the incoming
            # comparison of the second both toggle, cancelling at ID 1.
            self.assertEqual(hits, (0, 2))
            self.assertEqual([lap["raw"] for lap in laps], [3, 10, 2])
            self.assertEqual([lap["rows"] for lap in laps], [[1], [1], [0]])
            self.assertEqual([lap["corrected"] for lap in laps], [2]*3)
            self.assertEqual([lap["rows"] for lap in clean], [[0]]*3)
            self.assertEqual(reports.readout(clean, p=0), (clean, ()))
