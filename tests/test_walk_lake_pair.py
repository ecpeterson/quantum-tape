import unittest
from importlib.util import find_spec

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_channel import Channel, meter, wire
    from php.walk_lake_pair import Run
    from php.walk_lake_route import Contact


@unittest.skipUnless(HAVE, "walking dependencies")
class TwoRings(unittest.TestCase):
    def test_live_retry(self):
        # A Z on one seed anticommutes with two of the four CHECK signs.
        # The full acquisition and correction path remains live on D0..D4.
        run = Run(p=0, strike=True)
        a = run.execute(coin=1)
        self.assertEqual([x["syndrome"] for x in a["attempts"]], [3, 0])
        self.assertEqual([s["right"] for s in run.steps[34:70:35]], ["CX", "WAIT"])
        self.assertEqual([s["left"] for s in run.steps[34:70:35]], ["REJECT", "PORT"])
        self.assertEqual(run.steps[-1]["right"], "FIX1")
        self.assertAlmostEqual(a["fidelity"], 1)
        self.assertTrue(a["released"])
        self.assertEqual(len(run.ch.sources), 61)
        self.assertEqual(len(run.decisions), 33)
        second = run.attempts[1]["start"]
        port = run.steps[69]["stop"]
        for slot in ("D0", "D1", "D2", "D3", "D4"):
            self.assertTrue(
                any(
                    p.slot == slot
                    and p.birth < second
                    and (p.end is None or p.end >= port)
                    for p in run.ch.geo.life
                )
            )

    def test_dock_prefix_is_causal(self):
        runs = [Run(seed=3, p=2e-6) for _ in range(2)]
        results = [r.execute(coin=j) for j, r in enumerate(runs)]
        self.assertEqual([a["installed"] for a in results], [0, 1])
        self.assertEqual(runs[0].steps[:-1], runs[1].steps[:-1])
        t = runs[0].decisions[-1]["t"]
        a, b = [[h for h in r.ch.hits if h[0] < t] for r in runs]
        self.assertTrue(a)
        self.assertEqual(a, b)
        for r, x in zip(runs, results):
            self.assertEqual(r.decisions[-1]["t"], t)
            self.assertGreater(x["faults"], 1000)
            self.assertTrue(x["released"])
            self.assertAlmostEqual(x["fidelity"], 1)
            self.assertFalse(r.ch.ca.residual()[0])
            self.assertEqual(r.ch.cal.timers, (7, 12, 36, 108))
            for c in r.ch.links:
                self.assertGreaterEqual(c.stop - c.start, 2 * r.ch.cal.drain)
            for m in r.steps:
                self.assertEqual(m["stop"] % r.ch.cal.revolution, 0)

    def test_exhausted(self):
        a = Run(p=0, strike=True)
        r = a.execute(limit=1)
        self.assertTrue(r["exhausted"])
        self.assertFalse(r["released"])
        self.assertNotIn("fidelity", r)
        self.assertEqual(a.steps[-1]["left"], "REJECT")

    def test_unclosed_charge_blocks_feedback(self):
        run = Run(p=0)
        # Force a receiver arrival in open D0, as distinct from
        # a negative distillation check. There is no valid sign.
        run.ch.ca._receive(0, {(0, 0, 3, 1): 1})
        a = run.execute()
        self.assertTrue(a["rejected"])
        self.assertFalse(a["released"])
        self.assertNotIn("fidelity", a)
        self.assertEqual(run.decisions, [])

    def test_guard_strip(self):
        # A flipped last expansion of the left square and a prior hit are
        # opposite ends of one measurement error across a change of chart.
        for s in (0, 1):
            ch = Channel()
            i, j = ch.prep("A"), ch.prep("B")
            q = i, s, 3, 1
            ch.consume({0: {q}}, 1)
            ch.pending = {q}
            c = Contact(1, 329, i, j, s)
            ch.geo.contacts = [c]
            ch.change(True)
            self.assertEqual(ch.truth, meter(c))
            self.assertEqual(ch.ca.word, wire(j, s) ^ meter(c))
            ch.span(328, joined=True)
            ch.span(328)
            ch.change(False)
            self.assertEqual(ch.truth, ch.ca.word)
            self.assertFalse(ch.ca.residual()[0])
