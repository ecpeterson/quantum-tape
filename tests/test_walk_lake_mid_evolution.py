"""Compare projected five-wire branches to independent measurement operators."""

import unittest
from cmath import exp, pi
from importlib.util import find_spec
from itertools import product
from math import cos, sqrt
from random import Random
from types import SimpleNamespace

HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_evolution import Evolution
    from php.walk_lake_program import H4

    H = np.array([[1, 1], [1, -1]]) / sqrt(2)
    X = np.array([[0, 1], [1, 0]])
    Z = np.diag([1, -1])

ZERO = (0, 0)


def local(wire, op):
    return np.kron(np.eye(1 << (4 - wire)), np.kron(op, np.eye(1 << wire)))


def pauli(frame):
    op = np.eye(1)
    for i in range(5):
        piece = Z if frame & (32 << i) else np.eye(2)
        if frame & (1 << i):
            piece = X @ piece
        op = np.kron(piece, op)
    return op


def resource(angle, frame=0):
    # Use non-unit input amplitudes to check the normalization at TakeT.
    state = np.array([1, exp(1j * angle)])
    if frame & 2:
        state = Z @ state
    if frame & 1:
        state = X @ state
    return SimpleNamespace(amplitudes=state, x=frame & 1, z=frame >> 1)


@unittest.skipUnless(HAVE, "walking dependencies")
class MidEvolutionTests(unittest.TestCase):
    def check_phase(self, got, expected):
        # One relative phase for the whole branch preserves coherences
        # with unmeasured spectators and arbitrary external references.
        factor = np.vdot(expected, got) / np.vdot(expected, expected)
        self.assertAlmostEqual(abs(factor), 1)
        np.testing.assert_allclose(got, factor * expected, atol=1e-12)

    def test_reset_replaces_exactly_one_lifetime(self):
        rng = Random(531)
        resets = {"Z": np.eye(2)[0], "X": H[0], "Y": np.array([1, 1j]) / sqrt(2)}
        for wire, axis, bit, reset in product(range(5), "XZ", range(2), resets):
            ev = Evolution()
            ev.route(H4, ZERO)
            before = ev.operator
            ev.frames[:] = [rng.getrandbits(10) for _ in range(2)]
            ev.known = rng.getrandbits(10)
            old = ev.known ^ ev.frames[0]
            true = pauli(old) @ before
            packet = rng.getrandbits(11), rng.getrandbits(11)
            physical_bit = bit ^ (old >> (wire + 5 * (axis == "X")) & 1)
            basis = H if axis == "X" else np.eye(2)
            replacement = np.outer(resets[reset], basis[physical_bit])
            true = pauli(packet[0] & 1023) @ local(wire, replacement) @ true

            saved = [ev.known, *ev.frames]
            ev.project(wire, axis, bit, reset, packet)
            for prior, after, error in zip(
                saved, (ev.known, *ev.frames), (0, *packet), strict=True
            ):
                self.assertEqual(after, (prior & ~(33 << wire)) ^ (error & 1023))
            ideal = local(wire, np.outer(resets[reset], basis[bit])) @ before
            np.testing.assert_allclose(ev.operator, ideal, atol=1e-12)
            estimate = ev.known ^ ev.frames[1]
            self.check_phase(ev.corrected_operator(), pauli(estimate).T @ true)

    def test_conditional_pauli_is_physical_memory(self):
        for wire, axis, enabled in product(range(5), "XZ", (False, True)):
            ev = Evolution()
            ev.known = 1023
            ev.frames[:] = [573, 172]
            before = pauli(ev.known ^ ev.frames[0])
            ev.conditional_pauli(wire, axis, enabled, (139, 716))
            target = local(wire, X if axis == "X" else Z) if enabled else np.eye(32)
            np.testing.assert_allclose(ev.operator, target)
            estimate = ev.known ^ ev.frames[1]
            physical = pauli(estimate) @ ev.corrected_operator()
            self.check_phase(physical, pauli(139) @ before)

    def test_transfer_frames_and_conditional_probabilities(self):
        # A noisy phase gives a biased X read different from the ideal
        # branch. Vary both lanes, the port and the raw transfer signs.
        for factory, port, teleport in product(range(4), repeat=3):
            ev = Evolution()
            ev.known = 528
            ev.frames[0] = 528
            true, estimate = factory ^ port ^ 3, port ^ 3
            ev.project(
                4,
                "X",
                1,
                "T",
                ZERO,
                resource=resource(0.43, factory),
                resource_frames=(true, estimate),
                teleport=teleport,
            )
            self.assertAlmostEqual(ev.branch_probability(2), 0.5)
            p = (1 - cos(0.43)) / 2
            self.assertAlmostEqual(ev.projection_probability(2, 4, "X"), p)
            weights = ev.read_probabilities(2, 16)
            self.assertAlmostEqual(weights.sum(), 1)
            self.assertAlmostEqual(weights[18], 1 - p if (true ^ teleport) & 2 else p)
            expected = local(
                4, np.outer(resource(0.43, factory).amplitudes / sqrt(2), H[1])
            )
            self.check_phase(ev.corrected_operator(), expected)
            ev.project(4, "X", 1, "Z", ZERO)
            self.assertAlmostEqual(ev.branch_probability(2), p / 2)
            self.assertAlmostEqual(ev.read_probabilities(2, 0)[2], 1)

    def test_impossible_outcome_has_no_normalized_overlap(self):
        ev = Evolution()
        ev.project(4, "Z", 0, "Z", ZERO)
        ev.project(4, "Z", 1, "X", ZERO)
        self.assertEqual(ev.branch_probability(0), 0)
        with self.assertRaisesRegex(ValueError, "zero Kraus"):
            ev.fidelity()

    def test_all_autocorrection_branches(self):
        # D2 controls the T and Y targets. The T read selects the Y read
        # basis. Its result selects a virtual Z. Either read can be one.
        for t_bit, y_bit in product(range(2), repeat=2):
            ev = Evolution()
            ev.project(
                4, "Z", 0, "T", ZERO, resource=resource(pi / 4), resource_frames=ZERO
            )
            ev.project(3, "Z", 0, "Y", ZERO)
            ev.route(("CX", 2, 4), ZERO)
            ev.route(("CX", 2, 3), ZERO)
            ev.project(4, "Z", t_bit, "Z", ZERO)
            ev.project(3, "Z" if t_bit else "X", y_bit, "Z", ZERO)
            ev.conditional_pauli(2, "Z", y_bit, ZERO)
            # The scratch inputs are projected onto 00. Compare on their
            # entire eight-dimensional complement, including both spectators.
            target = np.zeros((32, 32), dtype=complex)
            target[:8, :8] = np.kron(np.diag([1, exp(1j * pi / 4)]), np.eye(4)) / 2
            self.check_phase(ev.operator, target)
            self.check_phase(ev.corrected_operator(), target)
            self.assertAlmostEqual(ev.fidelity(), 1)
            self.assertAlmostEqual(ev.branch_probability(0), 0.25)
            self.assertEqual(ev.branch_probability(16), 0)
            with self.assertRaises(ValueError):
                ev.projection_probability(16, 0, "Z")
            with self.assertRaises(ValueError):
                ev.read_probabilities(16, 0)
