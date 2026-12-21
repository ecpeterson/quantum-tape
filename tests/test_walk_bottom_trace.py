"""Independent coordinate check and two physical counterexamples."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which

from php.walk_bottom_trace import Memory, axes, run

HAVE = find_spec("numpy") and which("c++")
if HAVE:
    import numpy as np

    from php.walk_stream_fast import decode


class TraceTests(unittest.TestCase):
    def test_tilted_grid(self):
        for d in (3, 5, 7, 9):
            grid = axes(d)
            self.assertEqual(len(set(grid.values())), (d * d - 1) // 2)
            for (x, y), (u, v) in grid.items():
                self.assertEqual(x, u + v - d + 1)
                self.assertEqual(2 * y + (x % 2 == 0), v - u + d)

    def test_traces(self):
        case = run()
        path = Path(__file__).resolve().parents[1] / "docs/walk-bottom-trace.json"
        self.assertEqual(json.loads(json.dumps(case)), json.loads(path.read_text()))
        diagonals, chain = case["cases"]
        self.assertTrue(diagonals["rules"]["lake"]["wrong"])
        self.assertEqual(diagonals["rules"]["rotated"]["frames"][-1]["t"], 0)
        self.assertTrue(chain["rules"]["axes"]["residual"])
        self.assertEqual(chain["rules"]["rotated"]["frames"][-1]["t"], 21)
        for rule, x in (("axes", 4), ("rotated", 5)):
            drift, update = chain["rules"][rule]["frames"][3:5]
            self.assertEqual((drift["t"], drift["step"], drift["cut"]), (1, "drift", 1))
            self.assertEqual((4, 1) in drift["bottom_messages"], rule == "axes")
            self.assertEqual(update["layer_x_y"], [[0, x, 1]])
        for fault in (diagonals, chain):
            self.assertFalse(fault["rules"]["rotated"]["wrong"])
            self.assertFalse(fault["rules"]["rotated"]["residual"])

    def check_native(self, phi, k, cleanout, rule):
        _, t, w, h = phi.shape
        words = np.packbits(phi, axis=0, bitorder="little")
        ca = Memory(w + 1, k, rule)
        for i in range(t):
            ca.push(
                {
                    (x + 1, y): int.from_bytes(words[:, i, x, y].tobytes(), "little")
                    for x in range(w)
                    for y in range(h)
                }
            )
        for _ in range(cleanout):
            if not ca.residual():
                break
            ca.push({})
        predicted, flags = decode(phi, k, cleanout, threads=2, bottom=rule)
        for got, word in ((predicted, ca.cut), (flags, ca.residual())):
            self.assertEqual(
                np.packbits(got, bitorder="little").tobytes(), word.to_bytes(len(words), "little")
            )
        return predicted, flags

    @unittest.skipUnless(HAVE, "requires numpy and a C++17 compiler")
    def test_against_packed(self):
        for n, t, d, k, cleanout in (
            (63, 8, 3, 2, 0),
            (64, 12, 5, 5, 11),
            (65, 16, 7, 5, 30),
            (131, 21, 9, 6, 0),
        ):
            rng = np.random.default_rng(d)
            phi = rng.random((n, t, d - 1, (d + 1) // 2)) < 0.12
            for rule in ("lake", "axes", "rotated"):
                with self.subTest(n=n, rule=rule):
                    self.check_native(phi, k, cleanout, rule)

    @unittest.skipUnless(
        HAVE and find_spec("stim") and find_spec("pymatching"),
        "requires walk dependencies and a C++17 compiler",
    )
    def test_all_phenomenological_singles_and_pairs(self):
        from php.walk_lake_pairs import locations

        faults = list(locations(True))
        n = len(faults)
        self.assertEqual(n, 560)
        grid = np.zeros((n, 8, 6, 4), bool)
        truth = np.zeros(n, bool)
        for index, (_, hits, flip) in enumerate(faults):
            for t, x, y in hits:
                grid[index, t, x - 1, y] ^= True
            truth[index] = flip
        i, j = np.triu_indices(n, 1)
        phi = np.concatenate([grid, grid[i] ^ grid[j]])
        answers = np.concatenate([truth, truth[i] ^ truth[j]])
        for rule, wrong, residual in (("lake", 48, 157), ("axes", 0, 13), ("rotated", 0, 0)):
            with self.subTest(rule=rule):
                pred, flags = self.check_native(phi, 5, 240, rule)
                self.assertFalse(((pred[:n] != answers[:n]) | flags[:n]).any())
                self.assertEqual(((pred != answers) & ~flags).sum(), wrong)
                self.assertEqual(flags.sum(), residual)
