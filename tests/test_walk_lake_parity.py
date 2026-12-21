"""Independent matrix checks for autocorrection by Pauli measurements."""

import unittest
from importlib.util import find_spec
from itertools import product
from math import sqrt
from random import Random

HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_evolution import Evolution
    from php.walk_lake_parity import parity, project, sample_prefix, sample_suffix

    I = np.eye(2)
    X = I[::-1]
    Z = np.diag([1, -1])
    Y = 1j * X @ Z
    H = np.array([[1, 1], [1, -1]]) / sqrt(2)
    HELPER = np.array([1, 1j]) / sqrt(2)
    T = np.diag([1, np.exp(1j * np.pi / 4)])
    MAGIC = T @ H[0]

ZERO = (0, 0)


def kron(*terms):
    result = terms[0]
    for term in terms[1:]:
        result = np.kron(result, term)
    return result


def projector(p, outcome):
    return (np.eye(len(p)) + (-1) ** outcome * p) / 2


def native(e, f, j, b, r, c, d):
    """Open D2,D3,D4 inputs. Helper is the most significant qubit."""
    op = kron(HELPER[:, None], np.eye(8))
    op = projector(kron(I, I, Z, Z), e) @ op
    op = projector(kron(I, Z, Z, I), f) @ op
    op = projector(kron(X, X, I, I), b) @ op
    op = kron(I[d] if j else H[d], I[c], H[r], I) @ op
    result = np.zeros((32, 32), complex)
    result[:8] = kron(op, np.eye(4))
    return result


def pauli(frame):
    return kron(
        *[
            (X if frame & (1 << i) else I) @ (Z if frame & (32 << i) else I)
            for i in reversed(range(5))
        ]
    )


@unittest.skipUnless(HAVE, "walking dependencies")
class ParityTests(unittest.TestCase):
    def compare(self, actual, expected):
        # One common phase only. Norms carry the measurement probabilities.
        overlap = np.vdot(expected, actual)
        self.assertGreater(abs(overlap), 1e-12)
        np.testing.assert_allclose(
            actual, expected * (overlap / abs(overlap)), rtol=0, atol=1e-12
        )

    def test_two_zz_identity(self):
        # The user's two horizontal joins with a genuine Y measurement.
        for a, b, c, d, inv in product(range(2), repeat=5):
            op = kron(I, MAGIC[:, None], HELPER[:, None])
            op = projector(kron(Z, Z, I), a) @ op
            op = projector(kron(I, Z, Z), b) @ op
            before_y = op
            if a ^ b ^ inv:
                op = kron(I, I, Y) @ op
            y_bra = np.array([1, -1j * (-1) ** d]) / sqrt(2)
            op = kron(I, H[c], H[d] if a ^ inv else y_bra) @ op
            if c ^ d:
                op = Z @ op
            self.compare(op, (T.conj() if inv else T) / 4)
            # A virtual Y anticommutes only with the X choice. Keep d
            # as the actual physical (unflipped) outcome in this version.
            measure = H[d] if a ^ inv else y_bra
            virtual = kron(I, H[c], measure) @ before_y
            if c ^ d ^ ((a ^ inv) & (a ^ b ^ inv)):
                virtual = Z @ virtual
            self.compare(virtual, (T.conj() if inv else T) / 4)

    def test_relay_then_adaptive_x_or_y_without_helper(self):
        """D2 data, D3 plus, D4 magic. All branch signs and incoming frames."""
        prep = kron(I, H[0, :, None], MAGIC[:, None])
        branches = {}
        for e, f, j, r, d in product(range(2), repeat=5):
            zz23 = projector(kron(Z, Z, I), e)
            zz34 = projector(kron(I, Z, Z), f)
            y_bra = np.array([1, -1j * (-1) ** d]) / sqrt(2)
            read = kron(I, H[r], y_bra if j else H[d])
            branches[e, f, j, r, d] = read @ zz34 @ zz23
        for x2, x3, x4, z2, z3, z4 in product(range(2), repeat=6):
            state = kron(X if x2 else I, X if x3 else I, X if x4 else I)
            state = state @ kron(Z if z2 else I, Z if z3 else I, Z if z4 else I) @ prep
            for e, f, r, d, inv in product(range(2), repeat=5):
                # Raw ZZ signs. The X on the relay cancels from the XOR.
                j = e ^ f ^ x2 ^ x4 ^ inv
                z = z2 ^ z3 ^ z4 ^ (j & x4) ^ r ^ d
                op = branches[e, f, j, r, d] @ state
                op = (X if x2 else I) @ (Z if z else I) @ op
                self.compare(op, (T.conj() if inv else T) / 4)

    def test_all_native_branches_and_spectators(self):
        for e, f, b, r, c, d, inv in product(range(2), repeat=7):
            j = e ^ f ^ inv
            q = parity(b, r, c, d, j)
            ev = Evolution()
            ev.project(3, "Z", 0, "X", ZERO)
            ev.project(4, "Z", 0, "T", ZERO)
            initial = ev.operator
            project(ev, e, f, j, b, r, c, d, ZERO, q)
            self.compare(ev.operator, native(e, f, j, b, r, c, d) @ initial)
            ev.conditional_pauli(2, "Z", q, ZERO)
            target = np.zeros((32, 32), complex)
            target[:8, :8] = kron(T.conj() if inv else T, np.eye(4)) / 8
            self.compare(ev.corrected_operator(), target)
            self.assertAlmostEqual(ev.branch_probability(0), 1 / 64)

    def test_arbitrary_input_and_sign_transport(self):
        # Compare with a physical projection, including the Pauli frame
        # applied *before* the first measurement. Both bases are checked on
        # every branch, including a wrong selector and a local XX sign flip.
        rng = Random(117)
        for e, f, j, b, r, c, d in product(range(2), repeat=7):
            ev = Evolution()
            ev.known = rng.randrange(1024)
            ev.frames[:] = [rng.randrange(1024), rng.randrange(1024)]
            frame = ev.known ^ ev.frames[0]

            def x(i, frame=frame):
                return (frame >> i) & 1

            def z(i, frame=frame):
                return (frame >> (5 + i)) & 1

            h, k = e ^ x(2) ^ x(3), f ^ x(3) ^ x(4)
            u, v, w = b ^ z(4), r ^ z(3), c ^ x(4)
            physical = native(h, k, j, u, v, w, d) @ pauli(frame)
            # A flipped report contributes to both the recorded parity
            # and the truth packet. Only output errors act on the new wires.
            flip = rng.randrange(2)
            error = rng.randrange(1024)
            raw_q = parity(u ^ flip, v, w, d, j)
            packet = error ^ (flip << 7) ^ 1024, rng.randrange(2048)
            project(ev, e, f, j, b, r, c, d, packet, raw_q)
            self.compare(
                pauli(ev.known ^ ev.frames[0]) @ ev._realized(), pauli(error) @ physical
            )
            self.compare(
                ev.corrected_operator(),
                pauli(ev.known ^ ev.frames[1]).T @ pauli(error) @ physical,
            )
            self.assertFalse(ev.known & (24 | (24 << 5)))
            self.assertEqual(
                ev.frames[1] & (24 | (24 << 5)), packet[1] & (24 | (24 << 5))
            )

    def test_sampling_uses_realized_operator(self):
        # A biased entangled input, distinct from the ideal column, with
        # an arbitrary inherited probability factor. Inspect the exact law.
        ev = Evolution()
        ev._promote()
        ev._actual[:, 0] = np.arange(32) * (1 + 2j) / 1000
        ev.known = 1023
        ev.frames[:] = [112, 789]
        expected = {}
        total = ev.branch_probability(0)
        for i, v in enumerate(ev._actual[:, 0]):
            key = ((i >> 2) ^ (i >> 3)) & 1, ((i >> 3) ^ (i >> 4)) & 1
            expected[key] = expected.get(key, 0) + abs(v) ** 2 / total

        class Draw(Random):
            def choices(self, pairs, weights, k):
                self.law = dict(
                    zip(pairs, np.array(weights) / sum(weights), strict=True)
                )
                return [(0, 1)]

        draw = Draw(1)
        self.assertEqual(sample_prefix(ev, 0, draw), (0, 1))
        for (e, f), p in expected.items():
            self.assertAlmostEqual(p, draw.law[e, f])
            for j in (0, 1):
                vals = sample_suffix(ev, 0, draw, e, f, j)
                self.assertEqual(len(vals), 4)
                for suffix in product(range(2), repeat=4):
                    state = native(e, f, j, *suffix) @ ev._actual[:, 0]
                    self.assertAlmostEqual(
                        float(np.vdot(state, state).real), total * p / 16
                    )
        with self.assertRaisesRegex(ValueError, "impossible"):
            sample_suffix(Evolution(), 0, draw, 0, 1, 1)
