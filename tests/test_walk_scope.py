"""Cross-monitor safeguards for the 124-lap reference."""

import unittest
from hashlib import sha256


class ScopeTest(unittest.TestCase):
    def test_inconsistent_monitors(self):
        from php.walk_scope import checked

        report = dict(template="INIT", packed="00", decoded=[0] * 14)
        shot = dict(seed=1, first=dict(trace=[report] * 124))
        wire = dict(
            width=112,
            seed=1,
            reply="1000",
            clocks=14116,
            detectors=[[[2, 0, [0]]]],
            receiver=0,
            laps=[dict(lap=1, op="INIT", retire=231, decoded=0, raw=0, partial=[0], correction=0)]
            * 124,
        )
        ca = dict(
            width=112,
            seed=1,
            hits=[[0, 0, 0, "Z", "memory", 2]],
            rows=[[0, 1, [], [], 1, 0, 0]] * (124 * 112 + 7),
        )
        summary = dict(
            seed=1,
            reply="1000",
            clocks=14116,
            events=1,
            slices=1,
            reports_sha256=sha256(bytes(124)).hexdigest(),
        )
        chip = dict(
            width=112, height=32, lookup={"INIT": [{"n": 1}]}, kernels=[], counts={"INIT": [3]}
        )
        args = summary, shot, ca, wire, chip
        checked(*args)
        with self.assertRaisesRegex(ValueError, "report bytes"):
            checked(dict(summary, reports_sha256="wrong"), *args[1:])
        ca["hits"][0][5] = 1
        with self.assertRaisesRegex(ValueError, "hit order"):
            checked(*args)
        ca["hits"][0][5] = 2
        ca["rows"][118][5] = 16
        with self.assertRaisesRegex(ValueError, "bank change"):
            checked(*args)
