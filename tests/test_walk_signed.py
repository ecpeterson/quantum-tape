"""Cross-check the saved hardware runs after the full signed regression."""
import json
from importlib.util import find_spec
from pathlib import Path
import unittest


BUILD = Path(__file__).resolve().parents[1] / "build/walk-rtl/signed"
HAVE = all(find_spec(p) for p in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class SignedTests(unittest.TestCase):
    @unittest.skipUnless((BUILD / "memory.json").exists(), "run php.walk_signed_map")
    def test_memory_shape(self):
        from php.walk_signed_map import summary

        rom = summary()["rom"]
        self.assertEqual((rom["last_t_source"], rom["t_release"]), (16, 18))
        for name, info in rom["tables"].items():
            words = (BUILD / f"{name}.hex").read_text().splitlines()
            self.assertEqual(len(words), info["words"])
            self.assertTrue(all(0 <= int(x, 16) < 1 << info["bits"] for x in words))

    @unittest.skipUnless((BUILD / "early-noisy7.txt.cycles").exists(), "run php.walk_signed_check")
    def test_decision_stability(self):
        from php.walk_early_rtl import STEMS

        release = json.loads((BUILD / "rom.json").read_text())["t_release"]
        for stem in STEMS:
            with self.subTest(stem=stem):
                path = BUILD / f"{stem}.txt"
                records = path.read_text().splitlines()
                elapsed = (BUILD / f"{stem}.txt.cycles").read_text().splitlines()
                self.assertEqual(len(records), 35 * 112 + 7)
                pending = None
                signs = 0
                for i, (line, event) in enumerate(zip(records, elapsed, strict=True)):
                    v = line.split()
                    j, op, row, service, count, decision, n = map(int, event.split())
                    self.assertEqual((j, op, row, count), (i, int(v[0]), int(v[1]), int(v[9])))
                    self.assertGreaterEqual(service, 5)
                    self.assertLessEqual(n, 128)
                    self.assertEqual(decision, op == 22 and pending is None and
                                     ((row >= release and count == 0) or row == 92))
                    sign = int(v[4], 16) >> 10 & 1
                    if decision:
                        pending = sign
                        signs += 1
                    if pending is not None:
                        self.assertEqual(sign, pending)
                    if int(v[6]):
                        pending = None
                self.assertIsNone(pending)
                self.assertEqual(signs, 15)

    @unittest.skipUnless((BUILD / "pressure.json").exists(), "run php.walk_signed_pressure")
    def test_pressure(self):
        from php.walk_early_rtl import STEMS
        from php.walk_signed_pressure import audit, first_unstalled, schedule

        for stem in STEMS:
            with self.subTest(stem=stem):
                job, rows = audit(stem, BUILD / stem)
                for depth in (8, 16):
                    r = first_unstalled(rows, depth, True)
                    if r > 1:
                        self.assertGreater(schedule(rows, r-1, depth)["extra"], 0)
                    self.assertEqual(schedule(rows, r, depth)["extra"], 0)
                if job["job"]["eager"]:
                    self.assertGreater(first_unstalled(rows, 8, False),
                                       first_unstalled(rows, 8, True))
