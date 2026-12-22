"""Adaptive PORT schedules on the 8- and 9-panel forward-only strips."""

import unittest
from collections import Counter
from itertools import pairwise

from tests.test_walk_lake_loop_bell import HAVE


@unittest.skipUnless(HAVE, "walking dependencies")
class ShortCalendarTests(unittest.TestCase):
    def test_all_port_companions_and_meter_deadlines(self):
        from php.walk_lake_flow_check import parallel_pairs

        companions = [right for left, right in parallel_pairs() if left == "PORT"]
        self.assertEqual(len(companions), 32)
        # One pitch first exceeds the L2 and L3 delays at d=9 and d=27.
        # Test the exact arrival and the longest wait at an even cut.
        for d in (7, 9, 25, 27):
            for right in companions:
                for late in (0, 2):
                    with self.subTest(d=d, right=right, late=late):
                        self._check(d, right, late)

    def _check(self, d, right, late):
        from php.walk_lake_channel import meter
        from php.walk_lake_flyby import _FlybyRun

        # This proof also covers distances above the installed fast calendar.
        run = _FlybyRun(d=d, p=0, reverse=False, timing="standard")
        ch = run.ch
        p, h = 2 * (d + 1), ch.h
        # W5 and D5 arrive at (58 + 72k)P. Before the rendezvous
        # there is one preparation slot, a local joint and its guard.
        start = (58 * p - 3 * h + late) % (72 * p)
        ch.prep("F0")
        if start:
            ch.span(start)

        reads = Counter()
        original = ch.readings

        def observe(masks):
            for mask in masks:
                reads[ch.t, mask] += 1
            return original(masks)

        ch.readings = observe
        run.block("PORT", right)
        pair = run.aperture
        self.assertEqual(run.wait, (-late) % (72 * p))
        self.assertEqual(pair.start, start + 3 * h + run.wait)
        self.assertEqual(pair.start % (72 * p), 58 * p)
        self.assertEqual(pair.stop - pair.start, p)
        self.assertEqual((ch.geo.life[pair.a].slot, ch.geo.life[pair.b].slot), ("W5", "D5"))

        # Reused meter addresses must be read in the right order too.
        cuts = {start, ch.t}
        for life in ch.geo.life:
            if life.birth >= start:
                cuts.add(life.birth)
            if life.end is not None:
                cuts.add(life.end)
        expected = Counter()
        for c in ch.links:
            cuts.update((c.start, c.stop))
            self.assertEqual(c.stop - c.start, p if c == pair else h)
            expected[c.stop + h, meter(c)] += 1
        meters = {m for t, m in expected}
        self.assertEqual({k: n for k, n in reads.items() if k[1] in meters}, expected)
        self.assertGreaterEqual(h, 2 * ch.cal.drain)
        for a, b in pairwise(sorted(cuts)):
            if (a, b) != (pair.start, pair.stop):
                self.assertGreaterEqual(b - a, h)
