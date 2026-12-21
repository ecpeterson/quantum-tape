"""Bounded station solver, physical witness accounting, and live pin buffering."""

import unittest
from importlib.util import find_spec
from itertools import combinations
from random import Random
from shutil import which
from tempfile import TemporaryDirectory
from unittest.mock import patch

HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_bounded_join import (
        StationGraph,
        bounded_enabled,
        bounded_matching,
        station,
        witness_groups,
    )
    from php.walk_lake_buffer_bound import admit, certify, replay
    from php.walk_lake_program import Measure, pack_sequence
    from php.walk_lake_rtl import RTLRun, compile_rtl
    from php.walk_lake_source_certificate import decode_checked
    from php.walk_lake_sources import SourceShot, _matching, _support, rounds


def odd(chain, n):
    target = set()
    for edge in chain:
        target.symmetric_difference_update(edge)
    target.discard(n)
    return target


@unittest.skipUnless(HAVE, "walking dependencies")
class StationSolverTests(unittest.TestCase):
    def audit(self, graph, actual):
        charged, answer = set(), set()
        for comp, selected, aux in witness_groups(graph, actual):
            self.assertFalse(charged & comp or answer & selected)
            self.assertEqual(odd(comp, graph.n), odd(selected, graph.n))
            self.assertTrue(selected <= aux <= set(graph.edges))
            self.assertLessEqual(len(aux), 4 * len(comp))
            answer.update(selected)
            charged.update(comp)
        self.assertEqual(actual, charged)
        self.assertEqual(answer, graph.solve(odd(actual, graph.n)))
        return answer

    def test_exhaustive_local_witnesses(self):
        # Parallel paths, branches meeting earlier clusters, a closed
        # component, and disconnected port stubs at the same ground.
        for graph in [
            StationGraph(4, combinations(range(5), 2)),
            StationGraph(
                8,
                [
                    (0, 1),
                    (1, 2),
                    (1, 3),
                    (2, 3),
                    (3, 4),
                    (2, 5),
                    (4, 8),
                    (5, 8),
                    (6, 7),
                ],
            ),
            StationGraph(
                9,
                [
                    (0, 1),
                    (1, 2),
                    (2, 3),
                    (3, 4),
                    (4, 5),
                    (5, 6),
                    (6, 7),
                    (7, 8),
                    (8, 9),
                ],
            ),
        ]:
            for mask in range(1 << len(graph.edges)):
                self.audit(
                    graph, {e for i, e in enumerate(graph.edges) if mask >> i & 1}
                )
        g = StationGraph(2, [(0, 2), (1, 2)])
        self.assertEqual(len(list(witness_groups(g, set(g.edges)))), 2)

    def test_long_peeling_and_closed_components(self):
        n = 257
        path = [(v, v + 1) for v in range(n)]
        graph = StationGraph(n, path)
        self.assertEqual(graph.radius, n)
        self.assertEqual(graph.solve({0}), set(path))
        closed = StationGraph(n, path[:-1])
        self.assertEqual(closed.solve({0, n - 1}), set(path[:-1]))
        with self.assertRaisesRegex(ValueError, "infeasible"):
            closed.solve({1})

    def test_dense_checked_graph_and_full_labels(self):
        random = Random(123)
        with (
            bounded_matching(),
            patch(
                "php.walk_lake_source_certificate.checked_chain",
                side_effect=AssertionError("unbounded matcher"),
            ),
        ):
            self.assertTrue(bounded_enabled.get())
            for kind in "TY":
                g = _matching(7, kind, 2e-6, 2e-7)
                graph, labels = station(g)
                for n in (0, 1, 9, 47, 300, len(graph.edges)):
                    actual = set(random.sample(graph.edges, n))
                    answer = self.audit(graph, actual)
                    bits = np.zeros(graph.n, dtype=np.uint8)
                    bits[list(odd(actual, graph.n))] = 1
                    expected = np.zeros(g.num_fault_ids, dtype=np.uint8)
                    for edge in answer:
                        for j in labels[edge]:
                            expected[j] ^= 1
                    np.testing.assert_array_equal(
                        decode_checked(g, [bits])[0], expected
                    )
        self.assertFalse(bounded_enabled.get())

    def test_sizes_and_refused_profiles(self):
        plan = certify(7)
        self.assertEqual((plan["T"]["clocks"], plan["Y"]["clocks"]), (2611, 3399))
        self.assertEqual(plan["design"]["upstream_bits"], 229376)
        for d, reservation, period, depth in [
            (7, 4000, 100, 64),
            (17, 18000, 110, 256),
        ]:
            a = admit(d, reservation=reservation)
            self.assertEqual((a.period, a.depth), (period, depth))
            with self.assertRaisesRegex(ValueError, "upstream rows"):
                admit(d, reservation=reservation, depth=a.reader_rows - 1)
            with self.assertRaisesRegex(ValueError, "clocks per round"):
                admit(d, reservation=reservation, period=a.min_period - 1)

    def test_saturated_service_every_hop_phase(self):
        # One non-preemptive server with full work on every arriving row.
        # Ignore the two downstream waiting slots for this stricter check.
        for d, budget in zip(
            range(7, 18, 2), (4000, 5000, 8000, 11000, 13000, 18000), strict=True
        ):
            a = admit(d, reservation=budget)
            for shift in range(a.pitch):
                for acquire, extra, claimed in (
                    (0, 0, a.launch_slack),
                    (a.pitch, 0, a.reader_slack),
                    (a.pitch, a.pitch, a.restart_slack),
                ):
                    finish = acquire * a.period + budget
                    size = 0
                    for i in range(a.guard + extra):
                        start = max(finish, i * a.period)
                        size = max(size, (start + a.period - 1) // a.period - i)
                        finish = start + a.row + d * ((shift + i) % a.pitch == 0)
                    slack = (a.guard + extra) * a.period - finish - a.control
                    self.assertGreaterEqual(slack, claimed)
                    self.assertGreaterEqual(claimed, 0)
                    self.assertLessEqual(size, a.depth)
                    self.assertEqual(size, a.launch_rows + acquire)


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus"
)
class ProtectedStationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.plan = certify(7)["design"]
        cls.exe = compile_rtl(
            build=tmp.name, protected=True, reader_depth=cls.plan["depth"]
        )

    def test_raw_fixed_budget(self):
        run = replay(self.exe, self.plan, raw=True)
        self.assertEqual(run["rtl"]["spatial"]["source_rows"], 40)
        self.assertEqual(run["rtl"]["spatial"]["upstream_rows"], 56)
        self.assertEqual((run["terminal_tick"], run["mid"]), (4368, 3))

    def test_nonempty_launch_and_full_fifo(self):
        # Raw detector and observable flips from the original Stim 1.16
        # sample (seed 1234, 128 shots, p=0.0006). A different SIMD width
        # can give a batch without this combination. Recompute the actual
        # bounded correction on each record before testing the FIFO.
        records = {
            "T": ((25, 46, 70, 342), 1, 0, ((6, 6),)),
            "Y": ((187, 229, 371), 0, 1, ((2, 10), (2, 12), (4, 8))),
        }
        with bounded_matching():
            for kind, (hits, x, z, raw_checks) in records.items():
                graph = _matching(7, kind, 0.0006, 0.0006 / 10)
                _, ports = _support(7, kind)
                syndrome = np.zeros(graph.num_detectors, dtype=np.uint8)
                syndrome[list(hits)] = 1
                correction = decode_checked(graph, [syndrome])[0]
                shot = SourceShot(
                    rounds(7, kind), hits, x, z, raw_checks,
                    int(correction[0]), int(correction[1]),
                    tuple(
                        q for q, v in zip(ports, correction[2:], strict=True) if v
                    ),
                )
                self.assertEqual((shot.x, shot.z), (0, 0))
                self.assertTrue(shot.correct_checks and shot.checks)
                wire = pack_sequence([Measure(4, reset=kind, dest=3).to_bytes()])
                previous = None
                for extra, peak, delay in [(0, 0, 0), (6400, 64, 0), (6401, 64, 1)]:
                    with (
                        self.subTest(kind=kind, extra=extra),
                        patch("php.walk_lake_pair.sample", return_value=[shot]),
                    ):
                        sim = RTLRun(
                            executable=self.exe,
                            protected=True,
                            p=0,
                            seed=1,
                            source_extra=extra,
                        )
                        result = sim.execute_sequence(wire)
                        self.assertTrue(result["released"])
                        self.assertTrue(sim.ch.hits)
                        self.assertEqual(
                            sim.rtl["pins"]["checked_hits"], len(sim.ch.hits)
                        )
                        stats = sim.rtl["spatial"]
                        self.assertEqual(stats.get("source_rows", 0), peak)
                        self.assertEqual(stats["stall_clocks"], delay)
                        record = (
                            sim.decisions,
                            sim.rtl["outframe"],
                            result["residual"],
                        )
                        if previous is not None:
                            self.assertEqual(record, previous)
                        previous = record


if __name__ == "__main__":
    unittest.main()
