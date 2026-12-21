"""A long but finite dynamic schedule with separate lifetimes and no host reset."""

import unittest
from importlib.util import find_spec
from itertools import pairwise

HAVE = all(find_spec(lib) for lib in ("numpy", "pymatching", "stim"))


@unittest.skipUnless(HAVE, "walking dependencies")
class PatientTests(unittest.TestCase):
    def test_scaling_and_alignment(self):
        from php.walk_lake_patient import Calendar

        for d in (7, 9, 11, 13, 15, 17, 19, 35, 53, 55, 101):
            c = Calendar.scaled(d)
            self.assertGreaterEqual(c.timers[-1], 6 * d)
            self.assertGreaterEqual(c.slot, 2 * c.drain)
            self.assertLess(c.slot, 2 * c.drain + 4)
            self.assertTrue(all(3 * a == b for a, b in pairwise(c.timers[1:])))
            w = c.windows()
            self.assertTrue(all(a.rounds >= c.slot and a.rounds % 2 == 0 for a in w))
            self.assertEqual(sum(a.rounds for a in w) % c.revolution, 0)
            self.assertEqual(c.slot, 3 * c.timers[-1] + 4)
            self.assertTrue(
                29 * c.slot
                <= sum(a.rounds for a in w)
                < 29 * c.slot + 2 * c.revolution
            )
            self.assertEqual(sum(len(a.joins) for a in w), 10)
            self.assertEqual(sum(len(a.joins) == 2 for a in w), 3)
        self.assertEqual(Calendar.scaled(17).timers, (7, 12, 36, 108))
        self.assertEqual(Calendar.scaled(19).timers, (7, 12, 36, 108, 324))
        with self.assertRaises(ValueError):
            Calendar.scaled(8)

    def test_clock_boundaries_and_reuse(self):
        from php.walk_lake_patient import Calendar

        c = Calendar.scaled(7)
        s = c.schedule()
        self.assertEqual((c.drain, c.slot, s.commit), (163, 328, 326))
        self.assertEqual(s.geom.times - 1, 9632)
        self.assertTrue(s.receiver)
        self.assertTrue(s.retain_departures)
        self.assertEqual(s.drift_periods, (0, 3, 3, 3))
        self.assertEqual(len(c.switches(s.geom)), 27)
        for a, b in pairwise(c.switches(s.geom)):
            self.assertGreaterEqual(b - a, s.commit)
        for old in s.geom.life:
            if not old.read:
                continue
            for new in s.geom.life:
                if new.slot == old.slot and new.birth >= old.end:
                    self.assertGreaterEqual(new.birth - old.end, c.drain)
        for join in s.geom.contacts:
            j, e = join.start, join.stop
            for k, (delay, timer) in enumerate(zip(s.delta, s.timers)):

                def opened(t, k=k, join=join):
                    layer = s.planes[t][k]
                    return (
                        (join.a, join.axis) in layer.seams,
                        (join.a, 1 - join.axis, 1) in layer.links,
                    )

                self.assertFalse(opened(j + 2 * delay - 1)[0])
                self.assertTrue(opened(j + 2 * delay)[0])
                self.assertTrue(opened(e + delay - 1)[0])
                self.assertFalse(opened(e + delay)[0])
                self.assertTrue(opened(j + delay)[1])
                self.assertTrue(opened(e + delay + timer - 1)[1])
                self.assertFalse(opened(e + delay + timer)[1])
            key = (join.a, join.axis)
            self.assertNotIn(key, s.receiver_stage(j + s.commit - 1).seams)
            self.assertIn(key, s.receiver_stage(j + s.commit).seams)

    def test_temporal_seam_sample(self):
        from php.walk_lake_patient import Calendar
        from php.walk_lake_patient_seam import probe

        c = Calendar(7, first=3, levels=2)
        s = c.schedule()
        for i in (0, 1):
            r = probe(s, s.geom.contacts[i], 0)
            self.assertEqual(r["reject"], c.slot - c.drain - max(s.timers))
            self.assertEqual(r["receiver_seam"], s.timers[-1])
            late = c.slot - s.timers[-1]
            edges = [1, c.drain - 1, c.drain, late - 1, late, c.slot - 1]
            r = probe(s, s.geom.contacts[i], 1, offsets=edges)
            self.assertEqual((r["tested"], r["reject"], r["receiver_seam"]), (6, 2, 1))

    def test_repeat_circuit_signed_terms(self):
        from php.walk_lake_repeat_audit import audit

        r = audit(3)
        self.assertEqual(r["rounds"], 280)
        self.assertEqual(r["differences"], 0)
        self.assertGreater(r["intact_terms"], 180000)

    def test_sparse_output_and_clean_run(self):
        from php.walk_lake_compact import geometry
        from php.walk_lake_repeat import compile_walk
        from php.walk_lake_spaced import windows

        plan = windows(3, 8, 24, 8)
        geom = geometry(3, plan)
        run = compile_walk(3, plan, p=0, idle=0)
        self.assertEqual(list(run.sample(geom, 4, 454)), [([], 0)] * 4)
        for i in range(run.cuts[-1]):
            v = geom.vertex(*run.position(i))
            self.assertIn(geom.site[v][1], (0, 1))
        with self.assertRaises(ValueError):
            compile_walk(3, windows(3, 5, 3, 1), p=0, idle=0)

    def test_css_verifier(self):
        import stim

        from php.walk_tile import _check_css_flows

        c = stim.Circuit("RX 1\nCX 1 0\nMX 1")
        flow = stim.Flow("Z_ -> Z_ xor rec[-1]")
        # The ancilla measures X. A Z flow cannot carry its result.
        with self.assertRaises(ValueError):
            _check_css_flows(c, [flow])
        for text in ("-X -> X", "X -> Z", "X -> Y", "X -> _"):
            with self.assertRaises(ValueError):
                _check_css_flows(stim.Circuit("CX 0 1"), [stim.Flow(text)])
        with self.assertRaisesRegex(ValueError, "missing measurement"):
            _check_css_flows(c, [stim.Flow("X -> X xor rec[-2]")])
        with self.assertRaises(ValueError):
            _check_css_flows(stim.Circuit("Z 0"), [stim.Flow("X -> X")])
        cp = stim.Circuit("R 1\nCX 0 1")
        flows = [stim.Flow("X_ -> XX"), stim.Flow("Z_ -> _Z")]
        self.assertTrue(cp.has_all_flows(flows))
        _check_css_flows(cp, flows)
        with self.assertRaises(ValueError):
            _check_css_flows(cp, [stim.Flow("Z_ -> ZZ")])
