"""Independent checks of the local spacetime rule and its physical taps."""

import unittest
from importlib.util import find_spec
from shutil import which

from php.walk_bottom_local import color, memory, neighbors

HAVE = find_spec("numpy") and which("c++")
if HAVE:
    import numpy as np

    from php.walk_stream_fast import decode


class BottomTests(unittest.TestCase):
    def test_colors_are_parallel(self):
        for d in (5, 7, 13):
            for gait in ("walk", "static", "cross", "reports"):
                for t in (0, 1):
                    groups = {}
                    for x in range(1, d):
                        for j in range((x + 1) % 2, d + 1, 2):
                            u = t, x, j
                            one = neighbors(d, gait, u)
                            two = {v for w in one for v in neighbors(d, gait, w)} - one
                            for k, adj in enumerate((one, two)):
                                for v in adj:
                                    if v <= u:
                                        continue
                                    used = groups.setdefault((k, *color(u, v)), set())
                                    self.assertFalse(used.intersection([u, v]))
                                    used.update([u, v])

    @unittest.skipUnless(HAVE, "requires numpy and C++17")
    def test_independent_implementation(self):
        rng = np.random.default_rng(81398)
        for gait in ("reports", "static", "walk", "cross"):
            rule = "reports" if gait == "reports" else "spacetime"
            for d, k, drain, density in (
                (5, 2, 2, 0.06),
                (7, 3, 0, 0.04),
                (7, 5, 30, 0.09),
                (9, 2, 13, 0.11),
                (13, 6, 8, 0.06),
            ):
                data = rng.random((9, d + 1, d - 1, (d + 1) // 2)) < density
                with self.subTest(gait=gait, d=d, k=k):
                    ref = [memory(x, gait, k, drain) for x in data]
                    pred, flag = decode(
                        data,
                        K=k,
                        cleanout=drain,
                        bottom=rule,
                        gait="walk" if gait == "reports" else gait,
                    )
                    np.testing.assert_array_equal(np.array(ref), np.stack((pred, flag), axis=-1))

    @unittest.skipUnless(HAVE, "requires numpy and C++17")
    def test_two_tick_promotion(self):
        phi = np.zeros((2, 1, 8, 5), bool)
        phi[0, 0, 7, 1] = True  # right boundary
        phi[1, 0, 3, 1] = True  # isolated charge gets promoted
        for t in (0, 1, 2):
            pred, flag = decode(phi, cleanout=t, bottom="spacetime")
            np.testing.assert_array_equal(pred, [t == 2, False])
            np.testing.assert_array_equal(flag, [t != 2, True])
        with self.assertRaises(ValueError):
            decode(phi, bottom="spacetime", K=1)

    @unittest.skipUnless(
        find_spec("stim") and find_spec("pymatching") and HAVE, "needs walk extras"
    )
    def test_full_sector_topology(self):
        from php.walk_bottom_lap import edges
        from php.walk_lake_path import physical

        for d in (5, 7):
            for stage, gait in (
                ("idle", "walk"),
                ("static_idle", "static"),
                ("rotated", "reports"),
            ):
                exp = physical(d, 0.001, stage)
                ideal = set()
                for t in range(d + 1):
                    for edge, f in edges(d, t, gait):
                        if edge[-1][0] > d:
                            continue
                        ids = tuple(
                            np.ravel_multi_index((k, x - 1, j // 2), exp.shape) for k, x, j in edge
                        )
                        ideal.add((ids, bool(f)))
                signatures = set()
                for op in exp.circuit.detector_error_model():
                    if op.type != "error":
                        continue
                    terms = op.targets_copy()
                    signatures.add(
                        (
                            tuple(v.val for v in terms if v.is_relative_detector_id()),
                            any(v.is_logical_observable_id() for v in terms),
                        )
                    )
                self.assertEqual(ideal, signatures)
