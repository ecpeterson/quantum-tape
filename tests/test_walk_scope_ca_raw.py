"""Reconstruct automaton state from raw records without a simulator event log."""

import unittest

from tests.test_walk_scope_ca import HAVE, _fixture

if HAVE:
    from php.walk_scope_ca import replay


@unittest.skipUnless(HAVE, "requires the walking dependencies")
class TestRawMonitor(unittest.TestCase):
    def test_raw_packets_alone(self):
        for accepted in (False, True):
            with self.subTest(accepted=accepted):
                shot, summary = _fixture(accepted)
                reference = replay(shot, summary)
                del shot["trace_ca"], summary["log_records"]
                summary["events"] = len(reference["hits"])
                self.assertEqual(replay(shot, summary), reference)
                shot["first"]["trace"][1]["decoded"][4] ^= 1
                with self.assertRaisesRegex(ValueError, "packet at lap 2"):
                    replay(shot, summary)

    def test_recording_mismatch(self):
        shot, summary = _fixture(False)
        del shot["trace_ca"]
        with self.assertRaisesRegex(ValueError, "hierarchy trace"):
            replay(shot, summary)
        del summary["log_records"]
        with self.assertRaisesRegex(ValueError, "templates"):
            replay(shot, {**summary, "templates": {"S+NARROW": 4}})
        with self.assertRaisesRegex(ValueError, "row counts"):
            replay(shot, {**summary, "events": 7})
