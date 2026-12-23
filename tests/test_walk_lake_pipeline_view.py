"""The B viewer uses the actual station, decoder and retirement clocks."""

import base64
import gzip
import struct
import unittest
from collections import defaultdict
from copy import deepcopy

from php.walk_lake_flyby_archive import attach_pipeline, unpack
from php.walk_lake_pipeline_view import recordings, validate


class PipelineView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        runs = recordings()
        attach_pipeline(runs)
        cls.runs = {r["id"]: r for r in runs}

    def test_rotations_only_at_fixed_panel(self):
        # Read the physical gate bytes independently of the stage labels.
        # A launch has sqrt(X) on the data or scratch strip and a destructive
        # read has the inverse pulses in the opposite layer order.
        for r in self.runs.values():
            rows, index, ops = unpack(r["gateBus"])
            blocks = {}
            for i in range(0, len(ops), 128):
                panel = ops[i:i+128]
                blocks[i//128] = [(code, panel.count(code)) for code in (18, 19) if code in panel]
            frames = defaultdict(list)
            for i, n in enumerate(index):
                layer, col = divmod(i, 9)
                for code, pulses in blocks[n]:
                    frames[layer//6].append((col, layer % 6, code, pulses))
            observed = []
            for i, frame in enumerate(rows):
                strip, t = divmod(i, r["terminal"])
                observed.extend((t, strip, *args) for args in frames.get(frame, ()))
            expected = []
            for shot in r["sources"]:
                if shot["kind"] == "Y":
                    slot = r["life"][shot["i"]]["slot"]
                    strip = {"D3": 2, "V2": 3}[slot]
                    expected.extend([(shot["t"] - 6, strip, 7, 0, 18, 7),
                                     (shot["t"] - 6, strip, 7, 5, 18, 5)])
            for shot in r["readers"]:
                self.assertEqual(r["life"][shot["i"]]["slot"], "D4")
                expected.extend([(shot["t"] + 5, 2, 7, 0, 19, 5),
                                 (shot["t"] + 5, 2, 7, 5, 19, 7)])
            self.assertEqual(sorted(observed), sorted(expected))

    def test_failed_prefetch_and_walking_reserve(self):
        r = self.runs["train"]
        first = r["pipeline"]["retirements"][0][0]
        retry = [a for a in r["cultivation"]["attempts"] if a["request"] == 4]
        self.assertEqual([(a["stop"], a["accepted"]) for a in retry], [(3328, False), (3456, True)])
        self.assertTrue(retry[0]["fired"])
        self.assertFalse(retry[1]["fired"])
        self.assertLess(3456, first)
        self.assertEqual(r["deliveries"][1]["held"], first - 3456)
        self.assertEqual([s["t"] for s in r["sources"] if s["kind"] == "accepted"],
                         [d["completed"] for d in r["deliveries"]])

    def test_row_intervals_and_decoder_dispatch(self):
        for r in self.runs.values():
            p = r["pipeline"]
            self.assertGreater(p["snapshots"][1], 0)
            costs = gzip.decompress(base64.b64decode(r["station"]["costs"]))
            gaps = [word >> 9 for word, in struct.iter_unpack("<H", costs)]
            self.assertEqual(len(gaps), r["ticks"])
            self.assertEqual(max(gaps[:r["terminal"]]), p["max_row_gap"])
            self.assertEqual(sum(gaps), r["rtl"]["spatial"]["row_cycles"])
            delayed = [t for t, lag in p["decoder_lag"] if lag > 0]
            self.assertEqual(delayed, [t for shot in r["readers"]
                                       for t in range(shot["t"], shot["t"] + shot["rounds"])])

    def test_bad_stage_cut_verdict_or_decoder_count_is_rejected(self):
        for path in (("pipeline", "decoder_lag", 0, 0),
                     ("pipeline", "stages", 2, "start"), ("pipeline", "y_cuts", 1, 0),
                     ("cultivation", "attempts", 1, "accepted"), ("pipeline", "snapshots", 0),
                     ("pipeline", "retirements", 0, 3), ("pipeline", "bases", 1, 2)):
            with self.subTest(path=path):
                run = deepcopy(self.runs["tht"])
                target = run
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] ^= 1
                with self.assertRaises(ValueError):
                    validate(run)
