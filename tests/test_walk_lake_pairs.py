"""Independent circuit injection for the two-fault failure in the rotated memory."""

import shutil
import unittest
from importlib.util import find_spec

HAVE = find_spec("stim") and find_spec("pymatching") and shutil.which("c++")
if HAVE:
    import numpy as np
    import stim

    from php.walk_bridge import bridge
    from php.walk_faults import _wire
    from php.walk_lake_pairs import D, audit, witness


@unittest.skipUnless(HAVE, "needs optional walk packages and C++")
class PairTests(unittest.TestCase):
    def test_witness(self):
        case = witness()
        self.assertEqual(case["changes"][-1], {"t": 11, "layer_x_y": [], "cut": 1})
        sites = [_wire(D, q) for q in case["doubled_data_sites"]]
        for walking in (False, True):
            exp = bridge(D, D, 0, walking=walking, noise="phenom")
            fault = stim.Circuit()
            fault.append("X_ERROR", sites, 1)
            self.assertEqual(exp.circuit[0].name, "R")
            circuit = exp.circuit[:1] + fault + exp.circuit[1:]
            det, obs = circuit.compile_detector_sampler().sample(1, separate_observables=True)
            hits = [(t, x + 1, y) for t, x, y in np.argwhere(det.reshape(exp.shape))]
            self.assertEqual(hits, [(0, x, y) for x, y in case["detector_xy"]])
            self.assertEqual(obs[0, 0], case["truth"])

    def test_unordered_pairs(self):
        for rotated, n, wrong, residual in [(False, 536, 0, 4), (True, 560, 48, 157)]:
            row = audit(rotated)
            singles, pairs = row["singles"], row["pairs"]
            self.assertEqual(singles, dict(total=n, failed=0, wrong=0, residual=0, matching=0))
            self.assertEqual(pairs["total"], n * (n - 1) // 2)
            self.assertEqual((pairs["wrong"], pairs["residual"]), (wrong, residual))
            self.assertEqual(pairs["matching"], 0)
            self.assertEqual(pairs["residual_by_kind"]["horizontal+horizontal"], 4)
