"""Physical CX, reverse-CX and SWAP on moving double tape."""
from importlib.util import find_spec
from itertools import product
import unittest

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    import stim

    from php.walk_circuit import logical_sites
    from php.walk_decode import with_noise
    from php.walk_tile import tile


KINDS = ("CX", "XC", "SWAP")


@unittest.skipUnless(HAVE, "optional walk packages")
class TileTests(unittest.TestCase):
    def test_open_tile_and_measurement_map(self):
        d, pitch = 3, 8
        for kind, phase in product(KINDS, range(2)):
            t = tile(d, kind, phase=phase, before=0, after=0, offset=3*pitch,
                     circumference=4*pitch)
            c = t.circuit
            self.assertEqual(c.num_ticks, 6*3*d)
            self.assertEqual(len(t.flows), 4)
            self.assertTrue(c.has_all_flows(t.flows))
            self.assertEqual(set(t.byproducts), {"XA", "ZA", "XB", "ZB"})
            self.assertEqual(''.join(t.records), 'abcdefgh' if kind == 'SWAP' else 'abcde')
            self.assertEqual(len(t.incoming), 2*(d*d-1))
            self.assertEqual(len(t.outgoing), 2*(d*d-1))
            coords = c.get_final_qubit_coordinates()
            tick, measurements = 0, []
            for op in c:
                if op.name == "TICK":
                    tick += 1
                elif op.name in ("MX", "M"):
                    self.assertEqual(tick % 6, 0)
                    measurements.extend((tick//6-1, tuple(coords[q.value])) for q in op.targets_copy())
                elif op.name == "CX":
                    qs = [coords[q.value] for q in op.targets_copy()]
                    for (x, y), (u, v) in zip(qs[::2], qs[1::2]):
                        self.assertIn(abs(x-u), (1, 4*pitch-1))
                        self.assertEqual(abs(y-v), 1)
            self.assertEqual(measurements, t.measurements)
            self.assertEqual(len(measurements), len(set(measurements)))
            # The surgery bits are available by the end of each window.
            letters = ('ab', 'cdef', 'gh') if kind == 'SWAP' else ('a', 'bc', 'de')
            for window, keys in enumerate(letters, start=1):
                for key in keys:
                    self.assertLess(max(t.measurements[i][0] for i in t.records[key]), window*d)

    def test_truth_table_both_bases(self):
        d, pitch = 3, 8
        for kind, basis in product(KINDS, 'XZ'):
            t = tile(d, kind, before=0, after=0, basis=basis)
            c = t.circuit
            split = next(i for i, op in enumerate(c) if op.name == 'TICK')
            ids = {tuple(q): i for i, q in c.get_final_qubit_coordinates().items()}
            converter = c.compile_m2d_converter()
            for a, b in product(range(2), repeat=2):
                # Flip specified logical inputs at the physical preparation.
                altered = c[:split]
                for slot, bit in enumerate((a, b)):
                    if bit:
                        pauli = 'X' if basis == 'Z' else 'Z'
                        sites = logical_sites(d, pauli, offset=pitch*slot)
                        altered.append(pauli, [ids[q] for q in sites])
                altered += c[split:]
                bits = altered.compile_sampler(seed=19).sample(16)
                syndrome, actual = converter.convert(measurements=bits, separate_observables=True)
                if kind == 'SWAP':
                    expected = (b, a)
                elif (kind == 'CX') == (basis == 'Z'):
                    expected = (a, b ^ a)
                else:
                    expected = (a ^ b, b)
                self.assertFalse(syndrome.any())
                self.assertTrue(np.all(actual == expected), (kind, basis, a, b, actual))

    def test_detectors_and_distance(self):
        for kind, basis in product(KINDS, 'XZ'):
            for d, phase, pad in ((3, 0, 0), (5, 1, 2)):
                c = tile(d, kind, basis=basis, phase=phase, before=pad, after=pad).circuit
                self.assertEqual(c.num_ticks, 6*(3*d+2*pad)+1)
                self.assertEqual(c.count_determined_measurements(), c.num_detectors+2)
                dem = with_noise(c).detector_error_model(decompose_errors=True)
                self.assertEqual(len(dem.shortest_graphlike_error()), d)

    def test_invalid(self):
        for kwargs in (dict(phase=-1), dict(kind="CY"), dict(basis="Y"),
                       dict(offset=1), dict(circumference=12), dict(after=-1)):
            with self.assertRaises(ValueError):
                tile(3, **kwargs)
