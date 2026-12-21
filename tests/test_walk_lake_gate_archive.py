"""Offline integrity of gate instructions, solver provenance and gate faults."""

import base64
import gzip
import json
import struct
import unittest
from copy import deepcopy
from unittest.mock import patch

from php import walk_lake_gate_archive as gates
from php.walk_lake_parity_view import direct_recordings
from php.walk_lake_physical import attach


def unpack(data, key):
    return bytearray(gzip.decompress(base64.b64decode(data[key])))


def pack(buf):
    return base64.b64encode(gzip.compress(buf, mtime=0)).decode()


class GateArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = direct_recordings()
        attach(cls.runs)
        cls.raw = next(r for r in cls.runs if r["id"] == "dirRaw")
        cls.bus = json.loads(gates.SAVED.read_text())["dirRaw"]

    def test_all_walking_faults_land_on_recorded_instructions(self):
        runs = deepcopy(self.runs)
        gates.attach_gates(runs)
        self.assertEqual(
            {r["id"]: len(r["physical"]) for r in runs},
            {"dirRaw": 12, "dirRetry": 2792},
        )
        for run in runs:
            self.assertEqual(run["gateSolver"], "bounded")
            self.assertEqual(run["replaySolver"], "weighted")
            self.assertEqual(set(run["gateBus"]), {"rows", "index", "panels"})

    def test_adjacent_gate_row_drops_measurement(self):
        rows = unpack(self.bus, "rows")
        rows[2 * 2935 : 2 * 2936] = rows[2 * 2936 : 2 * 2937]
        stale = dict(self.bus, rows=pack(rows))
        with self.assertRaisesRegex(ValueError, r"tick 2935 layer 5 .*M .*\[0\]"):
            gates.check_faults(self.raw, stale)

    def test_wrong_target_direction_with_correct_cx_count(self):
        # The first CX fault hits D0 at tick 102. The target is at lab
        # (111, 3) on the D row, hence panel 20 and local site 31.
        frame = struct.unpack_from("<H", unpack(self.bus, "rows"), 2 * 102)[0]
        offset = 2 * ((6 * frame + 1) * 28 + 20)
        block = struct.unpack_from("<H", unpack(self.bus, "index"), offset)[0]
        panels = unpack(self.bus, "panels")
        self.assertEqual(panels[128 * block + 31], 10)
        panels[128 * block + 31] = 11
        with self.assertRaisesRegex(ValueError, "tick 102 layer 1 expected CX"):
            gates.check_faults(self.raw, dict(self.bus, panels=pack(panels)))

    def test_checksum_covers_unfaulted_rows_and_replay(self):
        # Swapping an unfaulted row passes all fault-site checks. Still
        # refuse to pair it with the shot, even with identical summaries.
        rows = unpack(self.bus, "rows")
        rows[0:2] = rows[2:4]
        stale = dict(self.bus, rows=pack(rows))
        gates.check_faults(self.raw, stale)
        with patch.object(gates, "SAVED") as saved:
            saved.read_text.return_value = json.dumps({"dirRaw": stale})
            with self.assertRaisesRegex(ValueError, "stale RTL gate stream"):
                gates.attach_gates([self.raw])

        for key, field in (("physical", -1), ("readers", "t"), ("contacts", "stop")):
            with self.subTest(key=key):
                run = deepcopy(self.raw)
                entry = run[key][0]
                entry[field] = "YY" if key == "physical" else entry[field] + 1
                with self.assertRaisesRegex(ValueError, "stale RTL gate stream"):
                    gates.attach_gates([run])

    def test_refuse_ambiguous_station_profile(self):
        data = dict(
            self.bus, profiles={"gateSolver": "weighted", "replaySolver": "weighted"}
        )
        with self.assertRaisesRegex(ValueError, "mismatched RTL gate stream"):
            gates.identity(self.raw, data)
