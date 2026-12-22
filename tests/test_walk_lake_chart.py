"""Physical witnesses for the live surgery chart and the meter deadline."""

import unittest
from importlib.util import find_spec
from itertools import product

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_channel import Channel, wire


def _idle(ch, t, slot, sector, *, high=False):
    # Outgoing data idles move by (+1, +1 or -1) in doubled coordinates.
    # Choose one end of the sector's longitudinal axis, away from corners.
    site = [6, 6]
    site[sector] = 2 * (ch.cal.d if high else 1) - 2 * sector * (t % 2)
    ch.add_idle_fault(t, slot, tuple(site), "XZ"[sector])


@unittest.skipUnless(HAVE, "walking dependencies")
class ChartTests(unittest.TestCase):
    def test_fine_ports_expire_inside_one_guard(self):
        from php.walk_lake_channel import Contact

        for duration, axis in product((16, 328), (0, 1)):
            with self.subTest(duration=duration, axis=axis):
                c = Channel(7)
                a, b = c.prep("A"), c.prep("B")
                c.geo.contacts = [Contact(0, duration, a, b, axis)]
                c.change(True)
                c.span(duration, joined=True)
                # Two identical synthetic pairs, on opposite sides of
                # Fine's link deadline, in one uninterrupted guard.
                pair = {(a, 1 - axis, 3, 3), (b, 1 - axis, 4, 0)}
                c.consume({duration: pair}, duration + 2)
                self.assertFalse(any(c.ca.residual()))  # across the former seam
                # Skip the quiet ticks including link expiry at split + 7.
                c.consume({duration + 12: pair}, duration + 14)
                self.assertEqual(set(c.ca.fields[0][0]), pair)

    def test_live_or_pending_at_either_chart_change(self):
        for d, phase, s, opening, high, lead in product(
            (7, 19), range(3), range(2), (True, False), (True, False), (1, 9)
        ):
            with self.subTest(
                d=d, phase=phase, axis=s, opening=opening, high=high, lead=lead
            ):
                ch = Channel(d, phase=phase)
                a, b = ch.prep("A"), ch.prep("B")
                # J = H, physical split S = 2H, chart closes at S + H.
                change = ch.h if opening else 3 * ch.h
                _idle(ch, change - lead, "A", s, high=high)
                ch.span(ch.h)
                if opening:
                    self.assertEqual(len(ch.pending), int(lead == 1))
                    self.assertEqual(len(ch.ca.fields[1][0]), int(lead == 9))
                (m,) = ch.join([("join", "ZX"[s], "A", "B")])
                if not opening:
                    self.assertEqual(len(ch.pending), int(lead == 1))
                    self.assertEqual(len(ch.ca.fields[1][0]), int(lead == 9))

                # An end still in the stack costs B + meter at opening,
                # B at closure. A pending expansion has no live charge yet.
                shift = wire(b, s) ^ (m if opening else 0)
                expected = [(change, a, s, shift)] if lead == 9 else []
                self.assertEqual(ch.changes, expected)
                # The meter sees the low line plus A's last expansion strip.
                # The latter has odd parity exactly in the J - 1 cases.
                bit = int(opening and ((not high) ^ (lead == 1)))
                self.assertEqual(ch.readings([m]), [[bit], [bit]])
                self.assertEqual(ch.t, 3 * ch.h)
                ch.clear([m])
                # Allow more walking without an ideal end probe. The consumed
                # meter cannot change and both surviving signs must now agree.
                ch.span(ch.h)
                self.assertEqual(ch.truth, 0 if high else wire(a, s))
                self.assertEqual(ch.ca.word, ch.truth)
                self.assertEqual(ch.ca.residual(), (0, 0))
                self.assertFalse(ch.ca.rejected)
                self.assertIsNone(ch.terminal_tick)

    def test_omitting_one_change_leaves_an_error(self):
        class MissingChange(Channel):
            def change(self, opening):
                pending = self.pending
                if opening and omit == "strip":
                    self.pending = set()
                super().change(opening)
                self.pending = pending
                if omit == ("opening" if opening else "closing"):
                    # Undo just the local gauge shift. The low lines still
                    # enter the measured product and the CA still advances.
                    self.ca.word ^= self.changes[-1][-1]

        for s, omit in product(range(2), ("opening", "closing", "strip")):
            with self.subTest(axis=s, omit=omit):
                ch = MissingChange()
                ch.prep("A")
                b = ch.prep("B")
                tick = {"opening": ch.h - 9, "closing": 3 * ch.h - 9, "strip": ch.h - 1}
                _idle(ch, tick[omit], "A", s)
                ch.span(ch.h)
                (m,) = ch.join([("join", "ZX"[s], "A", "B")])
                truth, decoded = ch.readings([m])
                self.assertEqual(truth != decoded, omit != "closing")
                ch.span(ch.h)
                error = {"opening": wire(b, s) ^ m, "closing": wire(b, s), "strip": m}
                self.assertEqual(ch.truth ^ ch.ca.word, error[omit])
                self.assertFalse(ch.ca.rejected)

    def test_transverse_product_is_the_observable(self):
        for axis, before in product(range(2), (True, False)):
            with self.subTest(axis=axis, before=before):
                ch = Channel()
                a, b = ch.prep("A"), ch.prep("B")
                t = ch.h - 9 if before else 2 * ch.h + 1
                s = 1 - axis
                _idle(ch, t, "B", s)
                ch.span(ch.h)
                (m,) = ch.join([("join", "ZX"[axis], "A", "B")])
                # Physical transport uses B's low line, while a transverse
                # exit on either patch during the contact and guard pays A.
                self.assertEqual(
                    ch.readings([wire(a, s), wire(b, s)]), [[0, 1], [1, 0]]
                )
                masks = [m, wire(a, axis), wire(b, axis), wire(a, s) ^ wire(b, s)]
                self.assertEqual(ch.readings(masks), [[0, 0, 0, 1], [0, 0, 0, 1]])
                self.assertFalse(ch.ca.rejected)
                self.assertEqual(ch.ca.residual(), (0, 0))
