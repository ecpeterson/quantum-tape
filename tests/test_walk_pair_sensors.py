"""Check timing and sector assignment without using any decoded corrections."""

from collections import Counter
from importlib.util import find_spec
import json
from pathlib import Path
import unittest

DOCS = Path(__file__).resolve().parents[1] / "docs"
WALK = find_spec("stim") and find_spec("numpy")


@unittest.skipUnless(WALK, "requires walking circuit dependencies")
class SensorTests(unittest.TestCase):
    def test_recordings_keep_raw_ids_and_emit_at_measurement_sites(self):
        from php.walk_pair_sensors import stimulus

        for row in json.loads((DOCS / "walk-pair-rtl.json").read_text())["runs"]:
            with self.subTest(case=row["id"]):
                # Provide only the acquisition schedule. The hits, decisions
                # and claims stored in the archive are unavailable to the source.
                circuit = {"templates": row["rtl"]["machine"]["templates"]}
                shot = {k: row[k] for k in ("id", "d", "laps")}
                shot["rtl"] = {"machine": circuit}
                header, meters, *rows = stimulus(shot).splitlines()
                src = DOCS / "walk-pair-inputs" / (row["id"] + ".txt")
                original, *words = src.read_text().splitlines()
                params, count = original.rsplit(" ", 1)
                n = int(count)
                self.assertEqual(header, params)
                self.assertEqual(meters.split(), [str(len(words) - n), *words[n:]])
                self.assertEqual(len(rows), row["laps"] * 112 + 1)
                reports = []
                arrivals = Counter()
                for t, line in enumerate(rows):
                    width, *data = line.split()
                    self.assertEqual(len(data), 4 * int(width))
                    for i, word in enumerate(data):
                        if word != "0":
                            reports.append(word)
                            arrivals[t, i % 4] += 1
                self.assertCountEqual(reports, words[:n])
                # These six shots have no double reports on a shared port.
                self.assertEqual(arrivals, Counter((t, x // 28) for t, x, _ in row["hits"]))

    def test_unstitched_cut_and_terminal_probe(self):
        from php.walk_pair_sensors import sensor_rows

        # Same detector on the INIT output and NARROW input, plus
        # repeats, out of order. Neither source nor serializer may XOR.
        left = 27000 - 240 + 1
        right = (2 << 20) | 1
        terminal = (3 << 20) | 27120
        rows = sensor_rows(
            ("INIT", "WAIT", "NARROW", "WAIT"),
            [terminal, right, left, right, left],
        )
        self.assertEqual(len(rows), 225)
        self.assertEqual(rows[112], [[right, left, right, left], [], [], []])
        self.assertEqual(rows[224], [[], [], [terminal], []])

    def test_consumer_prefix_and_output(self):
        from php.walk_pair_sensors import sensor_rows

        # The last piece spans both factory laps. The selector is due at
        # offset 64 at the latest. Every raw sensor up to it must agree.
        pulls = []
        for arm, last in [("FIX0", 62283), ("FIX1", 62331)]:
            reports = [(2 << 20) | i for i in range(1, last + 1)]
            rows = sensor_rows(["INIT", "NARROW", arm], reports)
            self.assertEqual(len(rows), 225)
            self.assertIn(reports[-1], rows[224][2])
            pulls.append(rows)
        self.assertEqual(pulls[0][:112], pulls[1][:112])
        self.assertNotEqual(pulls[0][112], pulls[1][112])

    def test_malformed_report(self):
        from php.walk_pair_sensors import sensor_rows

        for raw in [0, -1, 27001, 2 << 20 | 1, 1 << 28]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                sensor_rows(["INIT", "WAIT"], [raw])


if __name__ == "__main__":
    unittest.main()
