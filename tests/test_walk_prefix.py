"""A ZZ decision from only the measurements made up to the chosen cut."""
from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("pymatching"), "optional walking ring")
class PrefixTests(unittest.TestCase):
    def test_stop_at_each_merged_round(self):
        from php.walk_decode import Decoder
        from php.walk_head import head_records
        from php.walk_prefix import prefix
        from php.walk_ring import Ring

        ring = Ring(5)
        records = head_records(5, **ring.head_args)
        for k in range(1, 6):
            part = prefix(ring, k)
            self.assertEqual(part.num_ticks, 6 * (ring.before + k))
            self.assertEqual(part.num_observables, 1)
            dec = Decoder(part)
            self.assertEqual(dec.observables[0], records["zz"])
            self.assertEqual(len(dec.noisy.shortest_graphlike_error()), k)
            # A string reaching the open cut has no visible endpoint yet.
            shot = dec.shot(records["timelike"][:k])
            self.assertEqual(shot["events"], [])
            self.assertEqual(shot["actual"], 1)
            if k > 2:
                self.assertFalse(dec.shot(records["timelike"][:1])["failed"])

    def test_marked_boundary(self):
        from php.walk_decode import Decoder
        from php.walk_prefix import prefix, gauge
        from php.walk_ring import Ring

        # The last pair crosses x = 0 in the local coordinate system.
        for ring in (Ring(3, arrival=0), Ring(5), Ring(3, arrival=3)):
            d = ring.distance
            dec = Decoder(prefix(ring, d))
            raw, selected = gauge(dec, ring)
            self.assertEqual(len(raw), d * ring.before + d + 1)
            self.assertEqual(len(selected), ring.before * (d*d - 1) // 2)
            sites = dec.circuit.get_final_qubit_coordinates()
            for m in raw:
                tick, q, basis = dec.measurements[m]
                t = tick // 6 - 1
                x = (sites[q][0] - t) % ring.width
                self.assertEqual(basis, "Z")
                self.assertLessEqual(t, ring.before)
                self.assertLessEqual(abs(x - (2*d + 1)), 2)

            coords = dec.circuit.get_detector_coordinates()
            for u, v, _, mask in dec.edges:
                x, _, t, basis = coords[u]
                i = (x - t) % ring.width // 2
                marked = (v == -1 and basis == 0 and d-1 <= i <= d+2
                          and t <= ring.before + 1)
                self.assertEqual(mask ^ (u in selected) ^ (v in selected), marked)

    def test_faults_on_virtual_grid(self):
        # Before any matching decomposition, each fault in the Z sector
        # should have a path of at most three virtual edges. As in Stream,
        # combine rows in pairs and XOR coincident endpoints at the seam.
        from php.walk_decode import Decoder
        from php.walk_prefix import prefix, gauge
        from php.walk_ring import Ring

        for ring in (Ring(3, arrival=3), Ring(5)):
            d, p = ring.distance, ring.before
            dec = Decoder(prefix(ring, d))
            _, selected = gauge(dec, ring)
            grid = {}
            for n, (x, y, t, b) in dec.circuit.get_detector_coordinates().items():
                if b == 0:
                    i = (x - t) % ring.width // 2
                    j = (y - t % 2) // 2
                    grid[n] = (i - (i > d), j // 2, t)
            off_seam = [q for q in grid.values() if q[0] != d]
            self.assertEqual(len(off_seam), len(set(off_seam)))
            for op in dec.noisy.detector_error_model().flattened():
                if op.type != "error":
                    continue
                targets = op.targets_copy()
                ids = {a.val for a in targets if a.is_relative_detector_id()} & grid.keys()
                mark = any(a.is_logical_observable_id() for a in targets) ^ (len(ids & selected) % 2)
                self.assertLessEqual(len(ids), 2)
                if not ids:
                    self.assertFalse(mark)
                    continue
                x, y, t = grid[ids.pop()]
                if ids:
                    u, v, s = grid[ids.pop()]
                    self.assertFalse(mark)
                    self.assertLessEqual(abs(x-u) + abs(y-v), 2)
                    self.assertLessEqual(abs(t-s), 1)
                    if max(s, t) <= p:
                        self.assertGreater((x-d)*(u-d), 0)
                elif mark:
                    self.assertLessEqual(abs(x-d), 1)
                    self.assertLessEqual(t, p+1)
                else:
                    self.assertTrue(x in (1, 2*d-1) or t == p+d-1)

    def test_invalid(self):
        from php.walk_prefix import prefix
        from php.walk_ring import Ring

        for ring, k in ((Ring(), 0), (Ring(), 6), (Ring(basis="X"), 1),
                        (Ring(command="ZZ"), 1), (Ring(command="I"), 1)):
            with self.assertRaises(ValueError):
                prefix(ring, k)

    def test_random_parity_with_delayed_references(self):
        from php.walk_ca import Schedule, parity
        from php.walk_circuit import logical_sites
        from php.walk_inline import Stream, Wiring, pack
        from php.walk_ring import Ring

        ring = Ring(5)
        w = Wiring(ring, p=0)
        c = w.dec.circuit
        start = next(i for i, op in enumerate(c) if op.name == "TICK")
        probe = c[:start]
        # Ideal test fixture. Entangle each patch with a reference by a
        # controlled logical X. Neither reference enters the moving head.
        ids = {tuple(xy): n for n, xy in c.get_final_qubit_coordinates().items()}
        refs = [c.num_qubits, c.num_qubits + 1]
        probe.append("H", refs)
        for slot, ref in enumerate(refs):
            for q in logical_sites(ring.distance, "X", offset=slot*ring.pitch):
                probe.append("CX", [ref, ids[q]])
        probe += c[start:]
        probe.append("M", refs)
        bits = pack(probe.compile_sampler(seed=31).sample(128))
        stream = Stream(w, schedule=Schedule(timers=(2, 3), delay=1))
        for cols in w.rounds:
            stream.push({v: parity(bits[m] for m in w.dec.checks[v]) for v in cols})
        correction, flags = stream.finish()
        result = correction ^ parity(bits[m] for m in w.raw)
        self.assertEqual(flags, 0)
        self.assertTrue(0 < result.bit_count() < 128)
        self.assertEqual(result, bits[-2] ^ bits[-1])
