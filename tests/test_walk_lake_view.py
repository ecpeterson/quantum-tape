"""Read the archived motion passes without resampling Stim's RNG."""

import base64
import gzip
import json
import unittest

from php.walk_lake_view import BURST, CHUNK, SAVED, address


def tick(run, t):
    data = run["chunks"][str(t // CHUNK)]
    rows = json.loads(gzip.decompress(base64.b64decode(data)))
    return next(rest for when, *rest in rows if when == t)


class RecordedTapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        saved = json.loads(SAVED.read_text())
        if saved["chunk"] != CHUNK:
            raise ValueError("stale trace format")
        cls.runs = {r["id"]: r for r in saved["runs"]}

    def test_controller(self):
        for key, expected in (("retry", [3, 0]), ("pass", [0])):
            r = self.runs[key]
            self.assertTrue(r["released"])
            self.assertAlmostEqual(r["fidelity"], 1)
            self.assertEqual(len(r["steps"]), 35 * len(expected) + 1)
            self.assertEqual(
                [d["value"] for d in r["decisions"] if d["kind"] == "CHECK"], expected
            )
            self.assertEqual(r["decisions"][-1]["correction"], 1)
            for d in r["decisions"]:
                self.assertEqual(d["raw"] ^ d["correction"], d["value"])
            self.assertEqual(
                r["steps"][-1]["right"], "FIX" + str(r["decisions"][-1]["value"])
            )
            self.assertEqual(
                sum(bool(s.get("strike")) for s in r["sources"]), int(key == "retry")
            )
            self.assertTrue(r["changes"])

    def test_port(self):
        r = self.runs["retry"]
        t = 421450
        _, states, _ = tick(r, t)
        q = [v for k, sub, vs in states if not k and sub == 3 for v in vs[::3]]
        self.assertEqual([r["life"][v >> 16]["slot"] for v in q], ["W5", "D5"])
        self.assertTrue(all((v >> 15 & 1) == 0 for v in q))
        edges, states, _ = tick(r, t + 1)
        moves = [
            (src, dst)
            for k, b, kind, src, dst, *_ in edges
            if kind == "move" and b == 1 and k == 0
        ]
        self.assertCountEqual(moves, [(q[0], q[1]), (q[1], q[1])])
        self.assertFalse(states)

    def test_recorded_w5_promotions_and_delayed_read(self):
        base = self.runs["pass"]
        additions = json.loads(BURST.read_text())
        burst = {
            **base,
            **additions,
            "chunks": {**base["chunks"], **additions["chunks"]},
        }
        self.assertEqual(burst["decisions"], base["decisions"])
        self.assertEqual(burst["faults"], base["faults"] + 3)
        self.assertEqual(burst["hits"], base["hits"] + 1)
        read = burst["focus"]
        (i,) = (
            i
            for i, p in enumerate(base["life"])
            if p["slot"] == "W5" and p["end"] == read and p["read"] == "X"
        )
        q = address((i, 0, 4, 2))
        start = burst["burst"]["t"] + 1
        self.assertIn([0, 0, "in", -1, q, 0, ""], tick(burst, start)[0])
        self.assertFalse(any(q == e[4] for e in tick(base, start)[0]))
        t = start
        for k, dwell in enumerate(base["timers"][:-1]):
            t += dwell
            self.assertIn([k, 0, "up", q, q, dwell, ""], tick(burst, t)[0])
        _, states, _ = tick(burst, read)
        self.assertTrue(any(k == 3 and q in a[::3] for k, _, a in states))
        end = read + t - start
        self.assertEqual(end, 203263)
        edges, states, _ = tick(burst, end)
        self.assertTrue(
            any(e[:5] == [3, 0, "exit", q, -1] and not e[-1] for e in edges)
        )
        self.assertFalse(any(q in a[::3] for _, _, a in states))

    def test_messages_and_receiver(self):
        e, states, _ = tick(self.runs["pair"], 23)
        self.assertEqual([b for k, b, vs in states if k == 1], [1, 2, 3])
        self.assertTrue(
            any(
                k == 1 and b == 2 and kind == "move" and src != dst
                for k, b, kind, src, dst, *_ in e
            )
        )
        self.assertEqual(set(states[0][-1][1::3]), set(range(4)))
        self.assertEqual(
            self.runs["walk"]["nav"]["hit"], self.runs["reject"]["nav"]["hit"]
        )
        self.assertEqual(self.runs["reject"]["nav"]["reject"], [6271])
        self.assertNotIn("reject", self.runs["walk"]["nav"])
