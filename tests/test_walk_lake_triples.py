"""Local nomination rules, physical translations, and a residual attack."""

import unittest
from importlib.util import find_spec
from types import SimpleNamespace

from php.walk_lake_leaf import Leaves


class LeafTests(unittest.TestCase):
    def test_lookahead_and_frozen_conflicts(self):
        # Chain 0--1--2--3 in successive rows. All 16 possible shots
        # enter the same pipeline. Hit 0 can only pair with 1, but 2
        # competes for 1 precisely when 3 is absent.
        geo = SimpleNamespace(
            time=range(4), edges=[[[(i, i + 1)]] for i in range(3)] + [[]], exits=set()
        )
        stage = Leaves(geo)
        masks = [sum(1 << k for k in range(16) if k >> i & 1) for i in range(4)]
        rows = []
        for t in range(7):
            rows.append(stage.push(t, {t: masks[t]} if t < 4 else {}))
            self.assertLessEqual(len(stage.rows), 3)
        self.assertEqual(rows[:3], [{}, {}, {}])
        for k in range(16):
            active = {i for i in range(4) if k >> i & 1}
            adj = {i: {v for v in active if abs(i - v) == 1} for i in active}
            keep = active.copy()
            for i in active:
                requests = [v for v in adj[i] if len(adj[v]) == 1]
                if len(requests) == 1:
                    keep.difference_update([i, *requests])
            self.assertEqual(
                {i for i, row in enumerate(rows[3:]) if row.get(i, 0) >> k & 1}, keep
            )
        self.assertEqual(stage.residual(), 0)
        self.assertFalse(stage.neighbors or stage.proposals or stage.paired)

    def test_boundary_is_an_alternative_and_no_repeated_peeling(self):
        # With a free boundary at either end of the central edge's
        # component, neither endpoint can make a unique proposal.
        geo = SimpleNamespace(
            time=[0] * 6,
            edges=[[[(0, 1), (2, 3), (4, 5)], [(1, 2), (3, 4)]]],
            exits=set(),
        )

        def reduce_once():
            stage = Leaves(geo)
            stage.push(0, dict.fromkeys(range(6), 1))
            for t in (1, 2, 3):
                row = stage.push(t, {})
            return set(row)

        self.assertEqual(reduce_once(), {2, 3})
        geo.exits = {0, 5}
        self.assertEqual(reduce_once(), set(range(6)))


HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class TripleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_lake_overlap import (
            compile_schedule,
            extended_schedule,
            rotated_schedule,
        )

        cls.g, old = compile_schedule()
        cls.baseline = rotated_schedule(old.geom)
        cls.s = extended_schedule(old.geom)

    def test_clocks_and_triplets(self):
        from php.walk_lake_overlap_trials import measure
        from php.walk_lake_triples import TRIPLES, combine, shapes, translations

        s = self.s
        self.assertEqual((s.period, s.commit, s.latency), (2, 42, 3))
        templates = shapes({7: (self.g, s.geom)})
        rows = dict(translations(self.g, s.geom, templates))
        for _, shot, edges in TRIPLES[7]:
            self.assertEqual(rows[shot, 0, 0, 0], edges)
            for sch, wrong in ((s, 0), (self.baseline, 1)):
                for phase in range(sch.period):
                    self.assertEqual(
                        measure(sch, [combine(edges)], phase)[1:], (wrong, 0, 0)
                    )

    def test_seam_and_late_temporal_pairs(self):
        from php.walk_lake_triples import relays, score

        s = self.s
        group = list(relays(self.g, s.geom))
        self.assertEqual(len(group), 1960)
        self.assertEqual(score(self.baseline, group)[0]["wrong_finished"], 960)
        self.assertEqual(score(s, group)[0]["failed"], 0)

    def test_previous_pair_guard(self):
        from php.walk_lake_overlap_trials import measure

        g, s = self.g, self.s
        left, right = (
            [
                v
                for v in range(s.geom.cuts[14], s.geom.cuts[15])
                if s.geom.site[v][:3] == (1, 0, u)
            ]
            for u in (1, 6)
        )
        cases = [((a, b), g.bound[a] ^ g.bound[b]) for a in left for b in right]
        self.assertEqual(len(cases), 16)
        for p in range(s.period):
            self.assertEqual(measure(s, cases, p)[1:], (0, 0, 0))
