"""Local charge dynamics, phase controls and real surgery replays."""

import unittest
from importlib.util import find_spec

from php.walk_lake_live import _ready, stencil, update_live


class Plane:
    def __init__(self, wall=14):
        self.wall = wall
        self.ports = {}

    def neighbor(self, q, du, dv):
        u, v = q
        if 0 <= u + du < self.wall and 0 <= v + dv < 7:
            return (u + du, v + dv)


class CellTests(unittest.TestCase):
    def test_ports_and_wall(self):
        plane = Plane()
        ports = stencil(plane, (5, 3), 3)
        self.assertEqual(len(ports), 48)
        self.assertEqual(ports[0], (1, (4, 2), (4, 2)))
        self.assertEqual(ports[7], (1, (6, 4), (5, 3)))
        self.assertTrue(all(site[0] < 6 for _, site, _ in stencil(Plane(6), (4, 2), 4)))

    def test_expiry_and_same_cell_parity(self):
        # In lane 0 an expiry and a new arrival coexist on different levels.
        # In lane 1 the old charge is young enough to cancel in place.
        q = (1, 1)
        fields, up = update_live(Plane(), {q: {6: 1, 5: 2, 1: 8}}, {q: 7}, 7, (4, 2, 1))
        self.assertEqual(up, {q: 1})
        self.assertEqual(fields, [{q: {0: 5, 2: 8}}, {}, {}, {}])

    def test_guarded_201_keeps_the_boundary_hit(self):
        plane = Plane()
        old = {(10, 2): {4: 1}, (5, 3): {0: 1}, (6, 3): {0: 1}, (7, 3): {0: 1}}
        radii = (5, 2, 1)
        fields, up = update_live(plane, old, {(4, 3): 1}, 7, radii, guard="isolated")
        self.assertFalse(up)
        self.assertEqual(fields[0], {(10, 2): {5: 1}, (5, 3): {1: 1}, (4, 3): {0: 1}})
        fields, up = update_live(plane, fields[0], {}, 7, radii, guard="isolated")
        self.assertEqual(fields[0], {(10, 2): {6: 1}})
        fields, up = update_live(plane, fields[0], {}, 7, radii, guard="isolated")
        self.assertFalse(any(fields))
        self.assertEqual(up, {(10, 2): 1})

    def test_guard_release_and_isolation(self):
        q = (5, 3)
        # A second-ring newborn delays distance-two moves for one tick.
        # A second-ring adult disallows only the long move.
        current = {q: {2: 5, 3: 10}, (7, 3): {0: 3, 4: 4}}
        near, middle, far = _ready(Plane(), current, 5, 5, "isolated")
        self.assertEqual((near[q], middle[q], far[q]), (15, 14, 8))
        current[(6, 3)] = {0: 2}
        near, middle, far = _ready(Plane(), current, 5, 5, "isolated")
        self.assertEqual((near[q], middle[q], far[q]), (13, 12, 8))

    def test_transverse_reach_does_not_extend_along_drift(self):
        plane = Plane()
        targets = {site for _, site, _ in stencil(plane, (6, 0), 5)}
        self.assertIn((8, 5), targets)
        self.assertNotIn((11, 0), targets)
        old = {(6, 5): {2: 1}, (8, 0): {2: 1}}
        for _ in range(2):
            fields, up = update_live(plane, old, {}, 7, (5, 2, 1), guard="isolated")
            self.assertFalse(up)
            old = fields[0]
        self.assertFalse(old)

    def test_two_d13_cases_without_boundary_or_further_injections(self):
        # Only the local relative positions matter before the first promotion.
        for offset in (0, -2):
            plane = Plane()
            rows = {
                -2: (9 + offset, 2),
                0: (7 + offset, 1),
                1: (6 + offset, 0),
                2: (5 + offset, 0),
            }
            old = {}
            for t in range(-2, 5):
                hits = {rows[t]: 1} if t in rows else {}
                fs, up = update_live(plane, old, hits, 7, (4, 2, 1))
                self.assertFalse(up or any(fs[1:]))
                old = fs[0]
                if t == 2:
                    self.assertEqual(
                        old, {(8 + offset, 1): {4: 1}, (5 + offset, 0): {0: 1}}
                    )
            self.assertEqual(old, {})

    def test_packed_lanes_are_independent(self):
        # All 64 subsets in parallel, including odd and even collisions.
        samples = [
            (0, (4, 3)),
            (0, (5, 4)),
            (1, (4, 3)),
            (2, (2, 2)),
            (2, (6, 3)),
            (3, (3, 1)),
        ]

        def simulate(lanes, guard):
            plane = Plane()
            old = {}
            log = []
            for t in range(12):
                arrivals = {
                    q: sum(1 << k for k, m in enumerate(lanes) if m >> j & 1)
                    for j, (when, q) in enumerate(samples)
                    if when == t
                }
                fs, up = update_live(plane, old, arrivals, 7, (4, 2, 1), guard=guard)
                old = fs[0]
                log.append(
                    {
                        **{
                            (q, age): b
                            for q, ages in old.items()
                            for age, b in ages.items()
                        },
                        **{(q, 7): b for q, b in up.items()},
                    }
                )
            return log

        for guard in (None, "isolated"):
            packed = simulate(range(64), guard)
            for k in range(64):
                self.assertEqual(
                    simulate([k], guard),
                    [
                        {q: 1 for q, b in state.items() if b >> k & 1}
                        for state in packed
                    ],
                )


HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class WalkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_lake_overlap import compile_schedule, live_schedule

        cls.g, o = compile_schedule()
        cls.s = live_schedule(o.geom)

    def test_sector_switches_without_input_graph(self):
        from copy import copy

        from php.walk_lake_overlap import guarded_schedule, live_schedule
        from php.walk_lake_overlap_trials import measure
        from php.walk_lake_triples import TRIPLES, combine, relays

        geom = copy(self.s.geom)
        del geom.edges, geom.exits
        cases = [combine(edges) for _, _, edges in TRIPLES[7]]
        cases.extend(combine(edges) for _, edges in relays(self.g, geom))
        for s in (live_schedule(geom), guarded_schedule(geom)):
            self.assertEqual((s.latency, s.commit, s.live_radii), (0, 42, (3, 2, 1)))
            for p in range(s.period):
                self.assertEqual(measure(s, cases, p)[0]["failed"], 0)

    def test_guarded_boundary_patterns_and_transverse_contact(self):
        from php.walk_lake_guard_trials import boundary_triples, cross_16
        from php.walk_lake_overlap import guarded_schedule
        from php.walk_lake_triples import score

        s = guarded_schedule(self.s.geom)
        rows = list(boundary_triples(self.g, s.geom))
        self.assertEqual(len(rows), 6442)
        self.assertEqual(score(self.s, rows)[0]["wrong_finished"], 5136)
        self.assertEqual(score(s, rows)[0]["failed"], 0)
        across = list(cross_16(self.g, s.geom))
        # Remaining d7 counterexamples are part of the experiment.
        counts, _ = score(s, across)
        self.assertEqual(counts["trials"], 3108)
        self.assertEqual(counts["wrong_finished"], 1130)

    def test_split_motion_and_remaining_mixed_failure(self):
        from php.walk_lake_overlap import live_schedule
        from php.walk_lake_overlap_trials import measure

        short = live_schedule(self.s.geom, fine_ticks=8, single_move=True)
        fast = live_schedule(self.s.geom, fine_ticks=8)
        seam = ((15960, 16229, 16525, 16807), 0)
        missed = ((11627, 11860, 11862), 608)
        for p in range(self.s.period):
            self.assertEqual(measure(short, [seam], p)[0]["wrong_finished"], 1)
            self.assertEqual(measure(fast, [seam], p)[0]["failed"], 0)
            self.assertEqual(measure(self.s, [seam, missed], p)[1:], (2, 0, 0))
