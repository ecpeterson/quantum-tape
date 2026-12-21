"""Check raw syndrome stitching on the actual moving factory schedule."""
from copy import deepcopy
from importlib.util import find_spec
import unittest

if find_spec("stim"):
    from php.walk_factory import run
    from php.walk_lap import compile_lap
    from php.walk_syndrome import SyndromeStream, _record_order, audit


def flip(shot, lap, m):
    """Replay one readout fault against the same executed branch schedule."""
    row = shot["trace"][lap-1]
    bits = bytearray.fromhex(row["packed"])
    bits[m//8] ^= 1 << (m % 8)
    return {**shot, "trace": [dict(r, packed=bits.hex()) if r is row else r
                              for r in shot["trace"]]}


@unittest.skipUnless(find_spec("stim"), "optional Stim dependency")
class SyndromeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shot = run(3, save_records=True, slack=1)

    def test_whole_run(self):
        # Discard simulation truth, logical syndromes and all reported signs.
        rows = [{key: row[key] for key in ("lap", "op", "source", "wait_for", "records", "packed")}
                for row in self.shot["trace"]]
        report = audit(dict(d=3, trace=rows, measurements=self.shot["measurements"]))
        self.assertEqual(report["events"], [])
        self.assertEqual(report["laps"], 124)
        self.assertEqual(report["interfaces"], 4976)
        self.assertEqual(report["kinds"]["source"], 15*21)
        self.assertEqual(report["detectors"], sum(report["kinds"].values()))
        self.assertEqual(report["final_checks"], 8)
        self.assertLess(report["peak_bits"], 256)

    def test_join_after_idle(self):
        events = audit(flip(self.shot, 1, 3078))["events"]
        self.assertEqual(events, [
            dict(lap=1, round=55, kind="memory", basis="Z", site=[35, 5]),
            dict(lap=2, round=0, kind="interface", basis="Z", site=[34, 6]),
        ])

    def test_immediate_event(self):
        meter = SyndromeStream(3)
        n = meter.begin("INIT")[0]
        raw = bytes.fromhex(self.shot["trace"][0]["packed"])
        first = [(raw[i//8] >> (i % 8)) & 1 for i in range(n)]
        first[0] ^= 1
        self.assertEqual(meter.push(first), [
            dict(lap=1, round=0, kind="init", basis="X", site=[0, 2])])
        with self.assertRaises(ValueError):
            meter.begin("CX0")
        with self.assertRaises(ValueError):
            meter.summary()

    def test_join_after_source(self):
        for action in ("S", "DUMP"):
            index = next(i for i, row in enumerate(self.shot["trace"]) if row["op"] == action)
            previous = self.shot["trace"][index-1]
            code = compile_lap(3, previous["op"], previous["source"], previous["wait_for"])
            _, fixed, _ = _record_order(code, 3, True)
            events = audit(flip(self.shot, index, fixed[-1][-1]))["events"]
            self.assertEqual(events, [
                dict(lap=index, round=55, kind="source", basis="mixed", site=[42, 6]),
                dict(lap=index+1, round=0, kind="interface", basis="Z", site=[42, 6]),
            ])

    def test_missing_or_corrupt_records(self):
        shot = deepcopy(self.shot)
        row = shot["trace"][0]
        row["packed"] = row["packed"][:-2]
        with self.assertRaisesRegex(ValueError, "record size"):
            audit(shot)
        del row["packed"]
        with self.assertRaisesRegex(ValueError, "save_records"):
            audit(shot)
        with self.assertRaisesRegex(ValueError, "interface"):
            audit(dict(shot, trace=shot["trace"][1:]))
