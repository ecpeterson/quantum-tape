"""A live stream has no access to the suffix provided to the batch kernel."""

import unittest
from collections import Counter
from importlib.util import find_spec
from shutil import which

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    import pymatching

    from php.walk_failure import words
    from php.walk_failure_holdout import report
    from php.walk_failure_paths import components
    from php.walk_offers import Offers
    from php.walk_reconsider import Reconsider, _library


@unittest.skipUnless(HAVE, "requires walk extras")
class PathTests(unittest.TestCase):
    def test_components_do_not_merge_distinct_boundary_exits(self):
        # Independent pairs in two places. One component straddles the
        # chosen interval and the other lies strictly in the bulk.
        ledger = Counter()
        paths = [(i, -1, i % 2, "exit") for i in range(4)]
        edges = [(0, 1), (2, 3)]
        self.assertEqual(components(paths, edges, {(0, 1): 2}, 1, 4, ledger), (2, 1))
        self.assertEqual(ledger, {"components": 1, "two_exits_only": 1})
        with self.assertRaisesRegex(ValueError, "unclosed"):
            components(paths, edges[:1], {}, 1, 4, Counter())


@unittest.skipUnless(HAVE and which("c++"), "requires walk extras and C++")
class StreamTests(unittest.TestCase):
    def test_shortest_walk_triples(self):
        from php.walk_reconsider_residual import trial

        rows = trial(shots=0)["challenge"]
        self.assertEqual([r["distinct"] for r in rows], [26247, 23084])
        for row in rows:
            self.assertGreater(row["rolling_wrong"], row["wrong_by_steps"][8])
            self.assertGreater(row["wrong_by_steps"][8], row["wrong_six"])
            self.assertEqual(row["wrong_bounded"], 0)

    def test_isolated_solver(self):
        # The direct graph metric makes the cost of each selected edge
        # visible in its own output bit. Compare every subset of two K6s
        # and a separate oversized component with the original kernel.
        graph = pymatching.Matching()
        costs = []
        for a in range(19):
            graph.add_boundary_edge(a, weight=10, fault_ids=len(costs))
            costs.append(10)
            group = 0 if a < 6 else 6 if a < 12 else 12
            for b in range(group, a):
                cost = 10 + (2 * a + 3 * b) % 9
                graph.add_edge(a, b, weight=cost, fault_ids=len(costs))
                costs.append(cost)
        net = Offers(graph, 1, steps=0, passes=1, refine=0)
        events = np.zeros((4096, 19), np.uint8)
        events[:, :12] = (np.arange(4096)[:, None] >> np.arange(12)) & 1
        events[:, 12:] = 1
        before = net.decode_batch(events)
        _library(8).enable_six(net.ptr)
        after = net.decode_batch(events)
        # Seven hits never enter the small solver. Both smaller components
        # are independent of this one even when all 19 vertices are live.
        cut = 2 * (6 + 15)
        np.testing.assert_array_equal(after[:, cut:], before[:, cut:])
        events[:, 12:] = 0
        expected = graph.decode_batch(events)
        np.testing.assert_array_equal(after[:, :cut] @ costs[:cut], expected @ costs)
        self.assertTrue(np.any(after != before))

    def test_live_issue_and_seam_transfer(self):
        d = 3

        def key(op):
            return (op, False, "")

        route = [
            key("INIT"),
            key("CX0"),
            key("XC1"),
            key("SWAP1"),
            key("SWAP2"),
            key("SWAP3"),
            key("T"),
            ("WAIT", True, "T"),
            key("S"),
            key("CHECK"),
            ("WAIT", False, "CHECK"),
            key("REJECT"),
            None,
        ]
        for stride in [1, 3]:
            with self.subTest(stride=stride):
                rng = np.random.default_rng(12083)
                batch, live = [
                    Reconsider(
                        d,
                        0.001,
                        0.0001,
                        0,
                        stride=stride,
                        six=stride == 3,
                        weighted="bounded" if stride == 3 else True,
                    )
                    for _ in range(2)
                ]
                line = live.stream()
                line.issue(route[0])
                for current, nxt in zip(route, route[1:]):
                    g = batch.make_decoder(current, nxt)
                    out = batch.geometry(current)[1]
                    events = (rng.random((1, g.end)) < 0.052).astype(np.uint8)
                    start = line.t
                    # The overlapping region of this synthetic batch
                    # contains unrelated bits. It must be ignored.
                    ans = batch.decode_rows(current, nxt, events, out, [4])
                    if start:
                        self.assertEqual(start, d)
                    for t in range(start, g.nt + (d if nxt else 0)):
                        if t == g.nt // 2 - 6 and line.following is ...:
                            line.issue(nxt)
                        a, b = g.cuts[t : t + 2]
                        line.push(events[0, a:b])
                    self.assertEqual(line.retire(current), words(ans[:, :14])[0])
                    if nxt:
                        k, pending, future = batch.live[4]
                        np.testing.assert_array_equal(line.buffer, pending)
                        self.assertEqual(line.banks[0], future)
                        self.assertEqual(line.key, k)
                self.assertFalse(batch.live)
                self.assertFalse(line.buffer.size)
                self.assertEqual(live.stats, batch.stats)
                np.testing.assert_array_equal(live.service, batch.service)
                self.assertGreater(live.service[15], 0)

    def test_clock_and_parameter_errors(self):
        with self.assertRaises(ValueError):
            Reconsider(3, 0.001, 0.0001, 0, stride=5)
        line = Reconsider(3, 0.001, 0.0001, 0).stream()
        key = ("INIT", False, "")
        with self.assertRaises(ValueError):
            line.issue(("CX0", False, ""))
        line.issue(key)
        with self.assertRaises(ValueError):
            line.retire(key)
        with self.assertRaises(ValueError):
            line.issue(("CX0", False, ""))
        g = line.g
        for t in range(g.nt // 2 - 6):
            line.push(np.zeros(g.cuts[t + 1] - g.cuts[t], np.uint8))
        with self.assertRaisesRegex(ValueError, "missing successor"):
            line.push(np.array([], np.uint8))

    def test_paired_trials(self):
        # With no circuit faults the three decoders follow exactly
        # the same physical path, including the injection and release.
        result = report(d=3, shots=8, p=0.0)
        for row in result["paired"].values():
            self.assertEqual(row["identical_choices"], 8)
            self.assertEqual(row["gained"] + row["lost"], 0)
        for row in result["runs"].values():
            self.assertEqual(row["events"], 0)
