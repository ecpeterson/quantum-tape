"""Distance-seven dock multicast and the one-lap T dependency."""

import os
import unittest
from importlib.util import find_spec

HAVE = all(find_spec(lib) for lib in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_broadcast import audit, changed_sites, link_bound, subtree, transmit
    from php.walk_program import early_y_program


@unittest.skipUnless(HAVE, "requires walking dependencies")
class DockTests(unittest.TestCase):
    def test_resident_program(self):
        laps = list(early_y_program())
        self.assertEqual(len(laps), 35)
        self.assertEqual([r.name for r in laps[-4:]], ["FIX", "CHECK", "WAIT", "EXIT"])
        self.assertEqual([i for i, r in enumerate(laps) if r.source], list(range(2, 31, 2)))
        for i, r in enumerate(laps):
            if r.name == "T":
                self.assertTrue(r.source)
                self.assertTrue(laps[i+1].name.startswith("FIX"))

    def test_dock_tree(self):
        changes = changed_sites(7)
        self.assertEqual(changes, changed_sites(7, ""))
        self.assertEqual({t: len(s) for t, s in changes.items()}, dict.fromkeys(range(7), 32))
        taps = set.union(*changes.values())
        tree = subtree(7, taps)
        self.assertEqual((len(taps), len(tree)), (80, 98))
        leaf = max(taps, key=lambda q: tree[q][1])
        self.assertEqual(tree[leaf][1], 15)
        # At depth 15 the final hop sends from tick 24 for group zero.
        nine = [(leaf, 24 + 6 * group + i) for group in range(3) for i in range(3)]
        for bit in (0, 1):
            clean = transmit(tree, bit)
            self.assertEqual(clean[leaf], (55, bit))
            self.assertTrue(all(v == bit for _, v in clean.values()))
            for skip in range(9):
                self.assertEqual(transmit(tree, bit, nine[:skip] + nine[skip+1:]), clean)
            self.assertEqual(transmit(tree, bit, nine)[leaf], (55, bit ^ 1))
            # Five bad symbols on the same root link destroy one group
            # across the whole subtree. Local votes still preserve J.
            branch = next(q for q, (_, depth) in tree.items() if depth == 1)
            self.assertEqual(transmit(tree, bit, [(branch, i) for i in range(5)]), clean)
        self.assertAlmostEqual(link_bound(15, .001, 15, 80), 6.328125e-13, delta=1e-24)

    @unittest.skipUnless(HAVE and os.environ.get("GIDNEY_Y_ZIP"), "requires Y-source circuits")
    def test_sign_before_successor(self):
        import numpy as np
        from php.walk_hierarchy_factory import FactoryHierarchy, StreamRow, T_WITH_Y

        engine = FactoryHierarchy(7, .001, .0001, 42)
        live = engine.live[0] = engine.stream()
        line = live.line = StreamRow(engine.make_decoder(T_WITH_Y, ...), engine)
        line.t, line.clock = 7, 2 * 112 + 7
        a = line.g.a
        # Real signed detector edge touching the T result in rows 8 and 9.
        u, v = next((u, v) for u, v, _, m in a.arcs.tolist()
                    if m == 1024 and v >= 0 and a.pos[u][0] == 8 and a.pos[v][0] == 9)
        prefix = np.zeros((1, a.cuts[93]), np.uint8)
        prefix[0, [u, v]] = 1
        self.assertEqual(engine.early_t(prefix, [0]).tolist(), [1])
        self.assertIs(line.g.following, ...)
        self.assertEqual((line.t, live.issue_clock()), (93, 95))
        # The same state consumes the remaining rows exactly once.
        key = ("S+NARROW", False, "")
        g = engine.make_decoder(T_WITH_Y, key)
        window = np.zeros((1, g.end), np.uint8)
        window[0, :prefix.shape[1]] = prefix[0]
        packet = engine.decode(T_WITH_Y, key, window, len(a.outgoing))
        self.assertEqual(packet[0, 10], 1)
        self.assertEqual((engine.stats["rows"], engine.stats["hits"]), (112, 2))

    @unittest.skipUnless(HAVE and os.environ.get("GIDNEY_Y_ZIP"), "requires Y-source circuits")
    def test_dock_timing_and_handoff(self):
        from php.walk_atlas_align import check_join

        result = audit()
        self.assertEqual(result["last_updates"], [60, 76, 92, 68, 84] * 3)
        self.assertEqual(result["y_first_layer"], (103, 1))
        self.assertEqual(result["first_branches"], [19, 60])
        self.assertEqual(result["ready_protected_four_ticks_per_round"], 109)
        for suffix in ("", "+NARROW"):
            for dock in ("S", "DUMP"):
                join = check_join(7, ("T", True, ""), (dock + suffix, False, ""))
                part = join["dock"]
                self.assertEqual(part["bad_before"], 44 if dock == "S" else 0)
                self.assertEqual(part["bad_after"], 0)
                self.assertFalse(part.get("controller_on_disjoint", {}).get("disjoint"))
