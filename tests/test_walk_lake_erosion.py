"""Clocks and erosion in the timed part of the walking decoder."""

import unittest
from fractions import Fraction
from importlib.util import find_spec

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class ErosionTests(unittest.TestCase):
    def test_departure_trail(self):
        from php.walk_lake_erosion import missing_trail

        old, new = map(missing_trail, (False, True))
        self.assertEqual(old["charges"], new["charges"])
        self.assertEqual(old["at_origin"], [0, 1, 0])
        self.assertEqual(new["at_origin"], [1, 1, 1])

    def test_opt_in_only_on_interior_message_plane(self):
        from php.walk_lake_drift import memory_schedule
        from php.walk_lake_overlap import Decoder, guarded_schedule

        geom = memory_schedule(65, 5, (6,), 2, row=False, fine=True).geom
        origin = (0, 0, 16, 6)
        for kwargs, expected in (
            ({}, [0, 1, 0]),
            ({"retain_departures": True}, [1, 1, 1]),
        ):
            ca = Decoder(guarded_schedule(geom, period=10, **kwargs), phase=2)
            # Start just after the loading tick. No drift in the next four.
            for level in (1, 2):
                for f in ca.fields[level]:
                    f.update({origin: {0: 1}, (0, 0, 12, 7): {0: 1}})
            for _ in range(4):
                ca.push({})
            self.assertEqual([int(origin in f) for f in ca.fields[1][1:]], expected)
            self.assertEqual([int(origin in f) for f in ca.fields[2][1:]], [0, 1, 0])
            if kwargs:
                self.assertEqual(ca.fields[1][1][origin], {4: 1})

    def test_central_copies_sustain_forced_paths(self):
        from php.walk_lake_erosion import cone_check

        self.assertEqual(cone_check(2, 0, 2, 1), 3**6)
        with self.assertRaisesRegex(AssertionError, "lost cone"):
            cone_check(2, 0, 2, 1, copies=False)

    def test_staggered_with_old_messages(self):
        from php.walk_lake_erosion import box_check, budget

        r = box_check(2, 1, 2, 2, 0, 0, exhaustive=True)
        self.assertEqual((r["shots"], r["odd"]), (4096, 2048))
        self.assertLess(r["even_tail_ticks"], r["bounds"]["empty"])
        self.assertEqual(budget(10, 2, 3)["min_timer"], budget(10, 2)["charge"] + 5)
        self.assertLess(budget(10, 4)["charge"], budget(10, 2)["charge"])
        with self.assertRaises(ValueError):
            budget(1, 1)

    def test_directional_travel_time(self):
        from php.walk_lake_balance import check_pull, first_pull

        for p in (2, 3, 5):
            for phase in range(p):
                for a, b, h in ((1, 1, 0), (2, 3, 2), (4, 1, 1)):
                    self.assertEqual(
                        check_pull(p, phase, a, b, h), first_pull(p, phase, a, b) + h
                    )
        with self.assertRaises(ValueError):
            first_pull(2, 0, 0, 2)

    def test_critical_phases_and_timer_restart(self):
        from php.walk_lake_balance import first_pull, row_trace

        for phase in range(3):
            r = row_trace(3, phase, 2)
            self.assertEqual(r["balance"], 1)
            if phase == 1:
                self.assertEqual((r["first_pull"], r["collision"]), (5, 54))
            else:
                self.assertIsNone(r["first_pull"])
                for layer in r["layers"]:
                    left, right, front = layer["points"][0]
                    self.assertEqual(left, front)
                    wait = first_pull(3, phase, -left, right - 1)
                    self.assertEqual(wait - layer["timer"], int(phase == 0))

    def test_uniform_positive_margins(self):
        from php.walk_lake_stack import margins

        for p in range(2, 60):
            g = Fraction(p + 1, p - 1)
            self.assertEqual(margins(p, g)["contact"], 0)
            for growth in (g + Fraction(1, 10000), g + 1, 7):
                m = margins(p, growth)
                self.assertGreater(m["balance"], 1)
                for key in ("contact", "same", "mixed"):
                    self.assertGreater(m[key], 0)

    def test_staggered_input_through_compiled_decoder(self):
        from php.walk_lake_drift import memory_schedule
        from php.walk_lake_overlap import Decoder
        from php.walk_lake_stack import inputs, simulate

        # Feed expiring fine sites to the compiled message planes. Use
        # the real last level as a sentinel to detect overflow, and leave
        # all off-row cells up to the physical walls in the calculation.
        events, _ = inputs(5, 4, 4, shots=64)
        timers = [6, 12]
        sched = memory_schedule(113, 5, timers, 3, row=False, fine=True)
        sched.retain_departures = True
        for phase in range(3):
            ref = simulate(events, timers, 3, phase)
            decoder = Decoder(sched, phase)
            last = 0
            for t in range(max(events) + sum(timers) + 1):
                for (x, y), bits in events.get(t, {}).items():
                    if bits:
                        decoder.fields[0][0][0, 0, 56 + x, 27 + y] = {6: bits}
                decoder.push({})
                if any(f[0] for f in decoder.fields[1:-1]):
                    last = t + 1
            counts = [mask.bit_count() for mask in decoder.reached[1:]]
            self.assertEqual(counts, [*ref["reached"], ref["overflow"]])
            self.assertEqual(last, ref["charge_ticks"])

    def test_transverse_clocks_reopen_at_parent(self):
        from php.walk_lake_stack import simulate

        # Joined through tick 5. At 6 the child is cut and the parent
        # still links the two patches. Make the charge separation large
        # enough to need that parent.
        events = {0: {(3, 0): 1, (3, 9): 1}}
        for phase in range(3):
            args = (events, [6, 18], 3, phase)
            good = simulate(*args, transverse=(-32, 0))
            bad = simulate(*args, transverse=(-32, 0), grace=False)
            self.assertEqual(good["reached"], [1, 1])
            self.assertEqual((good["overflow"], bad["overflow"]), (0, 1))

    def test_simultaneous_layers_agree_with_single_row(self):
        from php.walk_lake_balance import row_trace
        from php.walk_lake_stack import simulate

        events = {0: {(-2, 0): 1, (3, 0): 1}}
        for phase, g in ((0, 2), (1, 2), (2, 3)):
            r = row_trace(3, phase, g)
            s = simulate(events, [6 * g**i for i in range(4)], 3, phase)
            self.assertEqual(s["overflow"], int(r["collision"] is None))
            if not s["overflow"]:
                self.assertEqual(s["charge_ticks"], r["collision"])
        with self.assertRaises(ValueError):
            simulate({0: {(-1, 0): 1}}, [6], 2, 0)
