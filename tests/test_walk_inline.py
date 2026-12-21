"""Causality, sign accounting and emitter-to-consumer interfaces."""
from importlib.util import find_spec
from itertools import product
import os
import unittest
from zipfile import ZipFile


HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np
    from php.walk_ca import Schedule, SeamCA
    from php.walk_head import head_records
    from php.walk_inline import Wiring, Meter, Stream, local, pack
    from php.walk_ring import Ring


@unittest.skipUnless(HAVE, "optional walk packages")
class InlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ring = Ring(5)
        cls.w = Wiring(cls.ring)

    def test_sign_and_memory(self):
        w = self.w
        # Actual noisy measurement bits, including intrinsically random
        # measurements. Compare the online path with Stim's batch converter.
        bits = w.dec.noisy.compile_sampler(seed=12).sample(257)
        det, obs = w.dec.circuit.compile_m2d_converter().convert(
            measurements=bits, separate_observables=True)
        words = pack(bits)
        for radius in (0, 2, 4):
            meter = Meter(w, radius=radius, schedule=Schedule())
            for cols in w.records:
                meter.push([words[m] for m in cols])
                self.assertLessEqual(len(meter.stream.queue), 2*radius)
                self.assertEqual(set(meter.previous), set(cols))
            received, flags = meter.finish()
            guess, rejected = local(w, pack(det), radius, Schedule())
            self.assertEqual(received, guess ^ pack(obs)[0])
            self.assertEqual(flags, rejected)

    def test_exhaust_singles(self):
        for w in (self.w, Wiring(Ring(3, arrival=3)), Wiring(self.ring, 12)):
            words, truth, n = w.singles()
            self.assertGreater(n, 0)
            for radius in (2, 4):
                self.assertEqual(local(w, words, radius), (truth, 0))
                self.assertEqual(local(w, words, radius, Schedule()), (truth, 0))

    def test_single_vs_packed(self):
        w = self.w
        noisy = w.dec.noisy.compile_detector_sampler(seed=7).sample(33)
        for radius in (0, 4):
            result, flags = local(w, pack(noisy), radius, Schedule())
            for i, row in enumerate(noisy):
                self.assertEqual(local(w, row.astype(int).tolist(), radius, Schedule()),
                                 (result >> i & 1, flags >> i & 1))

    def test_chain(self):
        # One survivor with no neighbors. It ascends the two levels
        # before the auxiliary absorbing seam disappears.
        ca = SeamCA(5, 12)
        for t in range(24):
            ca.push({(5, 0): 1} if t == 15 else {})
            self.assertEqual(ca.sign, int(t >= 21))
            self.assertFalse(ca.reject)
        with self.assertRaises(ValueError):
            ca.push({})

        w = self.w
        chain = head_records(5, **self.ring.head_args)["timelike"]
        for k in range(1, 6):
            shot = w.dec.shot(chain[:k])
            words = [int(i in shot['events']) for i in range(len(w.dec.checks))]
            self.assertEqual(local(w, words, 4, Schedule()), (int(k <= 2), 0))

    def test_readout_witness(self):
        w = Wiring(self.ring, 12)
        coords = w.dec.circuit.get_final_qubit_coordinates()
        q = next(i for i, xy in coords.items() if xy == [9, 3])
        shot = w.dec.inject(42, q, "X")
        self.assertEqual(sorted(w.loc[v] for v in shot["events"]), [(1, 1, 7), (2, 2, 6)])
        words = [int(i in shot["events"]) for i in range(len(w.dec.checks))]
        self.assertEqual(local(w, words, 0, Schedule())[1], 1)
        self.assertEqual(local(w, words, 4, Schedule()), (shot["actual"], 0))

    def test_late_record(self):
        with self.assertRaises(ValueError):
            Stream(self.w).finish()
        with self.assertRaises(ValueError):
            Meter(self.w).push([1])
        with self.assertRaises(ValueError):
            Stream(self.w, schedule=Schedule((1,)))

    def test_adaptive_t_branch(self):
        # Physical bits a,b include Pauli frames. Check both columns of
        # the induced map, hence arbitrary data and entangled inputs.
        X = np.array([[0, 1], [1, 0]])
        Z = np.diag([1, -1])
        T = np.diag([1, np.exp(1j*np.pi/4)])
        def frame(x, z):
            return np.linalg.matrix_power(X, x) @ np.linalg.matrix_power(Z, z)
        for x, z, u, v, a, b in product(range(2), repeat=6):
            B = a ^ x ^ u
            ket = frame(u, v) @ T @ np.ones(2)/np.sqrt(2)
            bra = np.array([1, (-1)**b * (-1j)**B])/np.sqrt(2)
            gate = np.diag([ket[a]*bra[a], ket[1-a]*bra[1-a]]) @ frame(x, z)
            expected = frame(x, z ^ b ^ v ^ (u & B)) @ T
            scalar = np.trace(expected.conj().T @ gate)/2
            self.assertAlmostEqual(abs(scalar), .5)
            np.testing.assert_allclose(gate, scalar*expected, atol=1e-12)

    @unittest.skipUnless(os.environ.get("GIDNEY_Y_ZIP"), "optional published circuits.zip")
    def test_launch_and_s(self):
        from php import walk_y, walk_s
        with ZipFile(walk_y.read_archive(os.environ['GIDNEY_Y_ZIP'])) as archive:
            for d in (3, 5):
                _, sizes = walk_y.experiment(archive, d)
                self.assertEqual(sizes, (2, d*(d+1)//2-1))
                for before in (1, 2):
                    c = walk_s.experiment(archive, d, before=before)
                    dem = walk_s.active_noise(c).detector_error_model(decompose_errors=True)
                    self.assertEqual(len(dem.shortest_graphlike_error()), d)
