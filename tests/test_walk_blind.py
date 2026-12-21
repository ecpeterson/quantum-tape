"""Replay the decoder without access to the simulator's chosen path."""
from copy import deepcopy
from importlib.util import find_spec
from shutil import which
import unittest


HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_blind import replay, verify
    from php.walk_noisy import Machine, attempt


@unittest.skipUnless(HAVE, "needs optional walking packages")
class BlindTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = Machine(3, p=.0001, idle=.00001, seed=19, raw=True)
        cls.report = attempt(cls.engine, shots=3, seed=42, capture=True)
        cls.words = verify(cls.report, cls.engine)

    def test_only_reports(self):
        self.assertEqual(len(self.words), 124)
        self.assertGreater(self.report["first"]["trace"][123]["events"], 0)
        # Keep only calibrated priors, design, and physical outcomes.
        bare = {k: self.report[k] for k in ("d", "p", "idle", "slack")}
        bare["first"] = {"trace": [dict(packed=row["packed"])
                                   for row in self.report["first"]["trace"]]}
        self.assertEqual(replay(bare, self.engine), self.words)

    def test_incorrect_adaptive_metadata(self):
        wrong = deepcopy(self.report)
        row = wrong["first"]["trace"][8]
        row["template"] = "DUMP" if row["template"] == "S" else "S"
        self.assertEqual(replay(wrong, self.engine), self.words)
        with self.assertRaisesRegex(ValueError, "lap 9 has inconsistent template"):
            verify(wrong, self.engine)

    def test_receiver_and_rejection(self):
        engine = Machine(3, p=0, idle=0, seed=3, raw=True)
        clean = attempt(engine, shots=1, seed=22, capture=True)
        self.assertEqual(verify(clean, engine)[-1]["template"], "ACCEPT")
        # The receiver prefix participates in the release-frame estimate.
        clean["first"]["trace"].pop()
        with self.assertRaisesRegex(ValueError, "missing raw reports"):
            replay(clean, engine)
        rejected = attempt(engine, shots=1, seed=22, raw_p=.5, capture=True)
        self.assertEqual(verify(rejected, engine)[-1]["template"], "REJECT")
        self.assertEqual(len(rejected["first"]["trace"]), 124)

    @unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
    def test_controller_rtl(self):
        from tests.test_walk_frame import _job, _simulate
        self.assertEqual(_simulate(3, _job(3, {0: 1}, self.words)), 7118)
