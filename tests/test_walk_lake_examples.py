"""Replay the saved portable inputs without relying on Stim's RNG stream."""

import unittest
from importlib.util import find_spec

HAVE = all(find_spec(pkg) for pkg in ("numpy", "pymatching", "stim"))


@unittest.skipUnless(HAVE, "walking dependencies")
class LakeExamplesTests(unittest.TestCase):
    def test_timing_and_outcomes(self):
        from php.walk_lake_examples import examples
        from php.walk_lake_overlap import batch
        from php.walk_lake_patient import Calendar

        expected = {
            "pair": (0, 0, False, 28),
            "pin": (0, 2, True, 173),
            "split": (0, 0, False, 5001),
            "grace": (0, 0, False, 1060),
            "wall": (576, 576, False, 979),
            "walk": (41, 41, False, 9633),
            "reject": (41, 41, True, 9633),
            "triple": (0, 1, False, 7966),
        }
        data = examples()
        self.assertCountEqual([row["id"] for row in data], expected)
        schedules = {d: Calendar.scaled(d).schedule() for d in {r["d"] for r in data}}
        for row in data:
            with self.subTest(example=row["id"]):
                s = schedules[row["d"]]
                events = [s.geom.vertex(*q) for q in row["hits"]]
                wrong, ca = batch(s, [(events, row["truth"])], row["phase"])
                output = sum(bit << k for k, bit in enumerate(ca.output))
                self.assertEqual(
                    (row["truth"], output, bool(ca.rejected), ca.t - 1),
                    expected[row["id"]],
                )
                self.assertEqual(row["output"], output)
                self.assertEqual(row["rejected"], bool(ca.rejected))
                self.assertEqual(row["drain"], ca.t - 1)
                self.assertEqual(bool(wrong), output != row["truth"])
                self.assertFalse(any(ca.residual()))
                self.assertTrue(row["start"] <= row["focus"] <= row["stop"])
                self.assertLessEqual(row["start"], min(t for t, _, _ in row["hits"]))
                self.assertGreaterEqual(row["stop"], ca.t - 1)

    def test_same_shot_diverges_at_promotion(self):
        from php.walk_lake_examples import examples
        from php.walk_lake_overlap import Decoder
        from php.walk_lake_patient import Calendar

        schedule = Calendar.scaled(7).schedule()
        runs = {r["id"]: r for r in examples() if r["kind"] == "circuit"}
        for key in ("seed", "shots", "shot", "p", "idle", "truth", "hits"):
            self.assertEqual(runs["walk"][key], runs["reject"][key])
        self.assertEqual(len(runs["walk"]["hits"]), 4403)
        for name, column in (("walk", 5), ("reject", 4)):
            r = runs[name]
            ca = Decoder(schedule, r["phase"])
            by_tick = {}
            for t, x, y in r["hits"]:
                v = schedule.geom.vertex(t, x, y)
                row = by_tick.setdefault(t, {})
                if v in row:
                    del row[v]
                else:
                    row[v] = 1
            while ca.t <= 6271:
                self.assertFalse(ca.rejected)
                ca.push(by_tick.get(ca.t, {}))
                if ca.t - 1 == 6127:
                    self.assertEqual(ca.fields[2][0], {(0, 1, column, 2): {0: 1}})
            self.assertEqual(bool(ca.rejected), name == "reject")
