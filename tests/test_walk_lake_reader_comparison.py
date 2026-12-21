"""Paired Y-reader samples and their scalar reference."""

import json
import unittest
from importlib.util import find_spec

HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_bounded_join import bounded_matching
    from php.walk_lake_reader_comparison import SAVED, compare, records, sample
    from php.walk_lake_y_read import readout


@unittest.skipUnless(HAVE, "walking dependencies")
class PairedReaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = json.loads(SAVED.read_text())
        cls.reader = readout(7)

    def test_reproduce_both_archived_batches(self):
        self.assertEqual(self.archive["d"], 7)
        self.assertEqual(self.archive["shots"], 8192)
        batches = self.archive["batches"]
        self.assertEqual([b["p"] for b in batches], [2e-6, 6e-4])
        for batch in batches:
            with self.subTest(p=batch["p"]):
                flips = records(self.archive, batch)
                counts = compare(self.reader, batch["p"], flips)
                self.assertEqual(counts, batch["counts"])

    def test_sampler_matches_single_record_reader(self):
        flips = sample(self.reader, 6e-4, shots=1, seed=18)
        np.testing.assert_array_equal(flips[0], self.reader.flips(6e-4, seed=18))
        with self.assertRaisesRegex(ValueError, "complete measurement"):
            compare(self.reader, 6e-4, flips[:, :-1])

    def test_batch_agrees_with_scalar_signs_and_open_faces(self):
        batch = self.archive["batches"][1]
        p = batch["p"]
        # Include the archived shot with a clear face and wrong bounded sign.
        flips = records(self.archive, batch)[[2550, *range(64)]]
        counts = compare(self.reader, p, flips)

        def scalar():
            return [self.reader._shot(row, p, None, relative=True) for row in flips]

        weighted = scalar()
        with bounded_matching():
            bounded = scalar()
        self.assertEqual((weighted[0].z, bounded[0].z), (0, 1))
        self.assertFalse(weighted[0].checks or bounded[0].checks)
        for name, shots in (("weighted", weighted), ("bounded", bounded)):
            self.assertEqual(
                counts[name],
                {
                    "residual_y": sum(s.z for s in shots),
                    "nonempty_face": sum(bool(s.checks) for s in shots),
                    "clear_face_y": sum(s.z for s in shots if not s.checks),
                },
            )
        different = [
            (w.correct_z != b.correct_z, w.correct_checks != b.correct_checks)
            for w, b in zip(weighted, bounded, strict=True)
        ]
        self.assertEqual(
            counts["disagreements"],
            {
                "y": sum(y for y, _ in different),
                "face": sum(f for _, f in different),
                "either": sum(y or f for y, f in different),
            },
        )
