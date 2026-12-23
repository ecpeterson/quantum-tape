"""Check the serial B machine through decoder, physical endpoint and frames."""

from importlib.util import find_spec
from shutil import which
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching", "networkx"))
if HAVE:
    from php.walk_lake_pins import PipelinePins
    from php.walk_lake_pipeline import Pipeline, Schedule, benchmark, branch_error
    from php.walk_lake_pipeline_rtl import build, replay
    from php.walk_lake_sources import SourceShot
    from tests.test_walk_lake_direct_rtl import report_errors


@unittest.skipUnless(HAVE and which("iverilog") and which("vvp"), "walking dependencies and Icarus")
class PipelineRTLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.folder = temporary.name
        cls.program = build(cls.folder)

    def run_job(self, name, *, seed=1, p=3e-5, limit=3, strike=(), prefetch=True, upset=False,
                faults=()):
        wire = Schedule(fixed_y=True, prefetch=prefetch).pack(benchmark(name, limit=limit))
        sim = Pipeline(seed=seed, p=p)
        pins = PipelinePins(sim.ch)
        for fault in faults:
            sim.ch.add_idle_fault(*fault)
        expected = sim.execute_sequence(wire, strikes=strike)
        self.assertFalse(sim.ch.idle_faults)
        results = replay(self.folder, self.program, wire, sim, pins, stall=True, upset=upset)
        if expected["released"]:
            self.assertLess(branch_error(sim, name), 1e-12)
        return sim, results

    def test_local_h_retry_and_rail_loss(self):
        sim, r = self.run_job("tht", seed=1023, strike=(5,), upset=True)
        self.assertEqual((r["rows"], r["contacts"], r["attempts"]), (14224, 2, 3))
        self.assertEqual(r["bases"], [(3096, 0, 0), (13464, 5, 1)])
        self.assertEqual(r["y_cuts"], [(4592, 0), (6336, 0), (8048, 0), (13792, 1)])
        self.assertEqual(r["y_results"][-1], (13808, 1))
        self.assertEqual([v[0] for v in r["retirements"]], [3808, 10080, 14224])
        self.assertEqual(r["expanded"], 16 * (2 + 4))
        self.assertEqual(r["checked_hits"], len(sim.ch.hits))
        self.assertGreater(r["seam_hits"], 0)
        self.assertEqual(sim.deliveries[1]["held"], 736)

    def test_nonzero_launch_and_late_reader(self):
        # Both outputs of the local matcher matter. Inject the same
        # directed record on D and V, with a nonzero corrected face.
        shot = SourceShot(16, (), 0, 1, ((6, 4),), 0, 1, ((2, 4),))
        q = (12, 8)
        with (patch("php.walk_lake_pair.sample", return_value=[shot]) as sources,
              report_errors(q) as readers):
            sim, r = self.run_job("tht", p=0, prefetch=False, faults=(
                (3423, "D4", q, "Y"), (3425, "D1", (2, 8), "X"),
                (3439, "D2", (2, 8), "Y"),
            ))
        self.assertEqual((sources.call_count, readers.call_count), (3, 2))
        self.assertTrue(all(s["correct_z"] for s in sim.ch.readers))
        self.assertEqual(r["expanded"], 16 * (2 + 5))
        self.assertEqual(r["checked_hits"], len(sim.ch.hits))
        self.assertGreater(r["checked_hits"], 0)

    def test_full_packet_train(self):
        sim, r = self.run_job("train", strike=(4,))
        self.assertEqual([a[1] for a in r["retirements"]], [0, 4, 8, 12])
        self.assertEqual(r["contacts"], 4)
        self.assertEqual(r["checked_hits"], len(sim.ch.hits))
        self.assertEqual(r["rows"], 14224)

    def test_exhaustion_on_demand_and_behind_readout(self):
        for i, end in ((0, 128), (4, 3808)):
            with self.subTest(failed_take=i):
                sim, r = self.run_job("pair", limit=1, strike=(i,), upset=True)
                self.assertEqual(sim.requests[-1]["status"], "exhausted")
                self.assertFalse(r["aborted"])
                self.assertEqual((r["rows"], r["contacts"]), (end, i // 4))

    def test_decoder_can_stop_before_herald(self):
        sim, r = self.run_job("single", p=.001)
        self.assertTrue(r["aborted"])
        self.assertEqual(r["attempts"], 1)
        self.assertLess(r["rows"], sim.ch.t)
        self.assertFalse(r["retirements"])


if __name__ == "__main__":
    unittest.main()
