"""Compare the H-capable scorer with physical projections on all inputs."""

import unittest
from cmath import exp, pi
from importlib.util import find_spec
from itertools import product
from math import sin, sqrt
from random import Random
from types import SimpleNamespace

HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_evolution import Evolution
    from php.walk_lake_program import CX04, H4, ROUTES

ZERO = (0, 0)


def _matrix(gate):
    if gate == H4:
        return np.kron(np.array([[1, 1], [1, -1]]) / sqrt(2), np.eye(16))
    kind, a, b = gate
    out = np.zeros((32, 32))
    for x in range(32):
        if kind == "CX":
            y = x ^ ((x >> a & 1) << b)
        else:
            y = x ^ ((((x >> a) ^ (x >> b)) & 1) * ((1 << a) | (1 << b)))
        out[y, x] = 1
    return out


def _pauli(p):
    out = np.ones((1, 1))
    for k in range(5):
        m = np.diag([1, -1 if p >> (5 + k) & 1 else 1])
        if p >> k & 1:
            m = m[::-1]
        out = np.kron(m, out)
    return out


def _resource(angle, x=0, z=0):
    a = (1, (-1) ** z * exp(1j * angle))
    return SimpleNamespace(x=x, z=z, amplitudes=a[::-1] if x else a)


@unittest.skipUnless(HAVE, "walking dependencies")
class HadamardEvolutionTests(unittest.TestCase):
    def test_known_x_from_inverse(self):
        # T dagger (coin zero) leaves a known Z4. H turns this into X4
        # before a second injection, which may itself be inverted.
        for inverse, coin in product(range(2), repeat=2):
            sim = Evolution()
            resource = _resource(pi / 4)
            sim.dock(resource, 0, 1, True, ZERO, ZERO, ZERO)
            sim.route(CX04, ZERO)
            self.assertEqual(sim.known, 1 << 9)
            sim.route(H4, ZERO)
            self.assertEqual(sim.known, 1 << 4)
            self.assertIsNone(sim.rows)
            self.assertIsNone(sim.powers)
            j = coin ^ inverse
            sim.dock(resource, coin, j, inverse, ZERO, ZERO, ZERO)
            sim.route(CX04, ZERO)
            self.assertEqual(sim.known, (1 << 4) | (j * (1 - inverse) << 9))
            self.assertAlmostEqual(sim.fidelity(), 1)

    def test_nonzero_overlap_with_x_discrepancy(self):
        # X H diag(1,e^iθ) H has trace 1−e^iθ. An output X can no
        # longer short-circuit the entanglement fidelity calculation.
        sim = Evolution()
        theta = 0.7
        sim.route(H4, ZERO)
        sim.dock(_resource(pi / 4 + theta), 0, 0, False, ZERO, ZERO, ZERO)
        sim.route(CX04, ZERO)
        sim.route(H4, (16, 0))
        self.assertEqual(sim.residual, 16)
        self.assertAlmostEqual(sim.fidelity(), sin(theta / 2) ** 2)

    def test_project_noisy_branches(self):
        rng = Random(533)
        for case in range(12):
            with self.subTest(case=case):
                self._run_branch(rng)

    def _run_branch(self, rng):
        # Apply each true packet directly on the output of the gate.
        # Keep known byproducts on the physical state until the score.
        draw = rng.getrandbits
        sim = Evolution()
        ideal = physical = np.eye(32, dtype=complex)

        def compare():
            estimate = sim.known ^ sim.frames[1]
            corrected = _pauli(estimate).T @ physical
            actual = sim.corrected_operator()
            phase = np.vdot(corrected, actual) / 32
            self.assertAlmostEqual(abs(phase), 1)
            np.testing.assert_allclose(actual, phase * corrected, atol=1e-12)
            np.testing.assert_allclose(sim.operator, ideal, atol=1e-12)
            self.assertAlmostEqual(
                sim.fidelity(), abs(np.vdot(ideal, corrected) / 32) ** 2
            )

        for step in range(5):
            # The prefix exercises promotion of an already noisy T branch.
            gates = [rng.choice(ROUTES[1:])]
            if step:
                gates.extend([H4, ("SWAP", step - 1, 4), H4])
            for gate in gates:
                packet = draw(10), draw(10)
                byproduct = (draw(1) << 4) | (draw(1) << 9) if gate == H4 else 0
                physical = _pauli(byproduct ^ packet[0]) @ _matrix(gate) @ physical
                ideal = _matrix(gate) @ ideal
                sim.route(gate, packet)
                sim.known ^= byproduct
                compare()
            # Choose raw detector and meter values first. The projection
            # below uses only the true resource, measured ZZ and physical S.
            factory_x = draw(1), draw(1)
            factory_z = draw(1), draw(1)
            port = draw(2), draw(2)
            fix = draw(11), draw(11)
            angle = rng.uniform(-pi, pi)
            state = _resource(
                angle, factory_x[0] ^ factory_x[1], factory_z[0] ^ factory_z[1]
            )
            raw, inverse = draw(1), draw(1)
            actual, estimated = [
                raw
                ^ factory_x[k]
                ^ (port[k] & 1)
                ^ (fix[k] >> 10)
                ^ ((sim.frames[k] ^ sim.known) >> 4 & 1)
                for k in range(2)
            ]
            j = estimated ^ inverse
            sim.dock(state, actual, j, inverse, factory_z, port, fix)
            amp = _resource(
                angle, factory_x[0] ^ (port[0] & 1), factory_z[0] ^ (port[0] >> 1)
            ).amplitudes
            zz = raw ^ (fix[0] >> 10)
            physical = (
                np.kron(np.diag([amp[zz], (1j**j) * amp[1 - zz]]), np.eye(16))
                @ physical
            )
            physical = _pauli(fix[0] & 1023) @ _matrix(CX04) @ physical
            phase = exp(1j * pi / 4 * (1 - 2 * inverse))
            ideal = _matrix(CX04) @ np.kron(np.diag([1, phase]), np.eye(16)) @ ideal
            compare()
