"""Shared-prefix decoder comparisons from sparse physical records."""

import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np

    from php.walk_dual import DualMachine
    from php.walk_failure import blocks, record
    from php.walk_failure_pair import compare


@unittest.skipUnless(HAVE, "requires walk extras")
class PrefixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = TemporaryDirectory()
        cls.addClassCleanup(root.cleanup)
        cls.directory = Path(root.name)
        cls.n = 32
        cls.report = record(cls.directory, 3, cls.n, 5, p=0.0002)
        cls.first = np.empty((124, cls.n), np.uint8)
        cls.pred = np.empty((124, cls.n), np.uint16)
        cls.wrong = np.empty((124, cls.n), np.uint8)
        for j in range(124):
            with np.load(cls.directory / f"{j + 1}.npz") as data:
                cls.pred[j] = data["pred"]
                cls.wrong[j] = data["wrong"]
                for _, _, _, ids, events in blocks(data):
                    cls.first[j, ids] = events[:, 0]
                if j == 121:
                    cls.checks = data["checks"]

    def test_replaying_the_driver(self):
        path = self.directory / "driver.npz"
        stats = compare(self.directory, DualMachine(3, 0.0002, 0.00002, 88), self.n, path)
        self.assertEqual(stats["totals"]["compared"], 15 * self.n)
        self.assertEqual(stats["totals"]["diverged"], 0)
        self.assertEqual(stats["totals"]["both_mismatch"], self.report["wrong_s"])
        self.assertEqual(stats["at_check"]["both_accept"], self.report["accepted"])
        self.assertEqual(stats["at_check"]["same_branch_and_reply"], self.n)
        with np.load(path) as replay:
            np.testing.assert_array_equal(replay["packets"], self.pred)
            self.assertFalse(replay["ends"].any())

    def test_first_branch_and_reply(self):
        # Allocate interventions by the recorded outcomes, avoiding assumptions
        # on individual Stim sample bits. No physical truth goes to the decoder.
        change = np.zeros((124, self.n), np.uint16)
        ends = np.zeros(self.n, int)
        lane = np.flatnonzero(self.wrong[-1])[0]
        wrong = np.flatnonzero(self.wrong[:, lane])[0]
        change[wrong, lane] = 1 << 10
        ends[lane] = wrong + 1
        early = np.flatnonzero(self.wrong[-1] == 0)[0]
        change[1, early] = 2  # X1 after CX0 reaches the dock through three SWAPs
        ends[early] = 7
        pass_lanes = np.flatnonzero((self.checks == 0) & (ends == 0))
        fail_lanes = np.flatnonzero((self.checks != 0) & (ends == 0))
        a, b, c = pass_lanes[:3]
        u, v = fail_lanes[:2]
        change[121, a] = 1 << 10
        change[121, u] = int(self.checks[u]) << 10
        ends[[a, u]] = 122
        # Two different *nonzero* check words still take the same discard.
        change[121, v] = (int(self.checks[v]) ^ (1 if self.checks[v] != 1 else 2)) << 10
        change[123, b] = 1
        ends[b] = 124
        # Moving X4 by one lap across T also flips the parity, with no
        # change to either the adaptive choice or the outgoing frame.
        change[5, c] = 16
        change[6, c] = 16 | (1 << 10)

        clock = np.zeros(self.n, int)
        first = self.first

        class Probe(DualMachine):
            def decode_rows(self, key, following, events, out, ids):
                t = clock[ids]
                # Reverse-order endpoints carry different values per shot,
                # across splits and recombinations of S and DUMP batches.
                events[:, 0] ^= ((t > 0) & ((ids + t) % 2 == 1)).astype(np.uint8)
                np.testing.assert_array_equal(events[:, 0], first[t, ids])
                answer = super().decode_rows(key, following, events, out, ids)
                if out:
                    answer[:, -1] = (ids + t + 1) % 2
                answer[:, :14] ^= ((change[t, ids, None] >> np.arange(14)) & 1).astype(np.uint8)
                clock[ids] += 1
                return answer

        path = self.directory / "perturbed.npz"
        stats = compare(self.directory, Probe(3, 0.0002, 0.00002, 84), self.n, path)
        with np.load(path) as replay:
            np.testing.assert_array_equal(replay["ends"], ends)
        np.testing.assert_array_equal(clock, np.where(ends == 0, 124, ends))
        totals = stats["totals"]
        self.assertEqual(totals["diverged"], 2)
        for field in (
            "via_incoming",
            "via_parity",
            "rolling_only_mismatch",
            "matching_only_mismatch",
        ):
            self.assertEqual(totals[field], 1)
        for t in stats["t_requests"]:
            self.assertEqual(t["compared"], np.count_nonzero((ends == 0) | (ends >= t["lap"])))
            self.assertEqual(t["diverged"], np.count_nonzero(ends == t["lap"]))
        summary = stats["at_check"]
        self.assertEqual(summary["reached_check"], self.n - 2)
        self.assertEqual(summary["rolling_reject_only"], 1)
        self.assertEqual(summary["matching_reject_only"], 1)
        self.assertEqual(summary["different_release_frame"], 1)
        self.assertEqual(summary["same_branch_and_reply"], self.n - 5)
