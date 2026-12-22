"""Physical two-qubit edges over time in the d=7 Bell handoff."""

import unittest
from collections import Counter

from php.walk_lake_rect import _plan
from php.walk_lake_turnout import _frame, schedule
from php.walk_lake_turnout_view import LENGTHS, carry_recording

D = 7
P = 2 * (D + 1)


def vertical_edges(rows, width, start, rounds, *, join=False, split=False):
    """Place a walking XX rectangle starting in logical panel zero."""
    def site(x, y):
        half, y = divmod(y + t % 2, P)
        return rows[half], (x + t) % width if width else x + t, y

    edges = set()
    for t in range(start, start + rounds):
        plan = _plan(D, "vertical", t % 2, None, None,
                     join and t == start, split and t == start + rounds - 1)
        for _, op, sites in plan.locations:
            if op == "CX":
                edges.add(frozenset(site(x, y) for x, y in sites))
    return edges


def degrees(edges):
    return Counter(q for edge in edges for q in edge)


class TurnoutConnectivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = carry_recording()
        (port, _), = schedule(run, LENGTHS)
        # Each long XX includes a full interior lap. Verify this on the
        # recorded schedule before taking a representative lap per module.
        cls.main = set()
        for rows, n in zip(("FW", "DV"), LENGTHS):
            a = next(c for c in run["contacts"] if c["axis"] and
                     all(run["life"][c[k]]["slot"] == row + "0"
                         for k, row in zip(("a", "b"), rows)))
            start = a["start"] + 2
            if start + n * P >= a["stop"]:
                raise AssertionError("missing interior XX lap on " + rows)
            cls.main |= vertical_edges(rows, n * P, start, n * P)

        # Use the same physical endpoint mapping as the gate audit for
        # the joined loops and both exit pitches, including split patches.
        cls.port = set()
        for start in (port.join, *port.starts):
            for t in range(start, start + P):
                for (_, _, op, _), sites in _frame(port, t):
                    if op == "CX":
                        cls.port.add(frozenset((("WD" if main else "wd")[side], x, y)
                                               for side, main, x, y in sites))

    def test_turnout_degrees(self):
        edges = self.main | self.port
        links = Counter("".join(sorted((r, s))) for (r, _, _), (s, _, _) in self.port if r != s)
        self.assertEqual(links, {"dw": 16, "Ww": 15, "Dd": 15})
        self.assertEqual(len(self.main), 8432)
        self.assertEqual(len(edges), 8958)
        self.assertEqual(Counter(degrees(edges).values()), {2: 286, 3: 2, 4: 4290, 5: 2, 6: 28})

    def test_each_exit_contains_a_subdivision_of_k33(self):
        # Three loop sites in the last column connect to three branches
        # (west, wrap, exit). The last three paths use distinct inner sites.
        for loop, main in (("w", "W"), ("d", "D")):
            a, b, c = ((loop, P - 1, y) for y in (1, 3, 5))
            used = {a, b, c}
            for row, x, farther in ((loop, P - 2, P - 3), (loop, 0, 1), (main, P, P + 1)):
                q, u, v = (row, x, 2), (row, x, 4), (row, farther, 3)
                self.assertTrue(used.isdisjoint((q, u, v)))
                used.update((q, u, v))
                for edge in ((a, q), (b, q), (c, u), (u, v), (v, q)):
                    self.assertIn(frozenset(edge), self.port)

    def test_aligned_two_panel_aperture(self):
        # A separate geometry experiment. Both origins enter together at
        # x=0 and the entire contact fits before either strip can wrap.
        direct = vertical_edges("WD", None, 0, P, join=True, split=True)
        aperture = {frozenset((("W", x, P - 1), ("D", x + dx, 0)))
                    for x in range(1, 2 * P, 2) for dx in (-1, 1) if x + dx < 2 * P}
        self.assertEqual(len(aperture), 31)
        self.assertEqual(len(direct - self.main), 28)
        self.assertLessEqual(direct - self.main, aperture)
        self.assertEqual(max(degrees(self.main | aperture).values()), 4)

    def test_two_panel_shuttle(self):
        from php.walk_lake_aperture import rendezvous, seam_cycle

        self.assertEqual(rendezvous(0, P), 58 * P)
        self.assertEqual(rendezvous(58 * P, P), 58 * P)
        self.assertEqual(rendezvous(58 * P + 1, P), (58 + 72) * P)
        with self.assertRaisesRegex(ValueError, "incompatible"):
            rendezvous(0, P, (8, 8))

        edges = set()
        for step, (x, active) in enumerate(seam_cycle()):
            self.assertEqual(x, min(step, 2 * P - step))
            self.assertIn(len(active), (13, 14))
            for k in active:
                odd = k | 1
                edges.add(frozenset((("W", odd, P - 1), ("D", 2 * k + 1 - odd, 0))))
            if step == P - 1:
                self.assertEqual(len(edges), 28)
        self.assertEqual(len(edges), 29)
        self.assertEqual(len(self.main | edges), 8461)
        self.assertEqual(max(degrees(self.main | edges).values()), 4)

    def test_shuttle_simultaneous_rectangles(self):
        # All active rectangles in the accepted handoff. W6-W0 spans
        # the wrap. Include occupied idles and check the westbound legs.
        from php.walk_lake_aperture import seam_cycle
        from php.walk_lake_rect import WEST
        from php.walk_lake_turnout import panel

        rectangles = {"W6": "horizontal", "W5": "vertical", "D0": "vertical",
                      **dict.fromkeys(("D1", "D2", "D3", "D4", "F0"), "single")}
        cycle = seam_cycle()
        for step in [*range(2 * P + 1), 327]:
            offset, expected = cycle[step % (2 * P)]
            phase = (WEST if step // P % 2 else 0) + step % 2
            # k=58 aligns W5 and D5 in lab panel 0 on their own strips.
            used, crossing = set(), set()
            for slot, shape in rectangles.items():
                row, j = panel(slot, LENGTHS)
                pair = shape != "single"
                plan = _plan(D, shape, phase, None, None, pair and step == 0, pair and step == 327)
                for layer, gate, qs in plan.locations:
                    sites = []
                    for x, y in qs:
                        r, y0 = divmod(y + step % 2, P)
                        lane = row + r
                        width = LENGTHS[lane // 2] * P
                        home = panel("D5", LENGTHS)[1] if slot == "W5" and r else j
                        site = ("FWDV"[lane], ((58 + home) * P + offset + x) % width, y0)
                        if (layer, site) in used:
                            self.fail(f"collision at {step=} {layer=} {site=}")
                        used.add((layer, site))
                        sites.append(site)
                    if gate == "CX" and frozenset(sites) not in self.main:
                        (a, x, y), (b, u, v) = sorted(sites, reverse=True)
                        self.assertEqual((a, b, y, v, abs(x-u)), ("W", "D", P-1, 0, 1))
                        crossing.add(min(x, u))
            self.assertEqual(sorted(crossing), expected)
