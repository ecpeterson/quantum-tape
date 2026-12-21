"""The physical strip supports the graph ports, including the Y source."""

import itertools
import unittest
from importlib.util import find_spec
from shutil import which

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np

    from php.walk_faults import augmented
    from php.walk_locality import (
        Routes,
        audit,
        carry_trees,
        path,
        pressure_templates,
        reduce_labels,
        service,
        shortcut_routes,
        templates,
        vertex_sites,
    )
    from php.walk_noisy import PARK, Machine
    from php.walk_program import wiring


@unittest.skipUnless(HAVE, "needs optional walk packages")
class LocalityTests(unittest.TestCase):
    def test_paths(self):
        for d in (3, 5, 7):
            w = 14 * (d + 1)
            h = 4 * (d + 1)
            parent, depth = wiring(d)
            root = min(depth, key=depth.get)
            for q in parent:
                route = path(d, root, q)
                self.assertEqual(len(route), 1 + depth[q])
                self.assertEqual((route[0], route[-1]), (root, q))
                for (x, y), (a, b) in itertools.pairwise(route):
                    self.assertIn((a - x) % w, (1, w - 1))
                    self.assertEqual(abs(b - y), 1)
                    self.assertTrue(0 <= b < h)
            self.assertEqual(len(path(d, (0, 0), (w - 1, 1))), 2)

    def test_folded_lanes(self):
        r = Routes()
        p = path(3, (0, 0), (3, 3))
        r.send(p, 2, True)
        r.send(p[:2], 2, True)
        self.assertEqual(r.summary(), {"lanes": 2, "clocks": 5})
        self.assertEqual(r.active[2, (0, 0), (1, 1)], 2)
        self.assertEqual(r.active[2, (1, 1), (0, 0)], 1)
        self.assertEqual(r.active[4, (1, 1), (0, 0)], 1)
        self.assertEqual(sum(r.active.values()), 8)

    def test_mapping_and_reduction(self):
        d = 3
        engine = Machine(d, 0.001, 0.0001, 42)
        key, following = ("WAIT", True, "T"), ("S", False, "")
        r = audit(engine, key, following)
        self.assertEqual((r["max_hops"], r["max_rounds"]), (4, 2))
        self.assertLessEqual(r["carry_hops"], 4)
        self.assertLessEqual(r["carry_rounds"], 1)
        self.assertEqual(r["transport"]["all"]["clocks"], 4)
        self.assertGreater(r["transport"]["all"]["lanes"], r["transport"]["1"]["lanes"])
        m = engine.make_decoder(key, following)
        mask = {(u, -1 if v is None else v): e["fault_ids"] for u, v, e in m.edges()}
        circuit = augmented(d, key, following, engine.p, engine.idle, d)
        samples = circuit.compile_detector_sampler(seed=42).sample(32)
        nonzero = False
        for row in samples:
            selected = []
            for u, v in m.decode_to_edges_array(row).tolist():
                u, v = (u, v) if (u, v) in mask else (v, u)
                selected.append((u, None if v == -1 else v, mask[u, v]))
            packet, carry = reduce_labels(d, key, following, selected)
            truth = m.decode(row).tolist()
            self.assertEqual(packet, sum(x << i for i, x in enumerate(truth[:14])))
            self.assertEqual(carry, tuple(truth[14:][::-1]))
            nonzero |= any(carry)
        self.assertTrue(nonzero)

    def test_extra_windows(self):
        self.assertEqual(len(set(templates())), 23)
        self.assertEqual(len(set(pressure_templates())), 38)
        engine = Machine(3, 0.0001, 0.00001, 0)
        for k, f in templates()[-5:]:
            self.assertEqual(len(vertex_sites(3, k, f)), engine.make_decoder(k, f).num_detectors)
        self.assertEqual(len(vertex_sites(3, PARK, None)), 4 * 8)

    @unittest.skipUnless(which("c++"), "requires C++ compiler")
    def test_shortcut_traffic(self):
        from php.walk_offers import Offers
        from php.walk_syndrome import _plan

        d = 3
        k, f = ("WAIT", True, "T"), ("S", False, "")
        m = Machine(d, 0.0001, 0.00001, 3)
        decoder = Offers(m.make_decoder(k, f), radius=2)
        arcs = decoder.arcs()
        np.testing.assert_array_equal(arcs[:, :2], decoder.routes())
        sites = vertex_sites(d, k, f)
        ports = _plan(d, *k).outgoing
        traffic = shortcut_routes(d, sites, arcs[:, :2], periods=(23,))
        slow = Routes()
        for j, (u, v) in enumerate(arcs[:, :2]):
            slow.send(path(d, sites[u][:2], sites[v][:2]), j % 23)
        self.assertEqual(traffic["transport"]["23"], slow.summary())
        self.assertEqual(sum(slow.active.values()), traffic["total_word_hops"])
        carry = carry_trees(d, sites, ports, decoder, arcs)
        self.assertLessEqual(carry["carry_hops"], 4 * max(decoder.depth, 2))
        self.assertGreater(carry["carry_bit_lanes"], 0)
        row = dict(**traffic, **carry, vertices=len(sites), fan=decoder.fan, gain=decoder.gain)
        rates = service(d, row, "23")
        self.assertEqual(rates["ticks_per_exchange"], slow.clocks + 8)
        self.assertLess(rates["plain"]["ticks"], rates["two_refinements_ranks"]["ticks"])
