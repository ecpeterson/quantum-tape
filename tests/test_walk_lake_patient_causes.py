"""Physical attribution and replay checks on long-calendar failures."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))
if HAVE:
    import stim

    from php.walk_lake_patient import Calendar
    from php.walk_lake_patient_causes import (
        combine,
        isolate,
        outcomes,
        sampled_channels,
        split,
    )
    from php.walk_lake_repeat import Run


@unittest.skipUnless(HAVE, "walking dependencies")
class CauseTests(unittest.TestCase):
    def test_frame_and_measurement_errors_are_independent(self):
        # The incoming Pauli and the read error cancel in each basis.
        # Isolating either must recover the corresponding sign.
        c = stim.Circuit("""
            TICK
            R 0
            X_ERROR(1) 0
            M(1) 0
            DETECTOR rec[-1]
            OBSERVABLE_INCLUDE(0) rec[-1]
            RX 1
            Z_ERROR(1) 1
            MX(1) 1
            DETECTOR rec[-1]
            OBSERVABLE_INCLUDE(1) rec[-1]
        """)
        parts = (stim.Circuit(), c, stim.Circuit())
        faults, effects = sampled_channels(parts, 0, 2, 17)
        self.assertEqual(effects, ([], 0))
        self.assertEqual([f["pauli"] for f in faults], ["X", "X", "Z", "Z"])
        run = Run(c, [[(1, 1), (2, 2)]], [0, 2])
        geom = Calendar(7).schedule().geom
        rows = isolate(parts, faults, run, geom)
        self.assertEqual([f["truth"] for f in rows], [1, 1, 2, 2])
        self.assertEqual(combine(rows), ([], 0))
        faults[0]["qubits"] = [1]
        with self.assertRaisesRegex(ValueError, "channel changed"):
            isolate(parts, faults, run, geom)

    def test_interval_inside_repeat(self):
        body = stim.Circuit("TICK\n" * 12 + "X_ERROR(0.01) 0")
        c = stim.Circuit("TICK\n" * 6) + body * 30
        a, b, z = split(c, 6, 8)
        self.assertEqual((a.num_ticks, b.num_ticks), (30, 24))
        self.assertEqual((a + b + z).flattened(), c.flattened())
        with self.assertRaises(ValueError):
            split(c, 0, 2)

    def test_recorded_syndromes_and_all_proper_subsets(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "docs"
            / "walk-lake-patient-causes.json"
        )
        data = json.loads(path.read_text())
        self.assertEqual(len(data["cases"]), 7)
        for d in (7, 9, 11):
            fixed = Calendar(d, rotate=False).schedule()
            rotated = Calendar(d, rotate=True).schedule()
            for row in data["cases"]:
                if row["d"] != d:
                    continue
                self.assertEqual(combine(row["faults"]), (row["hits"], row["truth"]))
                for key, s in (("fixed", fixed), ("rotated", rotated)):
                    check = outcomes(s, row["faults"])
                    self.assertEqual(check, row[key])
                    self.assertFalse(
                        any(p["proper_subset_failures"] for p in check["phases"])
                    )
                if (d, row["shot"]) == (9, 38):
                    self.assertTrue(row["fixed"]["phases"][0]["rejected"])
                    self.assertTrue(row["rotated"]["phases"][0]["wrong_accepted"])

    def test_larger_distance_replays(self):
        from php.walk_lake_patient_lift import _stretch, records

        base = {(r["d"], r["shot"]): r for r in records()}
        path = (
            Path(__file__).resolve().parents[1] / "docs" / "walk-lake-patient-lift.json"
        )
        data = json.loads(path.read_text())
        for d in (13, 15, 17):
            s = Calendar.scaled(d).schedule()
            rows = {tuple(r["source"]): r for r in data if r["d"] == d}
            self.assertEqual(rows.keys(), base.keys())
            for key, row in rows.items():
                src = base[key]
                for a, b in zip(src["faults"], row["faults"], strict=True):
                    self.assertEqual(_stretch(d, s.geom, src, a), b["qubits"])
                    for k in ("layer", "channel", "pauli"):
                        self.assertEqual(a[k], b[k])
                self.assertEqual(combine(row["faults"]), (row["hits"], row["truth"]))
                check = outcomes(s, row["faults"])
                self.assertEqual(check, row["outcomes"])
                for p in check["phases"]:
                    self.assertFalse(p["wrong_accepted"] or p["proper_subset_failures"])
                    self.assertEqual(
                        p["rejected"], d == 13 and key == (11, 25) and p["phase"] < 2
                    )
