"""Small hand-computed frame history to check the controller comparison."""

import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from importlib.util import find_spec

HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_dual_records import packet
    from php.walk_program import sequence


def report(*, reject=False):
    # One X on D1 propagates to the first T via the three SWAPs. Z on
    # D1 propagates through XC1 to D2, and thence to D4 as well.
    states = {
        2: (2, 2),
        3: (2, 6),
        4: (4, 6),
        5: (8, 10),
        6: (16, 18),
    }
    ones = {2: [1, 6], 7: [4, 6, 9], 8: [13], 9: [10]}
    checked = False
    trace = []
    for lap, req in enumerate(sequence(), 1):
        op = req.name
        if op == "WAIT":
            op = "WAIT+Y" if req.source else "WAIT_OUT"
        if op == "FIX":
            op = "S" if lap == 9 else "DUMP"
        if op == "EXIT":
            op = "REJECT" if reject else "ACCEPT"
        if op == "CHECK":
            checked = True
            if reject:
                ones[lap] = [12]
        bits = [int(j in ones.get(lap, [])) for j in range(14)]
        x, z = states.get(lap, (int(checked and op != "REJECT"), 0))
        trace.append(
            dict(
                lap=lap,
                template=op,
                x=x,
                z=z,
                raw=bits.copy(),
                decoded=bits,
                need_s=lap in (7, 8),
                events=lap,
                checks=4 if reject and checked else 0,
                packed="ignore-this",
            )
        )
    return dict(
        d=5,
        decoder="example",
        p=0.001,
        idle=0.0001,
        first=dict(trace=trace, accepted=not reject),
    )


@unittest.skipUnless(HAVE, "walking simulation dependencies")
class DualRecordTests(unittest.TestCase):
    def test_common_prefix(self):
        data = report()
        data["first"]["trace"][1]["raw"][1] = 0
        result = packet(data)
        self.assertEqual(result["fork"]["lap"], 7)
        self.assertEqual(result["fork"]["terms"], [(2, 1, 1)])
        self.assertEqual(result["fork"]["paths"], [[(x, 0) for x in (2, 2, 4, 8, 16, 16)]])
        frames = result["frames"]
        self.assertEqual((frames[5]["alt"]["x"], frames[5]["alt"]["z"]), (0, 18))
        self.assertEqual(frames[6]["branch"], 1)
        self.assertEqual(frames[6]["alt"]["branch"], 0)
        self.assertNotIn("alt", frames[7])
        self.assertEqual(frames[8]["y"], 1)
        self.assertEqual(frames[-1]["x"], 1)
        self.assertEqual(frames[-1]["rows"], (1, 2, 4, 8, 16))

    def test_release_comparison_and_rejection(self):
        data = report(reject=True)
        self.assertIsNone(packet(data)["fork"])
        data["first"]["trace"][-3]["raw"][12] = 0
        result = packet(data)
        self.assertEqual(result["fork"]["lap"], 122)
        self.assertEqual(result["fork"]["terms"], [(122, 12, 4)])
        self.assertEqual(result["frames"][-1]["op"], "REJECT")

    def test_timing_requires_matching_capture(self):
        data = report()
        trace = data["first"]["trace"]
        for i, row in enumerate(trace):
            row.update(packed="01", dispatch=i * 84 + 36, commit=(i + 2) * 84 + 35)
        result = dict(
            decoder="example",
            din="1",
            reply="1110",
            reports_sha256=sha256(bytes([1] * len(trace))).hexdigest(),
        )
        with tempfile.TemporaryDirectory() as root:
            directory = Path(root)
            (directory / "trace.json").write_text(json.dumps(trace))
            (directory / "results.json").write_text(json.dumps(result))
            frames = packet(data, directory)["frames"]
            self.assertEqual(frames[0]["commit"], 203)
            self.assertEqual(frames[2]["dispatch"], 204)
            trace[0]["packed"] = "02"
            with self.assertRaisesRegex(ValueError, "different raw recording"):
                packet(data, directory)

    def test_damaged_logs(self):
        for field, value in [("x", 0), ("z", 0), ("template", "CX0"), ("decoded", [0])]:
            data = report()
            data["first"]["trace"][2][field] = value
            with self.assertRaisesRegex(ValueError, "lap 3"):
                packet(data)
        data = report()
        data["first"]["trace"][8]["template"] = "DUMP"
        with self.assertRaisesRegex(ValueError, "lap 9"):
            packet(data)
