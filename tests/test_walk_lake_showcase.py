"""Verify the three physical idle faults without relying on seeded sampling."""

import unittest
from importlib.util import find_spec


@unittest.skipUnless(
    all(find_spec(k) for k in ("stim", "numpy", "pymatching")), "walking dependencies"
)
class ShowcaseTest(unittest.TestCase):
    def test_w5_read_absorbs_at_level_three(self):
        from php.walk_circuit import checks, data_sites
        from php.walk_lake_showcase import make_run

        edges = []

        def trace(event, **e):
            if event == "edge":
                edges.append((e["t"], e["k"], e["sub"], e["kind"], e["mask"]))

        run = make_run(trace=trace)
        burst = run.showcase
        self.assertEqual((burst["t"], burst["pauli"]), (203113, "X"))

        # Undo this gait's displacement to verify the surviving endpoint
        # from the stabilizer supports independently of the sampler.
        data = {(x - 1, y + 1) for x, y in burst["sites"]}
        self.assertTrue(data <= data_sites(7))
        odd = {
            q
            for q, (b, support) in checks(7).items()
            if b == "Z" and len(data & support) % 2
        }
        self.assertEqual(odd, {(8, 8)})

        # Isolate the physical read window and silence background noise.
        ch = run.ch
        ch.sampler = None
        ch.ca.t = 203208 - ch.h
        w = ch.prep("W5")
        ch.span(ch.h, read={"W5": "X"})
        ch.span(ch.h)
        self.assertEqual(ch.faults, 3)
        self.assertEqual(ch.hits, [(203114, w, 0, 4, 2)])
        self.assertEqual(
            [edge for edge in edges if edge[3] in ("up", "exit", "reject")],
            [
                (203121, 0, 0, "up", None),
                (203133, 1, 0, "up", None),
                (203169, 2, 0, "up", None),
                (203263, 3, 0, "exit", 0),
            ],
        )
        self.assertEqual(ch.ca.residual(), (0, 0))
        self.assertFalse(ch.ca.rejected)
        self.assertEqual(ch.ca.word, ch.truth)
