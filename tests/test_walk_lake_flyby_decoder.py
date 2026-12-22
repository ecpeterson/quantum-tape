"""Online decoder checks for both two-panel Bell schedules at distance seven."""

import unittest
from collections import defaultdict
from functools import lru_cache

from tests.test_walk_lake_loop_bell import HAVE


def _sweep(reverse):
    """Each bit is a different single fault on an otherwise clean Bell pair."""
    from php.walk_lake_channel import Channel, Contact, meter, wire
    from php.walk_lake_overlap import Decoder
    from php.walk_lake_rect import WEST, _PAULIS, _plan
    from php.walk_surgery import flip

    ch = Channel(7, resident=not reverse)
    a, b = (ch.prep(q, "Z") for q in ("W5", "D5"))
    ch.span(ch.h, prep={"W5": "Z", "D5": "Z"})
    pitch = 2 * ch.cal.d + 2
    link = Contact(ch.t, ch.t + (ch.h if reverse else pitch), a, b, 1)
    ch.geo.contacts = [link]
    schedule = ch.ca.schedule

    @lru_cache(maxsize=None)
    def inputs(phase, first, last):
        # Only the endpoints of a span have special comparison rules.
        # Reuse the exact bitsets at each occurrence of an interior gait.
        t = link.start if first else link.stop - 1 if last else link.start + 1
        plan = _plan(ch.cal.d, "vertical", phase, None, None, first, last)
        truth = [0] * 6
        taps = defaultdict(int)
        count = 0
        for location in plan.locations:
            for pauli in _PAULIS[location[1]]:
                rows = defaultdict(set)
                ch.truth = 0
                fault = plan.fault(location, pauli)
                ch._fault(rows, t, link.stop, link, a, fault, None, None)
                bit = 1 << count
                flip(truth, ch.truth, bit)
                for tick, row in rows.items():
                    for q in row:
                        taps[tick - t, q] |= bit
                count += 1
        return truth, taps, count

    total = failed = rejected = 0
    for t in range(link.start, link.stop):
        west = reverse and (t - link.start) // pitch % 2
        phase = (WEST if west else 0) + t % 2
        truth, taps, count = inputs(phase, t == link.start, t == link.stop - 1)
        events = defaultdict(dict)
        for (offset, q), bits in taps.items():
            events[t + offset][t + offset, *q] = bits

        for drift in range(schedule.period):
            schedule.planes.ports = {}
            ca = Decoder(schedule, drift)
            ca.t = t
            while ca.t <= t + 1 or any(map(any, ca.fields)):
                if ca.t == link.stop:
                    schedule.planes.ports = {}  # Same invalidation as Channel.span.
                if ca.t >= link.stop + ch.h:
                    raise AssertionError("Bell guard expired with a live decoder")
                ca.push(events.get(ca.t, {}))
            if any(ca.residual()):
                raise AssertionError("undrained Bell comparison")
            # Empty at opening and at the end of the guard, so neither
            # FrameDecoder.change call has an extra open-chain term.
            def residual(mask):
                i = mask.bit_length() - 1
                return truth[i] ^ ca.output[i]

            zz = residual(wire(a, 0)) ^ residual(wire(b, 0))
            xx = residual(wire(a, 1)) ^ residual(wire(b, 1)) ^ residual(meter(link))
            failed += (zz | xx).bit_count()
            rejected += ca.rejected.bit_count()
            total += count
    return total, failed, rejected


@unittest.skipUnless(HAVE, "walking dependencies")
class FlybyDecoderTests(unittest.TestCase):
    def test_single_faults(self):
        for reverse, count in ((False, 111700), (True, 2290396)):
            with self.subTest(reverse=reverse):
                self.assertEqual(_sweep(reverse), (3 * count, 0, 0))

    def test_split_reports_need_classical_links(self):
        from php.walk_lake_channel import Channel, Contact, meter, wire
        from php.walk_lake_rect import _plan
        from tests.test_walk_lake_erosion_review import _grace

        def trial(d, phase, duration, grace):
            # At d=7 flip the middle MZ report. At larger distances take
            # a diagonal chain from three rows above to three rows below
            # the seam. All faults are in the last measurement layer.
            k = d // 2
            if d == 7:
                x, y, steps = 3, d, [1]
            else:
                x = k - 1
                y = d - 6 - (1 - x % 2)
                steps = [1, -1] * (6 - x % 2) + [1] * 3
            p = _plan(d, "vertical", 1, None, None, False, True)
            locations = set(p.locations)
            faults = []
            for dx in steps:
                loc = 5, "M" if y == d else "I", ((2 * x + dx + 1, 2 * y),)
                self.assertIn(loc, locations)
                f = p.fault(loc, "X")
                self.assertEqual(set(f.v), {(x, y), (x + dx, y + 1)})
                self.assertFalse(f.u or f.x or f.z or f.b)
                faults.append(f)
                x, y = x + dx, y + 1

            class AtSplit:
                def batch(self, t, n, shape, **opts):
                    if opts["split"]:
                        for f in faults:
                            yield t + n - 1, f

            c = Channel(d, phase=phase, sampler=AtSplit())
            a, b = (c.prep(q, "Z") for q in ("W5", "D5"))
            c.span(c.h, prep={"W5": "Z", "D5": "Z"})
            link = Contact(c.t, c.t + duration, a, b, 1)
            c.geo.contacts = [link]
            with _grace(grace):
                c.change(True)
                c.span(duration, joined=True)
                c.span(c.h)
                c.change(False)
            self.assertEqual(len(c.hits), 2)
            self.assertEqual({t for t, *_ in c.hits}, {link.stop})
            self.assertEqual(c.faults, {7: 1, 17: 13, 35: 15}[d])
            truth, estimate = c.readings(
                [wire(a, 0) ^ wire(b, 0), wire(a, 1) ^ wire(b, 1) ^ meter(link)]
            )
            self.assertEqual(truth, [0, 0])
            self.assertEqual(estimate[1], 0)
            return estimate[0], c.ca.rejected, c.ca.reached

        for d in (7, 35):
            for phase in range(3):
                with self.subTest(d=d, phase=phase):
                    length = 2 * d + 2
                    wrong, rejected, reached = trial(d, phase, length, None)
                    self.assertFalse(wrong or rejected)
                    self.assertEqual(sum(reached), 1 if d == 7 else 3)
                    self.assertEqual(trial(d, phase, length, 0)[0], 1)
        # A finite-size failure. Match the absolute drift phase at the
        # split, keeping the same final gate and incoming comparison pair.
        for phase in range(3):
            short = trial(17, phase, 36, None)
            long = trial(17, (phase + 36 - 328) % 3, 328, None)
            self.assertEqual(short, long)
            self.assertEqual(short[:2], (int(phase != 2), 0))

    def test_forward_and_reverse_defaults(self):
        from php.walk_lake_flyby import handoff

        run, result = handoff(p=0)
        self.assertEqual((run.timing, run.aperture.start, result["terminal_tick"]),
                         ("fast", 140320, 183792))
        reverse, _ = handoff(p=0, reverse=True)
        self.assertEqual((reverse.timing, reverse.aperture.start), ("standard", 201376))
        with self.assertRaises(ValueError):
            handoff(p=0, reverse=True, timing="fast")

    def test_program(self):
        from php.walk_lake_flyby import handoff

        for reverse, seed, start, wait in (
            (False, 4, 201376, 136), (False, 7, 422560, 680),
            (True, 4, 201376, 792), (True, 7, 421408, 184),
        ):
            with self.subTest(reverse=reverse, seed=seed):
                run, result = handoff(reverse=reverse, seed=seed, strike=seed == 7,
                                      timing="standard")
                self.assertEqual([a["syndrome"] for a in run.attempts],
                                 [3, 0] if seed == 7 else [0])
                self.assertTrue(result["released"])
                self.assertEqual(result["residual"], 0)
                self.assertGreater(run.ch.faults, 0)
                self.assertEqual(run.wait, wait)
                self.assertEqual(run.aperture.start, start)
                self.assertEqual(run.aperture.stop - start, 328 if reverse else 16)

    def test_same_pair_reaches_the_program_output(self):
        from php.walk_lake_flyby import _FlybyRun, compile_examples
        from php.walk_lake_rect import _plan

        program = compile_examples()["handoff"]
        for seed, checks, deadline in ((4, [0], 248737), (7, [3, 0], 450561)):
            counts = []
            for revised in (False, True):
                run = _FlybyRun(p=3e-5, seed=seed, reverse=False, strike=seed == 7,
                                timing="standard")
                ch = run.ch
                if not revised:
                    ch.geo.resident = False
                ordinary = ch.sampler
                injected = []

                class WithResets:
                    def batch(self, t, n, shape, **opts):
                        yield from ordinary.batch(t, n, shape, **opts)
                        if opts["join"] and n == 16:
                            for offset in (0, 7):
                                plan = _plan(7, shape, offset % 2, None, None, offset == 0, False)
                                injected.append(t + offset)
                                yield t + offset, plan.fault((0, "RX", ((4, 14),)), "Z")

                ch.sampler = WithResets()
                result = run.execute_sequence(program)
                self.assertEqual(injected, [run.aperture.start, run.aperture.start + 7])
                self.assertEqual([a["syndrome"] for a in run.attempts], checks)
                self.assertEqual(ch.t, deadline)
                self.assertTrue(result["released"])
                self.assertEqual(result["residual"], 0 if revised else 0x220)
                counts.append(ch.faults)
            self.assertEqual(counts[0], counts[1])
