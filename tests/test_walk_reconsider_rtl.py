"""End-to-end sparse decoder and queue tests."""

import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

HAVE = find_spec("stim") and find_spec("pymatching") and which("c++")
if HAVE:
    import numpy as np

    from php.walk_noisy import attempt
    from php.walk_reconsider_bench import compile_processor, pauses, run
    from php.walk_reconsider_clock import Timed
    from php.walk_reconsider_pressure import analyze
    from php.walk_service_trials import limits, stretch


@unittest.skipUnless(HAVE, "requires walking dependencies and C++")
class IntegrationTests(unittest.TestCase):
    def test_batched_thresholds(self):
        d = 5
        ticks = np.random.default_rng(1223).integers(2, 153, (5, 124 * 84 + d))
        caps = [0, 8, 64, None]
        refs = [analyze(t.tolist(), d, budgets=[85], capacities=caps[:-1]) for t in ticks]
        for i, limit in enumerate(limits(ticks, d, caps)):
            budgets = sorted(r["thresholds"][i]["min_budget"] for r in refs)
            self.assertEqual(limit["minimum_budget"]["median"], budgets[2])
            self.assertEqual(limit["minimum_budget"]["max"], budgets[-1])
            cap = caps[i]
            if cap is None:
                continue
            row = stretch(ticks, d, cap, 85)
            holds = [r["runs"][0]["elastic"][i]["extra_rounds"] for r in refs]
            self.assertEqual(row["extra_rounds"]["mean"], sum(holds) / len(holds))
            self.assertEqual(
                [sum(c for _, c in pauses(x.tolist(), d, 85, cap)) for x in ticks], holds
            )

    @unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus Verilog")
    def test_full_feedback_and_service_counts(self):
        d, seed = 5, 41270
        engine = Timed(d, 0.001, seed, 1)
        engine.raw = True
        report = attempt(engine, 1, seed, 0.001, capture=True)
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            compile_processor(root, d, 3, 64)
            stats = run(report, root, root / "tape", budget=50, waiting=3, capacity=64)
            import json

            rows = json.loads((root / "tape" / "service.json").read_text())
            np.testing.assert_array_equal(engine.counts[0], np.array(rows)[:, :2])
        self.assertEqual(stats["laps"], 124)
        self.assertGreater(stats["measured"]["extra_rounds"], 0)
        self.assertGreater(stats["exact_calls"], 0)
