"""Physical and logical invariants for the sliding memory."""

import importlib.util
import unittest

from php.walk_circuit import checks, data_sites, emit_round, logical_sites, step, walking_memory


class WalkGeometry(unittest.TestCase):
    def test_one_lap_of_three_patches(self):
        for d in (3, 5, 7):
            pitch = 2*d + 2
            width = 3*pitch
            for t in range(width):
                active = set()
                for offset in range(0, width, pitch):
                    opts = dict(circumference=width, offset=offset)
                    current = step(d, t, **opts)
                    start = data_sites(d, t, **opts)
                    end = data_sites(d, t+1, **opts)
                    footprint = start | current.reset.keys()
                    self.assertTrue(start.isdisjoint(current.reset))
                    self.assertTrue(end.isdisjoint(current.measure))
                    self.assertEqual(footprint, end | current.measure.keys())
                    self.assertTrue(active.isdisjoint(footprint))
                    active.update(footprint)
                    self.assertEqual(len(current.reset), d*d + d - 1)
                    self.assertEqual([len(layer) for layer in current.cx],
                                     [d*(d-1)]*3 + [d*d])
                    for layer in current.cx:
                        used = {q for pair in layer for q in pair}
                        self.assertEqual(len(used), 2*len(layer))
                        self.assertLessEqual(used, footprint)
                        for (x, y), (u, v) in layer:
                            self.assertEqual(abs(y-v), 1)
                            self.assertIn((x-u) % width, (1, width-1))
            self.assertEqual(step(d, width, circumference=width), step(d))
            self.assertEqual(step(d, pitch), step(d, offset=pitch))

    def test_invalid_geometry(self):
        for kwargs in [dict(circumference=6), dict(circumference=9), dict(offset=1)]:
            with self.assertRaises(ValueError):
                step(3, **kwargs)
        with self.assertRaises(ValueError):
            step(4)


@unittest.skipUnless(importlib.util.find_spec("stim"), "requires optional Stim")
class WalkCircuit(unittest.TestCase):
    def test_both_logical_paulis_cross_the_same_step(self):
        """Check quantum transport without a known input or a final readout."""
        import stim

        for d, width in [(d, w) for d in (3, 5, 7) for w in (d, 2*d+1)]:
            opts = dict(width=width, circumference=4*d+4, offset=4*d)
            for t, stationary in [(0, False), (1, False), (2, True)]:
                current = step(d, t, **opts, stationary=stationary)
                after = t if stationary else t+1
                active = data_sites(d, t, **opts) | current.reset.keys()
                qids = {q: i for i, q in enumerate(sorted(active))}
                c = stim.Circuit()
                records = emit_round(c, qids, current)

                def pauli(basis, sites):
                    p = stim.PauliString(len(active))
                    for q in sites:
                        p[qids[q]] = basis
                    return p

                flows = []
                for label, sites in current.observable.items():
                    flows.append(stim.Flow(
                        input=pauli(label[0], logical_sites(d, label, t, **opts)),
                        output=pauli(label[0], logical_sites(d, label, after, **opts)),
                        measurements=[records[q] for q in sites]))
                for p, (b, qs) in checks(d, t, **opts).items():
                    flows.append(stim.Flow(input=pauli(b, qs), measurements=[
                        records[q] for q in current.contract[p]]))
                for p, (b, qs) in checks(d, after, **opts).items():
                    flows.append(stim.Flow(output=pauli(b, qs), measurements=[
                        records[q] for q in current.expand[p]]))
                self.assertTrue(c.has_all_flows(flows))

    def test_end_to_end_memory(self):
        for d in (3, 5, 7):
            n = 4*d + 4
            for basis in "XZ":
                c = walking_memory(d, n, basis, circumference=n, pause=(n//2, d))
                self.assertEqual(c.num_ticks, 1 + 6*(n+d))
                self.assertEqual(c.num_detectors, (n+d)*(d*d-1))
                self.assertEqual(c.count_determined_measurements(), c.num_detectors + 1)
                self.assertEqual(c.num_observables, 1)
                self.assertFalse(c.compile_detector_sampler().sample(
                    8, append_observables=True).any())

    @unittest.skipUnless(importlib.util.find_spec("pymatching"), "requires optional matching")
    def test_graphlike_distance(self):
        from php.walk_decode import with_noise

        for d in (3, 5, 7):
            for basis in "XZ":
                with self.subTest(d=d, basis=basis):
                    c = walking_memory(d, 2*d+2, basis, circumference=2*d+2)
                    model = with_noise(c).detector_error_model(decompose_errors=True)
                    self.assertEqual(len(model.shortest_graphlike_error()), d)
