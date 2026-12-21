"""Differential checks of the four-fault mixed-basis audit."""

from importlib.util import find_spec
from itertools import combinations
import json
from pathlib import Path
from random import Random
from shutil import which
import unittest


@unittest.skipUnless(
    which("c++") and find_spec("stim") and find_spec("numpy"),
    "C++17 and walking dependencies",
)
class FourFaultTests(unittest.TestCase):
    def compare(self, signatures):
        from php.walk_pair_fix_distance import check

        n = max((v for support, _ in signatures for v in support), default=0) + 1
        rows = [[*sorted(s), *([-1] * (4 - len(s))), m] for s, m in signatures]
        result = check(n, rows)
        for k in range(1, 5):
            for subset in combinations(signatures, k):
                odd = set()
                mask = 0
                for support, label in subset:
                    odd.symmetric_difference_update(support)
                    mask ^= label
                if mask and not odd:
                    self.assertIn("witness", result, rows)
                    return
        self.assertEqual(result["lower_bound"], 5)
        expected_pairs = sum(
            bool(set(a) & set(b)) and a != b for (a, _), (b, _) in combinations(signatures, 2)
        )
        self.assertEqual(result["adjacent_pairs"], expected_pairs)

    def test_witness_types(self):
        self.compare([((), 4)])
        self.compare([((1,), 0), ((1,), 2)])
        self.compare([((1, 2), 0), ((0, 2), 0), ((0, 1), 1)])
        self.compare([((i, (i + 1) % 4), i == 0) for i in range(4)])
        self.compare([((1, 2, 3, 4), 1), ((1,), 0), ((2,), 0), ((3, 4), 0)])
        # A five-cycle is outside the guarantee.
        self.compare([((i, (i + 1) % 5), i == 0) for i in range(5)])

    def test_against_full_enumeration(self):
        rng = Random(2713)
        for _ in range(160):
            potentials = [rng.randrange(2048) for _ in range(10)]
            rows = []
            for _ in range(13):
                hits = tuple(sorted(rng.sample(range(10), rng.randrange(1, 5))))
                label = 0
                for v in hits:
                    label ^= potentials[v]
                rows.append((hits, label))
            self.compare(rows)
            hits, label = rows[-1]
            rows[-1] = (hits, label ^ 1024)
            self.compare(rows)


class SavedAuditTests(unittest.TestCase):
    def test_mixed_consumer(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "walk-pair-fix-distance.json"
        data = json.loads(path.read_text())
        self.assertEqual((data["d"], data["signs"], data["max_terms"]), (7, 11, 4))
        self.assertEqual(
            {r["template"] for r in data["audits"]},
            {f"{head}FIX{k}" for k in (0, 1) for head in ("", "(PORT+CX)->", "(PORT+WAIT)->")},
        )
        for row in data["audits"]:
            self.assertEqual(row["arity_counts"][0], 0)
            self.assertEqual(sum(row["arity_counts"]), row["signatures"])
            self.assertEqual(row["lower_bound"], 5)
            self.assertEqual(row["shared_checks"], 288 if "->" in row["template"] else 0)
