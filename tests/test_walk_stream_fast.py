"""Tie the packed kernel to the bit-parallel Python reference."""

import unittest
from importlib.util import find_spec
from shutil import which

HAVE = find_spec("numpy") and which("c++")
if HAVE:
    import numpy as np

    from php.walk_ca import Schedule, SeamCA, union
    from php.walk_stream_fast import decode


def _reference(phi, k, horizon):
    n, t, w, h = phi.shape
    ca = SeamCA(
        w + 1,
        t + horizon,
        Schedule(tuple(2 << i for i in range(k)), split_phase=1, prefer_young=True),
    )
    words = np.packbits(phi, axis=0, bitorder="little")
    for i in range(t):
        ca.push(
            {
                (x + 1, y): int.from_bytes(words[:, i, x, y].tobytes(), "little")
                for x in range(w)
                for y in range(h)
            }
        )
    for _ in range(horizon):
        ca.push({})
    left = union(
        bits for layer in ca.layers for site in layer[0].values() for bits in site.values()
    )
    return tuple(np.array([(m >> i) & 1 for i in range(n)], bool) for m in [ca.sign, left])


@unittest.skipUnless(HAVE, "requires numpy and a C++17 compiler")
class StreamTests(unittest.TestCase):
    def test_reference(self):
        for n, d, k, t, horizon in [
            (1, 3, 1, 10, 0),
            (33, 5, 2, 20, 30),
            (64, 7, 5, 12, 11),
            (65, 5, 5, 36, 55),
            (133, 7, 6, 76, 11),
            (257, 7, 5, 7, 45),
        ]:
            with self.subTest(n=n, d=d, k=k, t=t, horizon=horizon):
                phi = np.random.default_rng(n).random((n, t, d - 1, (d + 1) // 2)) < 0.14
                expected = _reference(phi, k, horizon)
                actual = decode(phi, k, horizon, threads=3)
                np.testing.assert_array_equal(actual, expected)

    def test_first_split(self):
        # All 65 shots check the last partial block. Every cut crossing
        # toggles the parity. A charge present at t=0 shifts before t=1.
        phi = np.zeros((65, 2, 6, 7), np.uint8)
        phi[::2, 0, -1, 0] = 1
        phi[1::2, 0, 0, 0] = 1
        expected = np.arange(len(phi)) % 2 == 0
        for step in (1, 2):
            s, r = decode(phi[:, :step], cleanout=0)
            np.testing.assert_array_equal(s, expected & (step == 2))
            np.testing.assert_array_equal(r, np.full(len(phi), step == 1))
        phi[:, 0, -1, 6] = 1
        s, r = decode(phi)
        np.testing.assert_array_equal(s, ~expected)
        self.assertFalse(r.any())

    def test_invalid(self):
        phi = np.zeros((2, 1, 2, 1), np.uint8)
        for shape in ((1,), (1, 1, 3, 1), (0, 1, 2, 1)):
            with self.assertRaises(ValueError):
                decode(np.zeros(shape, bool))
        for bad in ({"K": 7}, {"cleanout": -1}, {"threads": 0}):
            with self.assertRaises(ValueError):
                decode(phi, **bad)
        with self.assertRaises(ValueError):
            decode(phi + 2)
