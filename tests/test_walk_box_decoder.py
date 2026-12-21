from importlib.util import find_spec
from itertools import combinations
import random
import unittest
from php.walk_box_decoder import Boxes, Summary, winners
from php.walk_local_lift import Column, LocalSpace


class BoxTests(unittest.TestCase):
    def test_conflicts(self):
        # An incomparable pair blocks, even with overlap. A maximal
        # proposal for their whole set supersedes both and all ties.
        cases = {1:{1,2}, 2:{2,3}, 3:{4}, 4:{4}}
        self.assertEqual(list(winners(cases)), [3])
        cases[6] = {1,2,3}
        cases[7] = {1,2,3}
        self.assertEqual(list(winners(cases)), [3,6])

    def test_tentative_paths(self):
        # Path leaves the base cell and returns through the halo.
        pos = [(0,0,0), (0,1,0), (0,1,-1), (0,0,-1)]
        cols = [Column(pos[u], frozenset((u,v)), m)
                for u,v,m in ((0,3,1), (2,3,2), (1,2,4))]
        boxes = Boxes(pos, cols, trace=True)
        tmp = boxes._route(Summary(frozenset((0,1))), (0,0,0), 4, 1, False)
        self.assertEqual(tmp.label, 7)
        self.assertFalse(tmp.roots)
        self.assertEqual(boxes.decode([0,1], [8])[:2], (7, []))
        self.assertTrue(boxes.decode([0], [8])[1])

    def test_parent_only(self):
        pos = [(0, x, 0) for x in range(15)]
        cols = [Column(pos[i], frozenset((i,i+1)), 1 << i) for i in range(14)]
        word, cells, log = Boxes(pos, cols, trace=True).decode([0, 14], [2,32])
        self.assertEqual([r["remaining"] for r in log], [2,0])
        self.assertEqual([len(r["winners"]) for r in log], [0,1])
        self.assertEqual((word, cells), ((1 << 14)-1, []))

    def test_wrap_and_free_ends(self):
        pos = [(0,0,0), (0,63,0), (0,32,0)]
        cols = [Column(pos[0], frozenset((0,1)), 2), Column(pos[2], frozenset([2]), 5)]
        self.assertEqual(Boxes(pos, cols, period=64, trace=True).decode([0,1,2],[8])[:2],
                         (7, []))

    def test_erased_hit_shares_parent_with_survivor(self):
        pos = [(0, i, 0) for i in range(67)]
        edges = [Column(pos[0], frozenset([0]), 42)]
        edges.extend(Column(pos[i], frozenset([i,i+1]), 1) for i in range(1,66))
        word, pending, log = Boxes(pos,edges,trace=True).decode([0,1,66], [2,32,512])
        self.assertEqual([s["remaining"] for s in log], [2,2,0])
        self.assertEqual([s["cumulative"] for s in log], [42,42,43])
        self.assertEqual((word,pending), (43,[]))

    def test_exhaustive_small_graphs(self):
        rng = random.Random(127)
        for _ in range(25):
            pos = [(0,i,0) for i in range(6)]
            # Flat signed graph, so all lifts of the same syndrome agree.
            color = [rng.randrange(256) for i in pos]
            cols = [Column(pos[u], frozenset((u,v)), color[u]^color[v])
                    for u,v in combinations(range(6),2) if rng.random() < .27]
            cols += [Column(pos[u], frozenset([u]), color[u]) for u in range(6)
                     if rng.random() < .2]
            space = LocalSpace(enumerate(cols))
            decoder = Boxes(pos,cols,trace=True)
            for s in range(64):
                active = [u for u in range(6) if s >> u & 1]
                expected = space.solve(active)
                m, pending, _ = decoder.decode(active, [8])
                self.assertEqual(not pending, expected is not None)
                if expected:
                    self.assertEqual(m,expected[0])

    @unittest.skipUnless(all(find_spec(x) for x in ("stim","numpy","pymatching")), "walking packages")
    def test_independent_of_equivalent_sign_convention(self):
        import stim
        from php.walk_incidence import elementary, ordered_signatures
        from php.walk_port_rank import layout
        # The two free-end collisions at the exposed tip in the d=5 slab.
        c, _ = elementary(5, "T+Y")
        _, port, rows = layout(5, "T+Y")
        pos = [(t, x//2, y//2) for t, row in enumerate([*rows, port]) for x,y in row]
        swaps = {154: 9, 156: 10}
        changed = stim.Circuit()
        u = 0
        for op in c:
            changed.append(op)
            if op.name == "DETECTOR":
                if u in swaps:
                    changed.append("OBSERVABLE_INCLUDE", op.targets_copy(), swaps[u])
                u += 1
        base, alt = ordered_signatures(c), ordered_signatures(changed)
        self.assertEqual(len(base), len(alt))
        for (h, a), (g, b) in zip(base, alt, strict=True):
            self.assertEqual(h, g)
            self.assertEqual(a ^ b, sum(1 << swaps[v] for v in h if v in swaps))
        def decode(sig, hit):
            edges = [Column(pos[h[0]], frozenset(h), mask) for h, mask in sig if h]
            return Boxes(pos, edges, period=42, trace=True).decode([hit], [2])[:2]
        for v, k in swaps.items():
            self.assertEqual([m for h,m in base if h == (v,)], [0, 1 << k])
            self.assertEqual(decode(base,v), (0, []))
            self.assertEqual(decode(alt,v), (1 << k, []))

    @unittest.skipUnless(all(find_spec(x) for x in ("stim","numpy","pymatching")), "walking packages")
    def test_actual_templates(self):
        from php.walk_incidence import incidence
        for op in ("S+NARROW", "T+Y", "PARK"):
            _, columns, data = incidence(5, op)
            self.assertTrue(all(1 <= len(e.detectors) <= 2 for e in columns))
            self.assertEqual(data["silent"], [])
            self.assertLessEqual(max(data["max_jump"]), 2)
