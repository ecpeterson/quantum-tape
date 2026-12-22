"""Physical locality, scheduling and negative controls for the Bell loops."""

import unittest
from importlib.util import find_spec

from php.walk_lake_rect import _plan
from php.walk_lake_turnout import Port, address, audit, local_join, schedule, verify

HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))


class TurnoutTests(unittest.TestCase):
    def test_one_panel_bridge_is_too_short_on_a_long_strip(self):
        # Count cut edges by their smaller unwrapped x coordinate. The
        # direction of the diagonal is fixed by the parity of that x.
        for d in (3, 5, 7):
            p = 2 * d + 2
            links = set()
            for t in range(2 * p):
                for _, op, sites in _plan(d, "vertical", t % 2, None, None, False, False).locations:
                    if op != "CX":
                        continue
                    (x, y), (u, v) = sites
                    if (y + t % 2) // p != (v + t % 2) // p:
                        links.add(t + min(x, u))
                self.assertEqual(len(links), t + 2 * d - 1)

    def test_switch_addresses_and_wait_bound(self):
        for n, m in ((7, 7), (8, 9), (8, 10), (13, 11), (59, 61)):
            p = 16
            for s in range(4, 2 * max(n, m) * p, 2):
                port = Port(7, (n, m), 0, 2, s)
                for a, length, j in zip(port.starts, (n, m), (n - 2, 5)):
                    self.assertLessEqual(s, a)
                    self.assertLess(a - s, length * p)
                    self.assertEqual((a + j * p) % (length * p), 0)
                    for t in range(a, a + p + 1):
                        for x in range(p - 1):
                            main, u, _ = address(7, length, a, t, x, 0)
                            self.assertEqual(main, t - a + x >= p)
                            if main:
                                self.assertEqual(u, (t + j * p + x) % (length * p))
        with self.assertRaises(ValueError):
            address(7, 8, 8, 8, 0, 0)

    def test_reserved_panel_and_guard(self):
        life = [dict(slot=q, birth=200256, prep="Z", end=None) for q in ("W5", "D5")]
        join = dict(a=0, b=1, axis=1, start=200584, stop=200912)
        run = dict(d=7, contacts=[join], life=life, terminal=201240)
        (port, _), = schedule(run)
        self.assertEqual(port.starts, (200992, 200944))
        self.assertEqual(port.ready, 201008)
        with self.assertRaisesRegex(ValueError, "extend walking guard by 24"):
            schedule(run, (24, 9))
        with self.assertRaisesRegex(ValueError, "occupied"):
            schedule(dict(run, life=life + [life[0]]))
        with self.assertRaisesRegex(ValueError, "fresh"):
            schedule(dict(run, life=[life[0], dict(life[1], prep="X")]))
        with self.assertRaisesRegex(ValueError, "join during"):
            schedule(dict(run, contacts=[join, dict(join)]))
        with self.assertRaisesRegex(ValueError, "uninterrupted"):
            schedule(dict(run, strips={}))

    def test_loop_links_in_both_exit_orders(self):
        for d in (3, 5, 7):
            p = 2 * (d + 1)
            for s in (p + 2, 3 * p, 9 * p):
                port = Port(d, (8, 9), 0, 2, s)
                counts = verify(port)
                self.assertEqual(counts["bridge"], p)
                self.assertEqual(counts["exits"], 2 * (p - 1))
        with self.assertRaisesRegex(ValueError, "fault has no physical gate"):
            verify(port, [(0, 0, 1, "CX", [(0, 0), (0, 1)])])

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_rom_uses_only_local_joins_and_bell_source(self):
        from tests.test_walk_lake_strips_rom import groups, COLLISION

        for lengths in ((7, 7), (8, 9), (8, 10), (13, 11)):
            seen = 0
            for ops in groups():
                if ops == COLLISION:
                    continue
                for _, basis, a, b in ops:
                    if not local_join(a, b, int(basis == "X"), lengths):
                        self.assertEqual((basis, a, b), ("X", "W5", "D5"))
                seen += 1
            self.assertEqual(seen, 125)

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_three_idle_faults_in_reference_guard(self):
        # A known decoder timeout even without the turnout. An improved
        # rule may resolve it, but must never silently release a bad frame.
        from php.walk_lake_pair import Run
        from php.walk_lake_turnout_view import inject

        for side in "WD":
            run = Run(p=2e-6, seed=4)
            inject(run, length=3, sides=side)
            r = run.execute()
            if r["rejected"]:
                self.assertEqual(r["ticks"], 201240)
                self.assertFalse(r["released"])
            else:
                self.assertTrue(r["released"])
                self.assertEqual(r["residual"], 0)

    def test_turnout_records_in_offline_gallery(self):
        import json

        from php.walk_lake_turnout_view import SAVED, attach, carry_recording
        from php.walk_lake_view import recordings

        # The old six-row switch archive is a regression fixture independent
        # of the current two-panel port and its program selection.
        traces = {r["id"]: r for r in recordings()["runs"]}
        traces["carry"] = carry_recording()
        archived = json.loads(SAVED.read_text())["runs"]
        self.assertEqual(len(archived), 9)
        runs = [traces[name] for name in archived]
        attach(runs)
        for r in runs:
            if r["id"] == "dirRaw":
                self.assertNotIn("turnouts", r)
                continue
            self.assertEqual(len(r["turnouts"]), 2 if r["id"] == "reuse" else 1)
            for port in r["turnouts"]:
                lives = [r["life"][i] for i in port["ids"]]
                self.assertEqual([q["slot"] for q in lives], ["W5", "D5"])
                self.assertEqual({q["birth"] for q in lives}, {port["birth"]})
                self.assertEqual(port["lengths"], [8, 9])
                row = list(range(7))
                self.assertEqual(port["columns"], [row, [0, 1, 2, 3, 4, 6, 7], row, row])
                self.assertEqual(port["ready"], max(port["starts"]) + 2 * (r["d"] + 1))
                self.assertLessEqual(port["ready"], port["guard"])
                self.assertEqual(port["guard"], 2 * port["split"] - port["join"])
            if r["id"] == "pass":
                self.assertEqual(port["starts"], [200992, 200944])
                self.assertEqual(port["guard"], 201240)

    @unittest.skipUnless(HAVE, "walking dependencies")
    def test_continuous_gallery_ports(self):
        entries = list(audit())
        self.assertEqual(len(entries), 8)
        self.assertEqual(sum(e["mapped"] for e in entries), 200)
        self.assertEqual(sum(e["commands"] for e in entries), 7866624)
        self.assertEqual(max(e["delivered"] - e["split"] for e in entries), 144)
        self.assertEqual({(e["bridge"], e["exits"]) for e in entries}, {(16, 30)})
