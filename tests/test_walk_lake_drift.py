"""Stationary-memory controls for the outward-drifting hierarchy."""

import unittest
from importlib.util import find_spec

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class DriftTests(unittest.TestCase):
    def test_four_data_idles_at_both_walking_parities(self):
        from php.walk_lake_drift import idle_witness

        for d, t in ((7, 1), (13, 2), (21, 1)):
            trial = idle_witness(d, t)
            self.assertEqual(trial["truth"], 0)
            self.assertEqual(len(set(trial["idle_qubits"])), 4)
            for r in trial["results"]:
                self.assertEqual(r["entries"][0]["x"], [-2, 0, 1, 3])
                self.assertEqual(r["entries"][1]["x"], [-2, 3])
                self.assertEqual(r["exit_parities"], [1, 1])

    def test_row_reduction_tracks_full_charge_paths(self):
        from php.walk_lake_drift import memory_schedule, trajectory

        # Include both a split at the lips and an interior collision.
        for d, timers, fine in ((13, (6,), True), (33, (6,), True), (27, (20,), False)):
            full, row = [
                memory_schedule(d, 5, timers, 2, row=r, fine=fine)
                for r in (False, True)
            ]
            for phase in (0, 1):
                with self.subTest(d=d, phase=phase):
                    a, b = [], []
                    result = trajectory(full, phase, trace=a)
                    self.assertEqual(result, trajectory(row, phase, trace=b))
                    self.assertEqual(a, b)
                    self.assertEqual(
                        result["status"], "opposite_exits" if fine else "neutral"
                    )

    def test_omitting_the_middle_edge_leaves_the_same_residual(self):
        from php.walk_lake_drift import memory_schedule
        from php.walk_lake_overlap import Decoder

        # A chain spanning u=4..9 has two endpoints. Deleting the central
        # edge creates two more at u=6,7. Pack both trials in one word.
        s = memory_schedule(13, 5, (6,), 2, row=False, fine=True)
        s.geom.site.extend([(0, 0, 6, 3), (0, 0, 7, 3)])
        s.geom.time.extend([0, 0])
        s.geom.phi.extend([0, 0])
        for p in (0, 1):
            ca = Decoder(s, p)
            ca.push({0: 3, 1: 3, 2: 2, 3: 2})
            self.assertEqual(len(ca.fields[0][0]), 4)
            ca.push({})
            self.assertEqual(ca.fields[0][0], {q: {1: 3} for q in s.geom.site[:2]})
            for _ in range(12):
                ca.push({})
            self.assertEqual(
                ca.fields[2][0], {(0, 0, 1, 3): {0: 3}, (0, 0, 12, 3): {0: 3}}
            )
            ca.push({})
            ca.push({})
            self.assertEqual(ca.output[:2], [3, 3])
            self.assertFalse(ca.rejected)

    def test_factor_two_and_three_promote_without_contact(self):
        from php.walk_lake_drift import phases

        for factor in (2, 3):
            timers = [6, 6 * factor, 6 * factor**2]
            for trial in phases(99, 5, timers):
                self.assertEqual(trial["status"], "opposite_exits")
                self.assertEqual(trial["exit_parities"], [1, 1])
                expected, t = [], 0
                for k in range(len(timers) + 1):
                    a = 2 + t // 2
                    expected.append({"level": k, "t": t, "x": [-a, 1 + a]})
                    if k < len(timers):
                        t += timers[k]
                self.assertEqual(trial["entries"], expected)

    def test_sufficient_timer_bound_and_faster_growth(self):
        from php.walk_lake_drift import bound_trial, phases

        for a in (1, 2, 5):
            row = bound_trial(a)
            self.assertLess(max(row["collision_ticks"]), row["sufficient"])
        trials = phases(65, 5, (6, 30, 150))
        self.assertEqual([r["tick"] for r in trials], [53, 40])
        for r in trials:
            self.assertEqual(r["entries"][-1]["level"], 2)
            self.assertEqual(r["status"], "neutral")
            self.assertEqual(r["exit_parities"], [0, 0])

    def test_drift_period_is_material(self):
        from php.walk_lake_drift import phases

        for p, bad in ((2, 2), (4, 2), (5, 0)):
            trials = phases(65, 5, (6,), p)
            self.assertEqual(sum(t["status"] == "opposite_exits" for t in trials), bad)
            self.assertFalse(any(t["status"] == "cycle" for t in trials))

    def test_budget_accumulates_partial_progress(self):
        from php.walk_lake_drift import pair_budget, phases

        for a in (1, 2, 3, 6, 11, 19):
            timers = [6 * 4**j for j in range(8)]
            budget = pair_budget(a, timers)
            self.assertTrue(budget["sufficient"])
            if a == 2:
                self.assertEqual(budget["distance"], 517)
                self.assertEqual(budget["stages"][-1]["max_b"], -3)
            if a <= 6:
                chosen = [s["timer"] for s in budget["stages"]]
                for r in phases(budget["distance"], 2 * a + 1, chosen):
                    self.assertEqual(r["status"], "neutral")
                    self.assertLess(r["tick"], sum(chosen))
        self.assertFalse(pair_budget(2, [6, 18, 54, 162])["sufficient"])
        with self.assertRaises(ValueError):
            pair_budget(2, [7])
