"""Regressions on the full moving two-tape circuit, including top timers."""

import unittest
from importlib.util import find_spec

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class OverlapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_lake_overlap import Schedule, compile_schedule

        cls.g, cls.arrival = compile_schedule()
        cls.base = Schedule(cls.arrival.geom, clock="commit")
        cls.split = Schedule(cls.base.geom, clock="split")

    def test_switch_times_and_correct_faces(self):
        from php.walk_lake_overlap_trials import boundaries
        from php.walk_lake_signs import audit_signs

        g, s = self.g, self.arrival
        self.assertEqual((g.nt, len(g.pos), len(g.arcs)), (336, 92608, 465626))
        self.assertEqual(boundaries(s), list(range(51, 286, 18)))
        self.assertEqual((g.ambiguous, g.silent), (0, ()))
        self.assertEqual(len(audit_signs(s.geom)), 18)
        self.assertEqual(s.commit, 42)
        for c in s.geom.contacts:
            self.assertEqual(
                s.intervals[c.a, c.axis, c.start], (c.start + 9, c.start + 27)
            )
            for k in range(3):
                check = [
                    (
                        t - c.start,
                        row[k].seams.get((c.a, c.axis)) == c.b,
                        row[k].links.get((c.a, 1 - c.axis, 1)) == c.b,
                    )
                    for t, row in enumerate(s.planes)
                ]
                self.assertEqual(
                    [t for t, m, _ in check if m],
                    list(range(2 * s.delta[k], 18 + s.delta[k])),
                )
                self.assertEqual(
                    [t for t, _, m in check if m],
                    list(range(s.delta[k], 18 + s.delta[k + 1])),
                )

    def test_separate_lifetimes(self):
        g = self.arrival.geom
        old = g.contacts[1].b
        new = g.contacts[2].a
        self.assertNotEqual(old, new)
        self.assertEqual(g.life[old].slot, g.life[new].slot)
        self.assertEqual((g.life[old].end, g.life[new].birth), (105, 123))
        self.assertNotEqual(g.life[old].read, g.life[new].prep)

    def test_top_copy_cycle(self):
        from copy import deepcopy

        from php.walk_lake_overlap import Decoder

        g = self.g
        self.assertEqual((g.near[50829][50838], g.bound[50856]), (0, 0))
        event = {50829: 1, 50838: 1, 50856: 1}
        for copy in (True, False):
            ca = Decoder(self.base, copy_top=copy)
            ca.t = 183
            ca.push(event)
            cycle = []
            for t in range(184, 391):
                ca.push({})
                if t in (360, 370):
                    cycle.append(deepcopy(ca.fields))
            self.assertEqual(*cycle)
            self.assertEqual(ca.residual(), (int(copy), int(copy)))
            self.assertEqual(ca.output[6], int(copy))
            self.assertEqual(ca.rejected, 0)
            if copy:
                self.assertIn((6, 1, 4, 2), cycle[0][-1][0])

    def test_overlap_witnesses(self):
        from php.walk_lake_overlap import batch

        # Bit 0 reaches the old preparation wall after the physical split.
        # Bit 1 is caught by the next merge's timer.
        cases = []
        for first, via, last in ((17124, 17107, 17398), (17173, 17461, 17738)):
            mask = self.g.near[first][via] ^ self.g.near[via][last]
            self.assertEqual(mask, 0)
            cases.append(((first, last), mask))
        for model, wrong, rejected in (
            (self.base, 3, 2),
            (self.split, 2, 2),
            (self.arrival, 0, 0),
        ):
            mismatch, ca = batch(model, cases)
            self.assertEqual((mismatch, ca.rejected), (wrong, rejected))
            self.assertEqual(ca.residual(), (0, 0))
            self.assertEqual(ca.prepared, int(model is self.base))

    def test_both_sectors_and_noise_free(self):
        from itertools import islice

        from php.walk_lake_overlap import batch
        from php.walk_lake_overlap_trials import projected

        z, x = (
            list(
                islice(
                    (
                        e
                        for e in projected(self.g)
                        if self.arrival.geom.site[e[0][0]][1] == s
                    ),
                    150,
                )
            )
            for s in (0, 1)
        )
        cases = [((), 0)] + [(a + b, ma ^ mb) for (a, ma), (b, mb) in zip(z, x)]
        wrong, ca = batch(self.arrival, cases, phase=6)
        self.assertEqual((wrong, ca.rejected, *ca.residual()), (0, 0, 0, 0))

    def test_guard_against_double_use(self):
        from php.walk_lake_overlap import Schedule

        with self.assertRaisesRegex(ValueError, "overtakes"):
            Schedule(self.base.geom, timers=(10, 20, 40))

    def test_causal_boundary_includes_message_tails(self):
        from php.walk_lake_overlap_trials import incident, measure, separate

        g, s = self.g, self.arrival
        first, later = incident(g, s, 51), incident(g, s, 69)
        live, charges = separate(g, s, first, later, 9)
        self.assertEqual(charges, 0)
        self.assertEqual([i.bit_count() for i in live], [0, 0, 2])
        for i, (h, m) in enumerate(first):
            if (live[-1] >> i) & 1:
                result, *_ = measure(s, [(h + j, m ^ n) for j, n in later], 9)
                self.assertEqual(result["failed"], 0)

    def test_clock_choices_and_intact_pair_regressions(self):
        from php.walk_lake_overlap import Schedule, rotated_schedule, settling_schedule
        from php.walk_lake_overlap_trials import measure

        s = self.arrival
        with self.assertRaisesRegex(ValueError, "period"):
            Schedule(s.geom, drift_periods=(1, -1, 2))
        self.assertEqual(Schedule(s.geom, drift_periods=(0, 3, 4)).period, 12)
        model = rotated_schedule(s.geom)
        self.assertEqual(
            (model.period, model.commit, model.intervals), (4, 42, s.intervals)
        )
        self.assertEqual(model.delta, [0, 5, 9, 21])
        wrong = ((12114, 12611), 576)
        reject = ((11867, 12340), 576)
        self.assertEqual(measure(s, [wrong], 8)[1:], (1, 0, 0))
        self.assertEqual(measure(s, [reject], 0)[2], 1)
        idle = ((3665, 3674, 3688), 0)
        join = ((42422, 42703, 42745), 0)
        delayed = ((89281, 89521, 88568), 0)
        self.assertEqual(measure(settling_schedule(s.geom), [idle])[1:], (1, 0, 0))
        self.assertEqual(
            measure(settling_schedule(s.geom, staggered=True), [join])[2], 1
        )
        self.assertEqual(
            measure(rotated_schedule(s.geom, fresh=False), [delayed])[1:], (1, 0, 0)
        )
        for phase in range(model.period):
            self.assertEqual(
                measure(model, [wrong, reject, idle, join, delayed], phase)[1:],
                (0, 0, 0),
            )

    def test_one_row_control_buffers_without_absorbing(self):
        from php.walk_lake_overlap import Decoder, rotated_schedule

        s = rotated_schedule(self.arrival.geom, pair_first=True, fresh=False)
        ca = Decoder(s)
        ca.t = 157
        ca.push({42422: 1})
        self.assertEqual(ca.residual(), (1, 0))
        ca.push({42703: 1, 42745: 2})
        self.assertEqual(ca.pending, {42745: 2})
        self.assertEqual(ca.residual(), (2, 0))
        self.assertFalse(any(any(level) for level in ca.fields))
        ca.push({})
        self.assertEqual(ca.reached[0], 2)
        self.assertFalse(ca.pending)

    def test_parallel_contacts_and_three_fault_example(self):
        from itertools import combinations

        from php.walk_lake_disjoint import disjoint
        from php.walk_lake_distance import TRIPLES, combine
        from php.walk_lake_overlap import rotated_schedule
        from php.walk_lake_overlap_trials import measure

        s = rotated_schedule(self.arrival.geom)
        # Boundary hit of the F contact and two-hit fault of the W contact.
        pair = (((42745,), 0), ((42429, 42710), 0))
        for h, m in pair:
            self.assertEqual(
                m, self.g.bound[h[0]] if len(h) == 1 else self.g.near[h[0]][h[1]]
            )
        counts = disjoint(s, [pair, (pair[0], pair[0])])
        self.assertEqual((counts["trials"], counts["failed"]), (4, 0))
        edges = TRIPLES[7][0][2]
        self.assertEqual(disjoint(s, combinations(edges, 2))["failed"], 0)
        # Retain the known limitation until the next revision of the rule.
        self.assertEqual(measure(s, [combine(edges)])[1:], (1, 0, 0))
