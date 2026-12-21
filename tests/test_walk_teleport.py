"""Regressions for the gate-level experiment, including its causal control cut."""

from importlib.util import find_spec
from itertools import product
import json
from pathlib import Path
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "requires walking dependencies")
class TeleportationTests(unittest.TestCase):
    def test_open_signs_and_complete_comparisons(self):
        from php.walk_teleport_circuit import compile_receiver

        for ref, j in product(("ideal", "tape"), (None, 0, 1)):
            with self.subTest(ref=ref, j=j):
                c = compile_receiver(3, j, reference=ref)
                stats = c.verify()
                self.assertEqual(stats["comparisons"], 112)
                self.assertEqual(stats["reports"], c.body.num_measurements)
                self.assertEqual(stats["output_checks"], 16 if ref == "tape" else 8)

    def test_all_fitting_paths_and_both_directions(self):
        from php.walk_teleport_circuit import matching, route, schedule

        for links in (1, 2, 3):
            path = route(links)
            self.assertEqual(len(path), 2 * links + 1)
            self.assertEqual(path[-1], 6)
            for order in (path, path[::-1]):
                self.assertEqual(set(matching(order, True).prep), set(order[1:]))
                self.assertEqual(set(matching(order, False).read), set(order[:-1]))
            for j in (None, 0, 1):
                self.assertEqual(sum(w.rounds or 7 for _, w in schedule(7, links, "tape", j)), 224)
        with self.assertRaises(ValueError):
            route(4)
        self.assertEqual(matching(route(2), True).joins, ((11, 12), (6, 13)))
        self.assertEqual(matching(route(2), False).joins, ((10, 11), (12, 13)))

    def test_clifford_shadow_scoring(self):
        from php.walk_teleport import assess
        from php.walk_teleport_logical import score, T_STATE

        for r in (T_STATE, (0, 1), (0.8, 0.6j)):
            for a, j, xr, xd, z in product((0, 1), repeat=5):
                error = (
                    (a ^ j) | ((xr ^ xd) << 1) | ((xr ^ a ^ j) << 2) | ((z ^ (j & (a ^ j))) << 3)
                )
                self.assertEqual(assess(r, a, j, error), score(r, a, j, xr=xr, xd=xd, zd=z))
        # The intermediate R convention may change with the lift. When
        # all three final comparisons agree, this preserves the output.
        for j in (0, 1):
            self.assertAlmostEqual(assess(T_STATE, j ^ 1, j, 1)["fidelity"], 1)

    def test_branch_prefix_and_trace(self):
        from php.walk_teleport import Experiment

        e = Experiment(3)
        self.assertEqual(e.base.circuit.signs[1], e.other.circuit.signs[1])
        self.assertEqual(
            e.base.circuit.detectors[: len(e.early.pos)],
            e.other.circuit.detectors[: len(e.early.pos)],
        )
        self.assertLess(e.ready, 12 * 8)
        for draws, coin in e.input_pairs(0.0003, 123, 8):
            result = e.run(draws, coin, trace=True)
            self.assertEqual(result["raw"] ^ (result["repair"] & 1), result["decision"])
            covered = set()
            for winner in result["boxes"]:
                self.assertTrue(covered.isdisjoint(winner["hits"]))
                covered.update(winner["hits"])
                self.assertLessEqual(
                    max(result["hits"][i][0] for i in winner["hits"]), winner["at"]
                )
            if not result["pending"]:
                self.assertEqual(covered, set(range(len(result["hits"]))))

    def test_forced_boundary_faults_filter_and_box_contrast(self):
        from php.walk_teleport import Experiment
        from php.walk_teleport_factory import factory_prefix, handoff_pair

        e = Experiment(3)
        f = factory_prefix(3, 0, 123)
        joined, a = handoff_pair(f, e.base.circuit)
        _, b = handoff_pair(f, e.other.circuit)
        baseline = Experiment(3, filtered=False)
        for coin in (0, 1):
            failure = baseline.run((a, b), coin, factory=joined)
            repaired = e.run((a, b), coin, factory=joined, verify=True)
            self.assertEqual(failure["hit_count"], 3)
            self.assertEqual(repaired["hit_count"], 3)
            self.assertEqual(failure["pending"], 0)
            self.assertAlmostEqual(failure["fidelity"], 0)
            self.assertAlmostEqual(repaired["fidelity"], 1)
            self.assertEqual(repaired["factory"]["checks"], 16)

    def test_viewer_replays(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "walk-teleport-traces.json"
        runs = {r["id"]: r for r in json.loads(path.read_text())["runs"]}
        self.assertEqual(runs["bare"]["faults"], runs["guard"]["faults"])
        self.assertEqual(runs["bare"]["hits"], runs["guard"]["hits"])
        self.assertAlmostEqual(runs["bare"]["fidelity"], 0)
        self.assertAlmostEqual(runs["guard"]["fidelity"], 1)
        self.assertEqual(runs["factory"]["factory"]["checks"], 16)
        self.assertTrue(any(b["r"] >= 4 for b in runs["hierarchy"]["boxes"]))
        for run in runs.values():
            self.assertEqual(len(run["frames"]), 224)
            self.assertEqual(run["deadline"], 192)
            self.assertEqual(run["decision"], run["raw"] ^ (run["repair"] & 1))
            self.assertEqual(run["frames"][71]["joins"], [[10, 11], [12, 13]])
            self.assertEqual(run["frames"][-1]["live"], [9, 10])
