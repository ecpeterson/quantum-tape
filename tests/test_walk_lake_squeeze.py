"""Isolated condensing join, split and vertical contraction."""

import unittest
from importlib.util import find_spec

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_squeeze import audit


@unittest.skipUnless(HAVE, "walking dependencies")
class SqueezeTests(unittest.TestCase):
    def test_exhaustive_vertical_and_horizontal(self):
        for keep in (True, False):
            for phase in range(2):
                for r, h in ((0, 2), (1, 0)):
                    out = audit(
                        r, h, 1, phase=phase, retain_departures=keep, exhaustive=True
                    )
                    self.assertEqual(out["shots"], 1 << 15)
                    self.assertEqual(out["odd"], 1 << 14)
                    self.assertEqual(out["parent"], out["odd"])
                    self.assertLess(out["last_multiple"], out["settle"])
                    self.assertLess(out["last_off"], out["squeeze"])
                    if r and phase == 0:
                        # The final arrival just missed a drift.
                        self.assertEqual(out["last_off"], out["squeeze"] - 1)

    def test_same_inputs_different_absorbers(self):
        for phase in range(3):
            opened, joined, split = (
                audit(period=3, phase=phase, transition=mode)
                for mode in ("open", "join", "split")
            )
            self.assertEqual(opened["odd"], joined["odd"])
            self.assertEqual(opened["odd"], split["odd"])
            self.assertEqual(opened["parent"], opened["odd"])
            self.assertGreater(joined["parent"], 0)
            self.assertEqual(split["parent"], 0)
            self.assertLess(split["last_multiple"], split["squeeze"])

    def test_invalid_trials(self):
        for kwargs in (
            {"period": 1},
            {"phase": 2},
            {"transition": "unknown"},
            {"exhaustive": True},
            {"shots": 0},
        ):
            with self.assertRaises(ValueError):
                audit(**kwargs)
