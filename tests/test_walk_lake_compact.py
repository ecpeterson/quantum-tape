"""Independent face and detector gauges for long NARROW schedules."""

import unittest
from importlib.util import find_spec

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class CompactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_lake_compact import geometry
        from php.walk_lake_overlap import Schedule, compile_schedule
        from php.walk_lake_spaced import windows

        # Unequal, odd/even contact durations with separate prep and read
        # exercise both walking parities and contacts between recycled slots.
        cls.args = (3, 5, 4, 1)
        controls = {
            "timers": (1, 1, 1),
            "drift_periods": (0, 3, 3),
            "live_radii": (1,),
            "retain_departures": True,
            "receiver": True,
        }
        cls.sheet, cls.reference = compile_schedule(*cls.args, **controls)
        cls.compact = geometry(cls.args[0], windows(*cls.args))
        cls.fast = Schedule(cls.compact, **controls)

    def test_every_detector_and_face(self):
        from php.walk_lake_compact import audit_reference

        result = audit_reference(self.compact, self.sheet, self.reference.geom)
        self.assertEqual(result["faces"], 88)
        self.assertEqual(result["components"], 6)
        self.assertEqual(result["detectors"], 7512)
        self.assertEqual(result["coincident"], 32)
        self.assertEqual(result["comparisons"], self.sheet.nt + 1)

    def test_decoder_with_intact_noisy_shots(self):
        from php.walk_lake_overlap import batch
        from php.walk_lake_spaced import circuit

        sampler = circuit(*self.args).compile_detector_sampler(seed=741)
        bits, obs = sampler.sample(64, separate_observables=True)
        full = [
            (
                tuple(map(int, row.nonzero()[0])),
                sum(1 << int(j) for j in mask.nonzero()[0]),
            )
            for row, mask in zip(bits, obs, strict=True)
        ]
        # Explicitly include pairs of distinct read and contraction
        # detectors that project onto the same virtual vertex.
        first = {}
        for j, pos in enumerate(self.sheet.pos):
            if pos in first:
                full.append(((first[pos], j), 0))
            first[pos] = j
        packed = [
            (tuple(self.compact.vertex(*self.sheet.pos[j]) for j in row), mask)
            for row, mask in full
        ]
        for phase in range(3):
            wrong, a = batch(self.reference, full, phase)
            other, b = batch(self.fast, packed, phase)
            self.assertEqual(wrong, other)
            self.assertEqual(a.output, b.output)
            self.assertEqual(a.rejected, b.rejected)
            self.assertEqual(a.received, b.received)
            self.assertEqual(a.seam, b.seam)
            self.assertEqual(a.prepared, b.prepared)
            self.assertEqual(a.read, b.read)
            self.assertEqual(a.residual(), b.residual())
            self.assertEqual(a.reached, b.reached)

    def test_taps_switch_at_join_and_lips_at_split(self):
        g = self.compact
        c = g.contacts[0]
        old = g.lip(c.a, c.axis, 1, c.start)
        new = g.lip(c.a, c.axis, 1, c.stop)
        self.assertNotEqual(old, new)
        for t, expected in ((c.start - 1, old), (c.start, new), (c.stop, new)):
            v = g.vertex(t, g.d + 1, 1)
            self.assertEqual(g.site[v][:2], (c.a, c.axis))
            self.assertEqual(g.phi[v], expected)
        self.assertEqual(g.lip(c.a, c.axis, 1, c.stop - 1), old)
        with self.assertRaises(ValueError):
            g.vertex(g.times, 0, 0)
        with self.assertRaises(IndexError):
            _ = g.site[-1]

    def test_long_schedule_no_detector_graph(self):
        from php.walk_lake_compact import geometry
        from php.walk_lake_spaced import windows

        g = geometry(51, windows(51, 480, 600, 180))
        self.assertGreater(g.cuts[-1], 300_000_000)
        self.assertEqual(g.faces, self.compact.faces)
        self.assertFalse(hasattr(g, "edges"))
        self.assertEqual(g.site[g.vertex(g.times - 1, 1, 1)], (0, 0, 1, 0))
