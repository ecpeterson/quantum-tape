"""Viewer integrity, including a fault across the stationary F-W bridge."""

import base64
import gzip
import json
import unittest
from copy import deepcopy

from php import walk_lake_strip_gates as gates
from php.walk_lake_strip_view import recordings


class StripGateArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {r["id"]: r for r in recordings()}
        cls.archive = json.loads(gates.SAVED.read_text())

    def test_bind_all_jobs_and_check_both_gate_endpoints(self):
        runs = list(self.runs.values())
        gates.attach(runs)
        self.assertEqual(set(self.archive), set(self.runs))
        for run in runs:
            self.assertEqual(run["gateBus"]["format"], "strips")
            rows, index, data = gates.unpack(run["gateBus"])
            self.assertEqual(len(rows), 4 * run["terminal"])
            self.assertEqual(len(index), 60 * (1 + max(rows)))
            self.assertEqual(len(data), 128 * (1 + max(index)))

    def test_parked_bridge_fault(self):
        run = self.runs["stripPass"]
        bus = self.archive["stripPass"]
        # F4 and W4 align at the F1-W1 couplers. In the final CX layer
        # the top site (3,15) controls (4,0) on the other strip.
        t = 63846
        self.assertIn([t, 57, 4, "CX", [[3, 15], [4, 16]], "XX"], run["physical"])
        rows, index, words = gates.unpack(bus)
        top = index[(6 * rows[t] + 4) * 10 + 1]
        bottom = index[(6 * rows[run["terminal"] + t] + 4) * 10 + 1]
        self.assertEqual(words[128 * top + 15 * 8 + 1], 9)
        self.assertEqual(words[128 * bottom + 2], 10)
        corrupt = bytearray(words)
        corrupt[128 * bottom + 2] = 11
        stale = dict(bus, panels=base64.b64encode(gzip.compress(corrupt, mtime=0)).decode())
        with self.assertRaisesRegex(ValueError, "expected CX"):
            gates.check_faults(run, stale)

    def test_station_uses_future_birth_position(self):
        run = self.runs["stripRaw"]
        rows, index, data = gates.unpack(self.archive["stripRaw"])
        # The T input is emitted at 976, but is anchored to D4's birth
        # at 984. On a nine-panel D strip this gives x=41, panel 2.
        frame = rows[2 * run["terminal"] + 976]
        block = index[6 * frame * 10 + 2]
        self.assertEqual(data[128 * block + 8 + 4], 14)

    def test_stale_position_or_program(self):
        for key in ("binary", "strips", "physical"):
            run = deepcopy(self.runs["stripRaw"])
            if key == "strips":
                run[key]["lengths"][1] += 1
            elif key == "physical":
                run[key][0][0] += 1
            else:
                run[key] += "00"
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "stale strip"):
                gates.attach([run])
