"""Clock and frame regressions for the sparse F2 memory controls."""

import unittest
from importlib.util import find_spec


@unittest.skipUnless(
    all(find_spec(k) for k in ("stim", "numpy", "pymatching")), "walking dependencies"
)
class PatientWitnessTests(unittest.TestCase):
    def test_all_translations_use_distinct_idle_channels(self):
        from php.walk_lake_patient_witness import certify_row

        for s, pauli in enumerate("XZ"):
            proven = certify_row(13, s)
            self.assertEqual(proven["pauli"], pauli)
            self.assertEqual(len(set(proven["sites"])), 13)
            self.assertEqual(proven["certified"], 8)

    def test_both_sectors_and_two_lip_control(self):
        from php.walk_lake_patient_witness import trial

        result = trial(13, 12)
        for key, label in (("Z", 18), ("X", 64)):
            sector = result["sectors"][key]
            low, high = sector["lips"]
            self.assertEqual(low ^ high, label)
            self.assertEqual(sector["trials"], 21)
            self.assertEqual(sector["center_failed"], 0)
            self.assertEqual(sector["wrong_accepted"], 2)
            self.assertEqual(sector["rejected"], 3)
            self.assertEqual(sector["opposite_failed"], 0)
            for p in sector["phases"]:
                self.assertEqual(p["opposite"]["raw"], label)
                self.assertEqual(p["opposite"]["truth"], label)
                self.assertFalse(p["opposite"]["received"])
                self.assertEqual(p["center"]["raw"], 0)
                self.assertFalse(p["center"]["rejected"])
                self.assertEqual(p["rejected"], p["received"])
            second = sector["phases"][1]
            self.assertEqual(second["center"]["paid"], [(27, low), (33, low)])
            self.assertEqual(second["wrong_accepted"], [3, 6])

    def test_pinned_single_charge_is_not_a_wrong_accepted_sign(self):
        from php.walk_lake_patient_witness import trial

        result = trial(15, 12)
        for sector in result["sectors"].values():
            self.assertEqual(sector["wrong_accepted"], 0)
            self.assertEqual(sector["rejected"], 1)
            p = sector["phases"][1]
            self.assertEqual(p["rejected"], [8])
            self.assertEqual(p["payments"]["8"], [(21, sector["lips"][1])])
            self.assertEqual((p["top_tick"], p["top_columns"]["8"]), (65, [1]))
            self.assertEqual(p["last_drain"], 173)
            self.assertTrue(all(not q["center"]["paid"] for q in sector["phases"]))

    def test_promotion_on_drift_releases_the_charge(self):
        from php.walk_lake_patient_witness import trial

        result = trial(15, 12, rotate=True)
        self.assertEqual(result["timers"], (7, 12, 37, 107))
        for sector in result["sectors"].values():
            high = sector["lips"][1]
            self.assertEqual(sector["wrong_accepted"], 0)
            self.assertEqual(sector["rejected"], 0)
            p = sector["phases"][1]
            self.assertEqual((p["top_tick"], p["top_columns"]["8"]), (66, [2]))
            self.assertEqual(p["payments"]["8"], [(21, high), (84, high)])

    def test_release_can_also_turn_a_rejection_into_a_wrong_frame(self):
        from php.walk_lake_patient_witness import trial

        result = trial(13, 12, rotate=True)
        for sector in result["sectors"].values():
            low, high = sector["lips"]
            p = sector["phases"][1]
            self.assertEqual(p["wrong_accepted"], [2, 3, 6])
            self.assertEqual(p["payments"]["2"], [(21, low), (81, high)])
            self.assertEqual(sector["rejected"], 1)

    def test_center_only_would_miss_a_translated_failure(self):
        from php.walk_lake_patient_witness import trial

        result = trial(21, 6)
        for sector in result["sectors"].values():
            self.assertEqual(sector["center_failed"], 0)
            self.assertEqual(sector["rejected"], 0)
            self.assertEqual(sector["wrong_accepted"], 1)
            self.assertEqual(sector["phases"][1]["wrong_accepted"], [7])
