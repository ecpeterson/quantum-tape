"""Clock alignment, filter and sparse-state checks for the factory trace."""

import unittest
from hashlib import sha256
from importlib.util import find_spec

HAVE = all(find_spec(p) for p in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_hierarchy import Hierarchy
    from php.walk_scope_ca import _grid, _key_for, _plan, _verify_actions, replay


def _fixture(accept):
    """Artificial detector-monitor stimulus with a flipped receiver readout.

    The branch itself is a fixture. The physical factory replay independently
    checks each adaptive choice against the RTL. All non-receiver signs here
    are zero, so a readout flip in receiver round 0 must cause two equal-site
    hits in successive rows and make no change to the release packet.
    """
    d = 5
    width = 84
    trace = []
    events = []
    digest = sha256()
    count = 0
    stats = dict(rows=4 * width, packets=4, pending_packets=0, live_hits=0, live_promotions=0)
    for i, template in enumerate(("INIT", "CHECK", "WAIT_OUT", "ACCEPT" if accept else "REJECT")):
        key = _key_for(template)
        plan = _plan(d, *key)
        packed = bytes((plan.rounds[-1].stop + 7) // 8)
        digest.update(packed)
        count += sum(len(g.labels) for g in plan.rounds)
        trace.append(
            dict(
                lap=i + 1,
                template=template,
                packed=packed.hex(),
                events=0,
                raw=[0] * 14,
                decoded=[0] * 14,
            )
        )
        events.append(dict(kind="commit", op=key[0], word=0, pending=[], t=(i + 1) * width + d))
    if accept:
        count += d * (d * d - 1)
        packed = bytes([1]) + bytes(d * (d * d - 1) // 8 - 1)
        digest.update(packed)
        trace.append(dict(lap=5, template="PARK", packed=packed.hex(), events=2))
        stats.update(rows=stats["rows"] + d, hits=2)
    shot = dict(seed=0, d=d, p=0, idle=0, trace_ca=events, first=dict(trace=trace))
    summary = dict(
        seed=0,
        d=d,
        laps=4,
        reports_sha256=digest.hexdigest(),
        detectors=count,
        log_records=4,
        stream=stats,
    )
    return shot, summary


@unittest.skipUnless(HAVE, "requires the walking dependencies")
class TestScopeCA(unittest.TestCase):
    def test_receiver(self):
        result = replay(*_fixture(True))
        self.assertEqual(
            result["hits"], [[336, 0, 2, "X", "receiver", 0], [337, 0, 2, "X", "receiver", 24]]
        )
        rows = result["rows"]
        self.assertEqual(len(rows), 341)
        self.assertEqual([r[2] for r in rows[-5:]], [[0], [0, 1], [], [], []])
        self.assertEqual(rows[338][3], [["unit", 0, 1, 0]])
        self.assertEqual(rows[88][4], 1)
        self.assertEqual(rows[89][4], 2)
        self.assertEqual(rows[-1][4:], [4, 0, 0])
        self.assertEqual(result["events"][-1]["t"], 341)

    def test_drain(self):
        shot, summary = _fixture(False)
        result = replay(shot, summary)
        self.assertEqual(len(result["rows"]), 341)
        self.assertEqual(result["rows"][-1], [0, 0, [], [], 4, 0, 0])
        self.assertFalse(result["grids"])
        shot["first"]["trace"][0]["decoded"][3] = 1
        with self.assertRaisesRegex(ValueError, "packet at lap 1"):
            replay(shot, summary)

    def test_loss_or_reuse(self):
        with self.assertRaisesRegex(ValueError, "filter mismatch"):
            _verify_actions([[0, 1, [], []]])
        with self.assertRaisesRegex(ValueError, "unavailable"):
            _verify_actions([[0, 1, [], [["unit", 0, 0, 0]]]])

    def test_grid(self):
        grid = Hierarchy(7)
        grid.advance({(5, 0): 1})
        self.assertEqual(_grid(grid)[0], [[5, 0, 0, 0, 0, 0, 0]])
        for _ in range(10):
            grid.advance({})
        self.assertIn([6, 0, -1, -1, -1, -1, 4], _grid(grid)[0])
        grid.advance({})
        self.assertIn([6, 0, -1, -1, -1, -1, 2], _grid(grid)[0])
        grid.advance({})
        self.assertIn([4, 0, 0, 0, 0, 0, 0], _grid(grid)[1])


if __name__ == "__main__":
    unittest.main()
