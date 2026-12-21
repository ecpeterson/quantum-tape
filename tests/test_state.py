"""Independent dense checks of the quantum engine and sparse scaling cases."""

import cmath
import math
import random
import unittest
from unittest.mock import patch

from php.state import State, StateLimitError


class Dense:
    """Tiny state-vector oracle. Qubit zero is the most significant bit."""

    def __init__(self, n):
        self.n = n
        self.a = [1] + [0] * (2**n - 1)

    def mask(self, i):
        return 1 << (self.n - i - 1)

    def apply(self, gate, i, j):
        m, p = self.mask(i), self.mask(j)
        for k in range(len(self.a)):
            if gate == "h" and not k & m:
                u, v = self.a[k], self.a[k | m]
                self.a[k] = (u + v) / math.sqrt(2)
                self.a[k | m] = (u - v) / math.sqrt(2)
            elif gate == "x" and not k & m:
                self.a[k], self.a[k | m] = self.a[k | m], self.a[k]
            elif gate == "swap" and k & m and not k & p:
                other = k ^ m ^ p
                self.a[k], self.a[other] = self.a[other], self.a[k]
            elif gate == "cx" and k & m and not k & p:
                self.a[k], self.a[k | p] = self.a[k | p], self.a[k]
            elif gate == "t" and k & m:
                self.a[k] *= cmath.exp(1j * math.pi / 4)
            elif gate == "s" and k & m:
                self.a[k] *= 1j
            elif gate == "z" and k & m:
                self.a[k] *= -1
            elif gate == "cs" and k & m and k & p:
                self.a[k] *= 1j
            elif gate == "cz" and k & m and k & p:
                self.a[k] *= -1

    def postselect(self, i, bit):
        for k in range(len(self.a)):
            if bool(k & self.mask(i)) != bit:
                self.a[k] = 0
        norm = math.sqrt(sum(abs(a) ** 2 for a in self.a))
        self.a = [a / norm for a in self.a]

    def bloch(self, i):
        x = y = z = 0
        for k, u in enumerate(self.a):
            if not k & self.mask(i):
                v = self.a[k | self.mask(i)]
                x += 2 * (u.conjugate() * v).real
                y += 2 * (u.conjugate() * v).imag
                z += abs(u) ** 2 - abs(v) ** 2
        return x, y, z


class StateTests(unittest.TestCase):
    def test_dense_oracle_including_collapse_and_swaps(self):
        rng = random.Random(4207)
        n = 5
        for seed in range(10):
            s, oracle = State(n, seed=seed), Dense(n)
            for step in range(96):
                gate = rng.choice("h h h t x z cs cs cz swap measure reset".split())
                i, j = rng.sample(range(n), 2)
                if gate in ("measure", "reset"):
                    bit = getattr(s, gate)(i)
                    oracle.postselect(i, bit)
                    if gate == "reset" and bit == 0:
                        oracle.apply("x", i, j)
                else:
                    if gate in ("cs", "cz", "swap"):
                        getattr(s, gate)(i, j)
                    else:
                        getattr(s, gate)(i)
                    oracle.apply(gate, i, j)
                with self.subTest(seed=seed, step=step, gate=gate):
                    dist = s.probabilities()
                    for k, a in enumerate(oracle.a):
                        self.assertAlmostEqual(dist.get(f"{k:0{n}b}", 0), abs(a) ** 2)
                    for q in range(n):
                        for actual, expected in zip(s.bloch(q), oracle.bloch(q)):
                            self.assertAlmostEqual(actual, expected)

    def test_non_clifford_interference(self):
        s = State(1)
        s.h(0)
        for _ in range(8001):
            s.t(0)
        s.h(0)
        self.assertAlmostEqual(s.probability(0), (1 - 1 / math.sqrt(2)) / 2)

    def test_exact_sampling_resolves_the_last_random_bit(self):
        # H T H gives p=(2-√2)/4. Force the first random block to be
        # floor(2^53 p), so only the next block can determine the outcome.
        scale = 1 << 53
        first = (1 << 52) - math.isqrt(1 << 103) - 1
        for second, outcome in ((0, 1), (scale - 1, 0)):
            s = State(1)
            s.h(0)
            s.t(0)
            s.h(0)
            blocks = [first / scale, second / scale]
            with patch.object(random.Random, "random", side_effect=blocks) as draw:
                self.assertEqual(s.measure(0), outcome)
                self.assertEqual(draw.call_count, 2)
            self.assertEqual(s.probabilities(), {str(outcome): 1.0})

    def test_deep_circuit_and_exact_inverse(self):
        # The unnormalized coefficients here exceed the range of a double.
        s = State(1)
        depth = 5000
        for _ in range(depth):
            s.h(0)
            s.t(0)
        self.assertAlmostEqual(sum(s.probabilities().values()), 1.0)
        self.assertAlmostEqual(math.hypot(*s.bloch(0)), 1.0)
        for _ in range(depth):
            for _ in range(7):  # T†
                s.t(0)
            s.h(0)
        self.assertEqual(s.probabilities(), {"0": 1.0})

    def test_decomposed_swaps_restore_product_structure(self):
        n = 256
        s = State(n, max_terms=4)
        for i in range(n):
            s.h(i)
            s.t(i)
            s.h(i)
        s.z(0)  # mark the first state to check that the routing moves it
        before = [s.bloch(i) for i in range(n)]
        for i in range(n - 1):
            for control, target in ((i, i + 1), (i + 1, i), (i, i + 1)):
                s.h(target)
                s.cs(control, target)
                s.cs(control, target)
                s.h(target)
        self.assertEqual(s.largest_factor, 1)
        self.assertEqual(s.term_count, 2 * n)
        for i in range(n):
            for a, b in zip(s.bloch(i), before[(i + 1) % n]):
                self.assertAlmostEqual(a, b)

    def test_deferred_phase_on_measurement(self):
        s = State(2, seed=1)
        s.h(0)
        s.h(1)
        s.cs(0, 1)
        self.assertEqual(s.reset(0, 0), 1)
        self.assertEqual(s.probability(0), 0.0)
        self.assertAlmostEqual(s.bloch(1)[1], 1.0)  # S|+⟩
        self.assertEqual(s.component(1), (1,))

    def test_wide_ghz_uses_two_amplitudes(self):
        n = 256
        s = State(n, max_terms=2)
        s.h(0)
        for i in range(1, n):
            s.h(i)
            s.cz(i - 1, i)
            s.h(i)
        self.assertEqual(s.largest_factor, n)
        self.assertEqual(s.term_count, 2)
        for bit in "01":
            self.assertAlmostEqual(s.probabilities(limit=2)[bit * n], 0.5)
        outcome = s.measure(34)
        self.assertEqual(s.probabilities(), {str(outcome) * n: 1.0})
        self.assertEqual(s.largest_factor, 1)
        self.assertEqual(s.term_count, n)

    def test_full_support_graph_and_untouched_basis(self):
        n = 4096
        s = State(1_000_000, max_terms=2)
        for i in range(n):
            s.h(i)
            s.t(i)
            if i:
                s.cz(i - 1, i)
        self.assertEqual(s.term_count, s.n + n)
        self.assertEqual(s.largest_factor, 1)
        self.assertEqual(s.component(n - 1), tuple(range(n)))
        self.assertAlmostEqual(s.probability(0), 0.5)
        self.assertAlmostEqual(s.bloch(1)[0], 0.0)
        with self.assertRaises(StateLimitError):
            s.probabilities()
        with self.assertRaises(StateLimitError):
            s.h(2)
        for i in range(1, n):
            s.cz(i - 1, i)
        self.assertEqual(s.component(0), (0,))
        self.assertAlmostEqual(s.bloch(0)[0], 1 / math.sqrt(2))

    def test_over_budget_h_is_atomic(self):
        s = State(2, max_terms=3)
        s.h(0)
        s.h(1)
        s.t(1)
        s.cs(0, 1)
        before = s.bloch(1)
        with self.assertRaises(StateLimitError):
            s.h(1)  # passes the lower bound, exceeds budget after interference
        self.assertEqual(before, s.bloch(1))
        self.assertEqual(s.component(1), (0, 1))
        self.assertEqual(s.peak_terms, 4)
        with self.assertRaises(StateLimitError):
            s.probabilities(limit=3)

    def test_invalid_arguments(self):
        s = State(2)
        for i in (-1, 2):
            with self.assertRaises(IndexError):
                s.swap(0, i)
        with self.assertRaises(ValueError):
            s.cz(0, 0)
        with self.assertRaises(ValueError):
            s.reset(0, 2)
        with self.assertRaises(ValueError):
            State(2, max_terms=0)


if __name__ == "__main__":
    unittest.main()
