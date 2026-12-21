"""The stress comparison changes a whole interval of both rings' circuits."""

import base64
import gzip
import json
import unittest
from importlib.util import find_spec

from php.walk_lake_busy import SEED, START, STOP, P, StressWindow
from php.walk_lake_view import BUSY, SAVED


class StressTests(unittest.TestCase):
    @unittest.skipUnless(
        find_spec("stim") and find_spec("numpy"), "walking dependencies"
    )
    def test_stress_draws_preserve_background(self):
        from php.walk_lake_rect import Sampler

        full = Sampler(7, 3e-5, seed=1)
        peak = Sampler(7, P, seed=SEED)
        run = StressWindow(Sampler(7, 3e-5, seed=1))
        for start in (START - 328, START, START + 328, START + 656, STOP):
            args = start, 328, "vertical"
            opts = {"join": True, "split": True}
            ref = list(full.batch(*args, **opts))
            if START <= start < STOP:
                ref = list(peak.batch(*args, **opts))
                self.assertTrue(ref)
            self.assertEqual(list(run.batch(*args, **opts)), ref)
        with self.assertRaises(ValueError):
            list(run.batch(START - 1, 2))

    def test_archived_stress(self):
        base = next(
            x for x in json.loads(SAVED.read_text())["runs"] if x["id"] == "pass"
        )
        patch = json.loads(BUSY.read_text())
        shot = {**base, **patch}
        self.assertEqual(
            shot["stress"],
            {"start": START, "stop": STOP, "p": P, "idle": P / 10, "seed": SEED},
        )
        for key in ("decisions", "life", "contacts", "attempts", "sources"):
            self.assertEqual(base[key], shot[key])
        self.assertTrue(shot["released"])
        self.assertFalse(shot["rejected"])
        self.assertEqual((shot["residual"], shot["fidelity"]), (32, 0))
        for a, b in zip(base["steps"], shot["steps"], strict=True):
            for key in ("start", "stop", "left", "right"):
                self.assertEqual(a[key], b[key])

        def rows(run):
            return {
                t: (moves, states, taps)
                for i in patch["chunks"]
                for t, moves, states, taps in json.loads(
                    gzip.decompress(base64.b64decode(run["chunks"][i]))
                )
            }

        def hits(trace):
            return sum(
                k == 0 and kind == "in"
                for t, (moves, *_) in trace.items()
                if START <= t < STOP
                for k, _, kind, *_ in moves
            )

        ref, trace = rows(base), rows(shot)
        self.assertEqual((hits(ref), hits(trace)), (227, 4645))
        fields = [
            kind
            for _, sub, a in trace[shot["focus"]][1]
            if sub == 1
            for kind in a[1::3]
        ]
        self.assertEqual((fields.count(0), len(fields)), (10, 121))
        for t in ref.keys() | trace.keys():
            if t < START or t >= STOP + sum(base["timers"]):
                self.assertEqual(ref.get(t), trace.get(t))
