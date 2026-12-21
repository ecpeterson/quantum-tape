"""Finite checks of the receiver's signed local correctability argument."""

from importlib.util import find_spec
from itertools import product
import json
from pathlib import Path
from random import Random
from shutil import which
import unittest


DOCS = Path(__file__).resolve().parents[1] / "docs"
DEPS = find_spec("stim") and find_spec("numpy")


@unittest.skipUnless(DEPS, "walking dependencies")
class ShiftedLinesTests(unittest.TestCase):
    def test_selector_budget_keeps_growing(self):
        from php.walk_pair_graph import Tape
        from php.walk_teleport_noise import levels

        for d in range(3, 2048, 2):
            tape = Tape(d, policy="pairs")
            if d <= 9:
                self.assertEqual(tape.scales, levels(d))
            self.assertLess(d + 2 + tape.delays[-1] + 2, 14 * (d + 1))
            self.assertGreaterEqual(2 * tape.scales[-1], d)
        self.assertEqual(levels(73)[-1], 128)
        self.assertEqual(Tape(73, policy="pairs").scales[-1], 64)

    def test_preparations_and_readouts(self):
        from php.walk_pair_clean import logical, transpose

        self.assertEqual(logical(3), logical(73))
        for j in (0, 1):
            incoming, _, steps = transpose(5, f"FIX{j}")
            self.assertEqual(incoming[5, "X"], 544)
            self.assertEqual(incoming[5, "Z"], 1024)
            self.assertEqual(incoming[4, "Z"], 16 ^ 1024 ^ (544 * j))
            self.assertEqual(steps[2].sheets.get((4, 5), 0), 544 * j)
            self.assertEqual(steps[2].reads[5], 544 * j)
            self.assertEqual(steps[2].y, 544 * j)

    def test_omitting_a_y_term_breaks_cleaning(self):
        from php.walk_pair_clean import records, deform

        cache = records(3, "FIX1")
        self.assertGreater(deform(3, "FIX1", cache, (1, 2, 2)), 0)
        with self.assertRaisesRegex(ValueError, "independent record"):
            deform(3, "FIX1", cache, (1, 2, 2), omit_y=True)

    def test_the_shared_cut(self):
        from php.walk_pair_clean import records, deform

        for name in ("PORT", "CX", "FIX0"):
            cache = records(3, name)
            self.assertGreater(deform(3, name, cache, (2, 1, 2)), 0)


@unittest.skipUnless(DEPS and which("c++"), "C++17 and walking dependencies")
class LocalRankTests(unittest.TestCase):
    def test_cube_origins_against_exhaustive_subsets(self):
        from php.walk_pair_local import check

        rng = Random(7726)
        width = 9
        for _ in range(100):
            # Concentrate half the tests on the wrapping seam.
            shift = rng.choice([0, 4])
            pos = [
                (rng.randrange(4), (shift + rng.randrange(-2, 2)) % width, rng.randrange(4))
                for _ in range(6)
            ]
            rows = []
            for i in range(8):
                hits = sorted(rng.sample(range(len(pos)), rng.randrange(1, 5)))
                rows.append([*hits, *([-1] * (4 - len(hits))), rng.randrange(4)])
            sizes = []
            for subset in range(1, 1 << len(rows)):
                odd, used, mask = set(), set(), 0
                for i, (*h, m) in enumerate(rows):
                    if subset >> i & 1:
                        vs = set(h) - {-1}
                        odd ^= vs
                        used |= vs
                        mask ^= m
                if odd or not mask:
                    continue
                t, x, y = zip(*(pos[i] for i in used))
                dx = min(max((u - o) % width for u in x) for o in range(width))
                sizes.append(1 + max(dx, max(t) - min(t), max(y) - min(y)))
            for side in range(1, 5):
                origin, _ = check(width, side, pos, rows)
                self.assertEqual(origin is not None, min(sizes, default=10) <= side)

    def test_no_clipping_and_a_wrap(self):
        from php.walk_pair_local import check

        pos = [(0, 0, 0), (0, 13, 0), (0, 6, 0)]
        rows = [[0, 1, -1, -1, 0], [0, -1, -1, -1, 0], [1, -1, -1, -1, 2]]
        self.assertIsNone(check(14, 1, pos, rows)[0])
        self.assertEqual(check(14, 2, pos, rows)[0][1], 13)
        rows[0] = [0, 1, 2, -1, 0]
        self.assertIsNone(check(14, 2, pos, rows)[0])


class SavedTests(unittest.TestCase):
    def test_obstructions(self):
        runs = json.loads((DOCS / "walk-pair-local.json").read_text())["cases"]
        self.assertEqual(
            {(r["d"], r["gate"], r["install"]) for r in runs},
            set(product((3, 5, 7), ("CX", "WAIT"), (0, 1))),
        )
        for r in runs:
            self.assertEqual(r["clean_side"], r["d"] // 2)
            o = r["obstruction"]
            self.assertEqual(o["side"], 1 + r["clean_side"])
            mask, odd = 0, set()
            for col in o["columns"]:
                odd.symmetric_difference_update(col["hits"])
                mask ^= col["mask"]
                for t, x, y in col["hits"].values():
                    a, b, c = o["origin"]
                    for v in (t - a, (x - b) % (7 * (r["d"] + 1)), y - c):
                        self.assertIn(v, range(o["side"]))
            self.assertFalse(odd)
            self.assertEqual(mask, o["mask"])
            self.assertNotEqual(mask, 0)
