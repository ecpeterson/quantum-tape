"""Compare the continuous scorer with direct projections on all 32 inputs."""

import unittest
from cmath import exp, pi
from importlib.util import find_spec
from math import cos, sqrt
from random import Random
from types import SimpleNamespace

from php.walk_lake_program import CX04, ROUTES

HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_evolution import Evolution


def _gate(gate, y):
    if gate is None:
        return y
    kind, a, b = gate
    if kind == "CX":
        return y ^ (((y >> a) & 1) << b)
    if ((y >> a) ^ (y >> b)) & 1:
        return y ^ (1 << a) ^ (1 << b)
    return y


def _resource(angle, x, z):
    amplitudes = (1 / sqrt(2), (-1) ** z * exp(1j * angle) / sqrt(2))
    return SimpleNamespace(x=x, z=z, amplitudes=amplitudes[::-1] if x else amplitudes)


@unittest.skipUnless(HAVE, "walking dependencies")
class EvolutionTests(unittest.TestCase):
    def test_factory_equatorial_symmetry(self):
        from php.walk_factory_theory import MASKS, Signature, accept_amplitudes

        # Complementing all five bits toggles every rotation parity.
        self.assertTrue(all(m.bit_count() % 2 for m in MASKS))
        rng = Random(10)
        for _ in range(256):
            sig = Signature(rng.getrandbits(15), rng.getrandbits(5), 0)
            branches = rng.getrandbits(15)
            a, b = accept_amplitudes(sig, branches)
            signed = (
                2 * (branches & sig.selector).bit_count() - sig.selector.bit_count()
            )
            self.assertEqual(
                b, ((-1) ** sig.z.bit_count()) * (1j ** (signed % 4)) * a.conjugate()
            )
        with self.assertRaises(ValueError):
            state = SimpleNamespace(amplitudes=(1, 0), x=0, z=0)
            Evolution().dock(state, 0, 0, False, (0, 0), (0, 0), (0, 0))

    def test_coherent_cancellation(self):
        # Equal phase errors cancel when the second projection exchanges
        # the two resource amplitudes. Multiplying local scores would fail.
        sim = Evolution()
        zero = (0, 0)
        state = _resource(pi / 4 + 0.7, 0, 0)
        sim.dock(state, 0, 0, False, zero, zero, zero)
        sim.route(CX04, zero)
        self.assertAlmostEqual(sim.fidelity(), cos(0.7 / 2) ** 2)
        sim.dock(state, 1, 0, True, zero, zero, zero)
        sim.route(CX04, zero)
        self.assertAlmostEqual(sim.fidelity(), 1)

    def test_direct_projection(self):
        rng = Random(127)
        for depth in (1, 2, 7):
            for clear_x in (False, True):
                for case in range(8):
                    with self.subTest(depth=depth, clear_x=clear_x, case=case):
                        self._project(rng, depth, clear_x)

    def _project(self, rng, depth, clear_x):
        sim = Evolution()
        draw = rng.getrandbits
        ideal = list(range(32))
        noisy = ideal.copy()
        amplitude = [1 + 0j] * 32
        powers = [0] * 32
        known = [0] * 32

        def apply(gate, packet):
            # Apply X^x Z^z directly to the current basis states. There
            # is no propagation of frames in this reference calculation.
            error = (packet[0] ^ packet[1]) & 1023
            for x in range(32):
                ideal[x] = _gate(gate, ideal[x])
                y = _gate(gate, noisy[x])
                amplitude[x] *= (-1) ** (y & (error >> 5)).bit_count()
                noisy[x] = y ^ (error & 31)

        for _ in range(depth):
            for gate in (None, rng.choice(ROUTES[1:]), rng.choice(ROUTES[1:])):
                packet = draw(10), draw(10)
                sim.route(gate, packet)
                apply(gate, packet)
            factory = draw(1), draw(1)
            port = draw(2), draw(2)
            fix = draw(11), draw(11)
            r = _resource(rng.uniform(-pi, pi), draw(1), factory[0] ^ factory[1])
            actual, inverse = draw(1), draw(1)
            bell = port[0] ^ port[1]
            # For input zero the noisy label gives the accumulated X error.
            zz = actual ^ (noisy[0] >> 4) ^ r.x ^ (bell & 1)
            j = zz ^ ((fix[0] ^ fix[1]) >> 10) ^ inverse
            sim.dock(r, actual, j, inverse, factory, port, fix)
            for x in range(32):
                b = noisy[x] >> 4
                # The ZZ projector selects this pre-Bell component. Its
                # amplitude already includes the complete factory Pauli.
                k = zz ^ b ^ (bell & 1)
                amplitude[x] *= r.amplitudes[k] * (-1) ** ((bell >> 1) * k)
                amplitude[x] *= (1j ** (j * b)) * (-1) ** (inverse * j * b)
                powers[x] += (1 - 2 * inverse) * (ideal[x] >> 4)
                known[x] ^= inverse * j * (ideal[x] >> 4)
            apply(CX04, fix)

        # Exercise branches with and without a final X discrepancy.
        packet = 0, noisy[0] ^ (0 if clear_x else 1)
        sim.route(None, packet)
        apply(None, packet)
        overlap = [0j] * 32
        for x in range(32):
            y = sum(((m & x).bit_count() & 1) << i for i, m in enumerate(sim.rows))
            self.assertEqual(y, ideal[x])
            self.assertEqual(y ^ (sim.residual & 31), noisy[x])
            self.assertEqual((y & (sim.known >> 5)).bit_count() & 1, known[x])
            self.assertEqual(sim.powers[x], powers[x] % 8)
            sign = (-1) ** (y & (sim.residual >> 5)).bit_count()
            self.assertAlmostEqual(
                sim.amplitudes[x] * sign, amplitude[x] / amplitude[0]
            )
            if ideal[x] == noisy[x]:
                overlap[ideal[x]] = amplitude[x] * exp(-1j * pi * powers[x] / 4)

        # Scan all terminal Z signs so that even short noisy sequences
        # include nonzero overlaps. Undo each sign before the next test.
        norm = sum(abs(a) ** 2 for a in amplitude)
        total = 0
        for z in range(32):
            trace = sum(v * (-1) ** (z & y).bit_count() for y, v in enumerate(overlap))
            sim.route(None, (0, z << 5))
            fidelity = sim.fidelity()
            self.assertAlmostEqual(fidelity, abs(trace) ** 2 / (32 * norm), places=12)
            total += fidelity
            sim.route(None, (0, z << 5))
        self.assertAlmostEqual(total, float(clear_x))
