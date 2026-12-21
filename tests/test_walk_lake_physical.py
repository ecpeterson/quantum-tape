"""Physical stimuli on the incoming walking lattice, before detector formation."""

import unittest
from collections import defaultdict
from functools import lru_cache

from php.walk_lake_physical import attach
from php.walk_lake_rect import _PAULIS, _plan
from php.walk_lake_view import recordings
from tests.test_walk_lake_view import tick


@lru_cache(maxsize=64)
def locations(*args):
    return set(_plan(*args).locations)


class PhysicalReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {
            r["id"]: r for r in recordings()["runs"] if r["kind"] == "processor"
        }

    def test_all_faults_land_on_physical_gates(self):
        for r in self.runs.values():
            rows = r["physical"]
            self.assertEqual(len(rows), r["faults"])
            self.assertEqual(rows, sorted(rows, key=lambda row: row[0]))
            joints = defaultdict(list)
            for c in r["contacts"]:
                joints[c["a"]].append(c)
            for t, i, layer, op, sites, pauli in rows:
                life = r["life"][i]
                self.assertLessEqual(life["birth"], t)
                self.assertLess(t, life["end"] or r["terminal"])
                self.assertIn(pauli, _PAULIS[op])
                joint = next(
                    (c for c in joints[i] if c["start"] <= t < c["stop"]), None
                )
                shape = ("horizontal", "vertical")[joint["axis"]] if joint else "single"
                gates = locations(
                    r["d"],
                    shape,
                    t % 2,
                    life["prep"] or None if life["birth"] == t else None,
                    life["read"]
                    if life["end"] == t + 1 and life["read"] in ("Z", "X")
                    else None,
                    bool(joint and joint["start"] == t),
                    bool(joint and joint["stop"] == t + 1),
                )
                self.assertIn((layer, op, tuple(map(tuple, sites))), gates)

    def test_burst_and_stress_keep_unaffected_draws(self):
        base = self.runs["pass"]["physical"]
        burst = self.runs["burst"]
        extra = burst["burst"]
        i = next(
            k
            for k, p in enumerate(burst["life"])
            if p["slot"] == extra["slot"]
            and p["birth"] <= extra["t"] < (p["end"] or burst["terminal"])
        )
        added = [[extra["t"], i, 5, "I", [site], "X"] for site in extra["sites"]]
        self.assertEqual(sorted(burst["physical"]), sorted(base + added))
        busy = self.runs["busy"]
        start, stop = (busy["stress"][k] for k in ("start", "stop"))
        self.assertEqual(
            [x for x in busy["physical"] if not start <= x[0] < stop],
            [x for x in base if not start <= x[0] < stop],
        )

    def test_d4_fault_precedes_its_detector(self):
        r = self.runs["parRaw"]
        self.assertIn([2581, 5, 4, "CX", [[1, 5], [2, 4]], "IX"], r["physical"])
        self.assertEqual(r["path"]["hit"], 2582)
        site = r["path"]["site"]
        self.assertEqual(site >> 16, 5)
        self.assertIn([0, 0, "in", -1, site, 0, ""], tick(r, 2582)[0])
        self.assertIn([1, 0, "low", site, -1, 0, "X·D4"], tick(r, 2590)[0])

    def test_another_seed_cannot_borrow_the_overlay(self):
        with self.assertRaisesRegex(ValueError, "stale physical replay"):
            attach([{**self.runs["parRaw"], "seed": 0}])
