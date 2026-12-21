"""Coherent logical cross-check independent of the physical Stim tableaus.

Build Kraus matrices by contracting the named parity projectors, preparations,
and readout bras. Check every outcome string, including its probability.
"""
from importlib.util import find_spec
from itertools import product
from random import Random
import unittest

HAVE = find_spec("numpy") and find_spec("stim")
if HAVE:
    import numpy as np
    from php.walk_distill import outcome
    from php.walk_factory import Controller, Phases
    from php.walk_program import DATA, PAIRS, sequence, tour
    from php.walk_tile import A, B, _correction, _windows

    X = np.array([[0, 1], [1, 0]])
    Z = np.diag([1, -1])
    OMEGA = np.exp(1j*np.pi/4)


def _pauli(x, z):
    return np.linalg.matrix_power(X, x) @ np.linalg.matrix_power(Z, z)


def _ket(basis, sign=0):
    if basis == 'Z':
        return np.eye(2)[sign]
    return np.array([1, (-1)**sign])/np.sqrt(2)


def _matrix(kind, results):
    """Each column is one input vector. Axis order is A, B, then auxiliaries."""
    live = [A, B]
    state = np.eye(4).reshape(2, 2, 4)
    for pairs, prep, read in _windows(kind):
        for wire, basis in prep.items():
            live.insert(0, wire)
            state = np.tensordot(_ket(basis), state, axes=0)
        for u, v, key in pairs:
            # Vertical seams measure XX, horizontal seams ZZ.
            axes = live.index(u), live.index(v)
            if v-u == 2:
                transformed = np.flip(state, axis=axes)
            else:
                i, j = (np.indices(state.shape)[a] for a in axes)
                transformed = state * (-1)**(i+j)
            state = (state + (-1)**results[key]*transformed)/2
        for wire, (basis, key) in read.items():
            axis = live.index(wire)
            live.pop(axis)
            state = np.tensordot(_ket(basis, results[key]), state, axes=(0, axis))
    return state.transpose(live.index(A), live.index(B), 2).reshape(4, 4)


def _apply(state, matrix, *axes):
    # Leftmost tensor axis is slot 0. _matrix() uses this convention too.
    leading = list(range(len(axes)))
    block = np.moveaxis(state, axes, leading)
    out = matrix @ block.reshape(len(matrix), -1)
    return np.moveaxis(out.reshape(block.shape), leading, axes)


def _byproducts(kind, outcomes):
    terms = _correction(kind, {k: {0} if b else set() for k, b in outcomes.items()})
    return {key: int(bool(v)) for key, v in terms.items()}


def _inject(resource, bits):
    """Project ZZ, then read the resource in X and apply the walking X bit."""
    prep = np.kron(np.eye(2), np.array([[1], [OMEGA**resource]])/np.sqrt(2))
    proj = (np.eye(4) + (-1)**bits["a"] * np.kron(Z, Z))/2
    bra = np.kron(np.eye(2), _ket("X", bits["b"]))
    return _pauli(bits["x"], 0) @ bra @ proj @ prep


@unittest.skipUnless(HAVE, "optional walk packages")
class KrausTests(unittest.TestCase):
    def test_all_pair_matrices(self):
        # Compare the entire 4-by-4 map, hence also its action on
        # entangled inputs. Uniform probabilities permit shadow sampling.
        permutations = {"CX": [0, 1, 3, 2], "XC": [0, 3, 2, 1], "SWAP": [0, 2, 1, 3]}
        for kind, perm in permutations.items():
            count = 8 if kind == "SWAP" else 5
            for branch in product(range(2), repeat=count):
                m = dict(zip("abcdefgh", branch))
                correction = _byproducts(kind, m)
                xa, xb = (_pauli(correction[i, "X"], correction[i, "Z"]) for i in (A, B))
                expected = np.kron(xa, xb) @ np.eye(4)[perm]
                actual = _matrix(kind, m)
                overlap = np.vdot(expected, actual)/4
                self.assertAlmostEqual(abs(overlap)**2, 2.0**-count)
                np.testing.assert_allclose(actual, overlap*expected, atol=1e-12)

    def test_shadow_branch_probabilities(self):
        # Replacement of T and ZT by |+> cannot change either classical
        # outcome probability, even with data entangled across wires.
        # Fix the transport sign x and sum over a,b only.
        for resource, a, b, x in product((0, 1, 5, 2, 6), (0, 1), (0, 1), (0, 1)):
            k = _inject(resource, dict(a=a, b=b, x=x))
            np.testing.assert_allclose(k.conj().T @ k, np.eye(2)/4, atol=1e-12)

    def test_coherent_tour(self):
        masks = tour()
        triple = sum(1 << masks.index(k) for k in (14, 21, 26))
        for seed, faults, slack in ((2, 0, 0), (17, 1, 1), (33, triple, 2)):
            rng = Random(seed)
            controller, phases = Controller(), Phases()
            state = np.ones((2,)*5, dtype=complex)/np.sqrt(32)
            n = 0
            for request in sequence(slack=slack):
                op = controller.choose(request.name)
                bits = {}
                if op == "REJECT":
                    controller.latch(op, bits)
                    break
                if request.source:
                    bits["source"] = rng.randrange(2)
                resource = 0
                if op in PAIRS:
                    kind, i = op[:-1], int(op[-1])
                    m = {k: rng.randrange(2) for k in "abcdefgh"}
                    state = _apply(state, _matrix(kind, m), i, i+1)
                    for (j, axis), bit in _byproducts(kind, m).items():
                        bits[axis+"AB"[j]] = bit
                if op in ("T", "S"):
                    if op == "T":
                        resource = 1 + 4*((faults >> n) & 1)
                        n += 1
                    else:
                        resource = 2 + 4*controller.y
                    bits.update({k: rng.randrange(2) for k in "abx"})
                    state = _apply(state, _inject(resource, bits), 4)
                state /= np.linalg.norm(state)
                for i in DATA if controller.checks is None else [0]:
                    x, z = rng.randrange(2), rng.randrange(2)
                    bits[f"x{i}"], bits[f"z{i}"] = x, z
                    state = _apply(state, _pauli(x, z), i)
                phases.act(op, bits, resource)
                # Slot 0 is the least significant index of the phase model.
                exact = state.ravel(order="F")
                np.testing.assert_allclose(exact / exact[0],
                                           OMEGA**(np.array(phases.e)-phases.e[0]), atol=1e-11)
                if op == "CHECK":
                    for i in range(1, 5):
                        val = np.vdot(state, _apply(state, X, i)).real
                        self.assertAlmostEqual(abs(val), 1)
                        bits[f"readX{i}"] = int(val < 0)
                controller.latch(op, bits)
            syndrome, wrong = outcome(faults, masks)
            self.assertEqual(controller.checks, syndrome)
            self.assertEqual(n, 15)
            self.assertEqual(op, "REJECT" if syndrome else "ACCEPT")
            if not syndrome:
                out = _apply(state, _pauli(controller.x, controller.z), 0)[:, 0, 0, 0, 0]
                self.assertAlmostEqual(out[1]/out[0], (-1)**wrong * OMEGA)
