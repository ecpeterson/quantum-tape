"""Independent replay checks for the physical four-strip gate viewer."""

import base64
import gzip
import json
import unittest
from copy import deepcopy

from php import walk_lake_flyby_archive as gates
from php.walk_lake_flyby_view import recordings


class FlybyGateArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {r["id"]: r for r in recordings() if r["id"] in gates.DIRECT}
        cls.archive = json.loads(gates.SAVED.read_text())

    def test_all_physical_faults_and_addresses(self):
        self.assertEqual(set(self.archive), set(self.runs))
        runs = list(self.runs.values())
        gates.attach(runs)
        for run in runs:
            bus = run["gateBus"]
            self.assertEqual(bus["format"], "flyby")
            self.assertEqual(bus["lengths"], [8, 8, 9, 9])
            rows, index, panels = gates.unpack(bus)
            self.assertEqual(len(rows), 4 * run["terminal"])
            self.assertEqual(len(index), 6 * 9 * (1 + max(rows)))
            self.assertEqual(len(panels), 128 * (1 + max(index)))

    def test_crossing_gate_and_corrupt_target(self):
        run = self.runs["dirRetry"]
        bus = self.archive["dirRetry"]
        rows, index, ops = gates.unpack(bus)
        t = run["flyby"]["apertures"][0]["join"]
        start, counts, edges = run["flyby"]["gates"]["links"][0]
        self.assertEqual(t, start)
        self.assertEqual(counts, [0, 3, 3, 7])
        # Recompute the row, panel and local addresses on either side
        # of the first physical bridge. Direction codes must be dual.
        left = edges[3][0]
        odd, even = left | 1, (left + 1) & ~1
        upper = index[(6 * rows[run["terminal"] + t] + 4) * 9 + odd // 16]
        lower = index[(6 * rows[2 * run["terminal"] + t] + 4) * 9 + even // 16]
        source = 128 * upper + 15 * 8 + odd % 16 // 2
        target = 128 * lower + even % 16 // 2
        self.assertIn(ops[source], (8, 9, 12, 13))
        self.assertEqual(ops[source] + ops[target], 19)
        changed = bytearray(ops)
        changed[target] ^= 1
        stale = dict(bus, panels=base64.b64encode(gzip.compress(changed, mtime=0)).decode())
        with self.assertRaisesRegex(ValueError, "physical port"):
            gates.check_faults(run, stale)

    def test_fixed_station_pulses_and_retry(self):
        archive = json.loads(gates.CULTIVATION.read_text())
        runs = [r for r in recordings() if r["id"] in gates.CULTIVATED]
        self.assertEqual(set(archive), {r["id"] for r in runs})
        gates.attach(runs)
        for run in runs:
            rows, index, ops = gates.unpack(run["gateBus"])
            # F7 and F0 use fixed addresses through the lap wrap. Each
            # attempt starts with a single T, then seven T and seven T†.
            pulses = []
            for t in range(run["sources"][0]["t"] + 1):
                for layer in range(6):
                    offset = 9*(6*rows[t] + layer)
                    blocks = [128 * index[offset + p] for p in (7, 0)]
                    current = b"".join(ops[a:a+128] for a in blocks)
                    if max(current) >= 24:
                        pulses.append((t, layer, current.count(24), current.count(25)))
            expected = [(116, 3, 1, 0), (119, 0, 7, 0), (120, 5, 0, 7)]
            if run["id"] == "cultRetry":
                expected += [(t+128, *rest) for t, *rest in expected]
            self.assertEqual(pulses, expected)
            changed = deepcopy(run)
            changed["cultivation"]["gates"][8] = "0"*256
            with self.assertRaisesRegex(ValueError, "station command mismatch"):
                gates.check_faults(changed, archive[run["id"]])

    def test_stale_program_and_misplaced_panel(self):
        run = deepcopy(self.runs["dirRaw"])
        run["binary"] += "00"
        with self.assertRaisesRegex(ValueError, "stale forward"):
            gates.attach([run])
        stale = dict(self.archive["dirRaw"], lengths=[8, 8, 8, 10])
        with self.assertRaisesRegex(ValueError, "invalid forward"):
            gates.check_faults(run, stale)
