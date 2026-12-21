"""Independent checks of the readout record, detector graph and logical frame."""
from importlib.util import find_spec
from itertools import product
import json
import unittest

if find_spec("stim") and find_spec("pymatching"):
    import numpy as np
    import stim
    from php.walk_circuit import logical_sites, walking_memory
    from php.walk_decode import Decoder, with_noise


@unittest.skipUnless(find_spec("stim") and find_spec("pymatching"), "optional walk packages")
class WalkDecoderTests(unittest.TestCase):
    def test_active_locations_only(self):
        c = stim.Circuit("R 0\nRX 1\nTICK\nCX 0 1\nTICK\nM 0\nMX 1")
        self.assertEqual(with_noise(c, 0), c)
        self.assertEqual(with_noise(c, .01), stim.Circuit("""
            R 0
            X_ERROR(0.01) 0
            RX 1
            Z_ERROR(0.01) 1
            TICK
            CX 0 1
            DEPOLARIZE2(0.01) 0 1
            TICK
            X_ERROR(0.01) 0
            M 0
            Z_ERROR(0.01) 1
            MX 1
        """))
        with self.assertRaises(ValueError):
            with_noise(with_noise(c))
        with self.assertRaises(ValueError):
            with_noise(c, -1)

    def test_all_single_locations(self):
        for basis in "XZ":
            c = walking_memory(3, 3, basis)
            d = Decoder(c)
            rows = d.manifest(responses=True)["responses"]
            for t, q, xs, zs in rows:
                for p, ids in (("X", xs), ("Z", zs), ("Y", sorted(set(xs) ^ set(zs)))):
                    shot = d.inject(t, q, p)
                    self.assertEqual(shot["flips"], ids)
                    self.assertFalse(shot["failed"], (t, q, p))
            # Both outputs of one CX can be wrong in a single channel fault.
            tick = 0
            for op in c:
                if op.name == "TICK":
                    tick += 1
                if op.name == "CX":
                    qs = [q.value for q in op.targets_copy()]
                    for a, b in zip(qs[::2], qs[1::2]):
                        for x, y in product("XYZ", repeat=2):
                            shot = d.shot([(tick, a, x), (tick, b, y)])
                            self.assertFalse(shot["failed"], shot)

    def test_silent_logical_string(self):
        for basis, error in (("X", "Z"), ("Z", "X")):
            c = walking_memory(3, 4, basis)
            d = Decoder(c, p=0)
            qs = {tuple(xy): q for q, xy in c.get_final_qubit_coordinates().items()}
            chain = [(0, qs[xy], error) for xy in logical_sites(3, error)]
            shot = d.shot(chain)
            self.assertEqual(shot["events"], [])
            self.assertEqual(shot["matching"], [])
            self.assertEqual((shot["actual"], shot["predicted"]), (1, 0))
            self.assertTrue(shot["failed"])
            self.assertFalse(d.shot(chain[:1])["failed"])
            self.assertEqual(d.sample(42)["faults"], [])
            self.assertEqual(d.stats(10, 42)["failures"], 0)

    def test_replay_an_ideal_branch(self):
        c = walking_memory(3, 5, pause=(2, 1))
        d = Decoder(c, p=.04)
        converter = c.compile_m2d_converter()
        for seed in range(12):
            shot = d.sample(seed)
            self.assertEqual(shot, d.shot(shot["faults"]))
            self.assertEqual(json.loads(json.dumps(shot)), shot)
            raw = np.array([d.baseline(seed)], dtype=bool)
            raw[0, shot["flips"]] ^= True
            det, obs = converter.convert(measurements=raw, separate_observables=True)
            self.assertEqual(shot["events"], np.flatnonzero(det).tolist())
            self.assertEqual(shot["actual"], int(obs[0, 0]))
            self.assertEqual(shot["predicted"], int(d.matching.decode(det[0])[0]))
        sampler = d.noisy.compile_detector_sampler(seed=5)
        det, obs = sampler.sample(100, separate_observables=True)
        expected = int(np.count_nonzero(d.matching.decode_batch(det) != obs))
        self.assertEqual(d.stats(100, seed=5)["failures"], expected)
        with self.assertRaises(ValueError):
            d.inject(-1, 1, "Y")
        with self.assertRaises(ValueError):
            d.stats(0)
