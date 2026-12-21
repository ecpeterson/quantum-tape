"""Two-ring consumer scoring after a sequence of linear gates."""

import unittest
from cmath import exp, pi
from importlib.util import find_spec
from itertools import product
from types import SimpleNamespace

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class ConsumerTailTests(unittest.TestCase):
    def test_score_against_basis_state_overlap(self):
        from php.walk_lake_pair import score_tail

        def apply(gate, x):
            kind, a, b = gate
            if kind == "CX":
                return x ^ (((x >> a) & 1) << b)
            if ((x >> a) ^ (x >> b)) & 1:
                return x ^ (1 << a) ^ (1 << b)
            return x

        # Under CX12 the first error X1 Z2 becomes X1 X2 Z1 Z2,
        # cancelling the second. The route carries Z0 Z4 to Z1 Z2 Z3 Z4.
        amplitudes = (0.6, 0.8j)
        for actual, j, inverse, flip in product(range(2), repeat=4):
            out = SimpleNamespace(
                amplitudes=amplitudes[::-1] if flip else amplitudes, x=flip, fidelity=1
            )
            for last in (0, 0x3C0, 0x20, 1):
                tail = [
                    (("SWAP", 0, 2), 0x82),
                    (("CX", 1, 2), 0xC6),
                    (("CX", 3, 4), last),
                ]
                # Incoming X0 X4 becomes X0 at the FIX exit and cancels its
                # X0 packet. Bell Z4 and S on X4 together leave Z4^(1 XOR j)
                # before the return CX04. The FIX selector is outside the frame.
                result, known = score_tail(
                    out, actual, j, 0x11, 2, 0x401, inverse, tail
                )
                self.assertEqual(known, 0x3C0 if inverse and j else 0)
                self.assertEqual(result["residual"], last ^ (0 if j else 0x3C0))

                # Sum <ideal(x)|actual(x)> directly, including each physical
                # packet at its own gate. Each branch has squared Frobenius norm 16.
                trace = 0j
                for x in range(32):
                    b = (x ^ (x >> 4)) & 1
                    ideal = exp((-1 if inverse else 1) * 1j * pi / 4 * b)
                    amp = amplitudes[actual ^ b] * (1j if j else -1) ** b
                    target = y = x
                    for gate, error in tail:
                        target, y = apply(gate, target), apply(gate, y)
                        amp *= (-1) ** ((y & (error >> 5)).bit_count())
                        y ^= error & 31
                    if y == target:
                        trace += ideal.conjugate() * amp * (-1) ** (inverse * j * b)
                self.assertAlmostEqual(
                    result["fidelity"], abs(trace) ** 2 / (32 * 16), places=12
                )
