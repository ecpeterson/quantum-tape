"""Independent checks of the reference and data correlations."""

from importlib.util import find_spec
from itertools import product
from math import sqrt
import unittest

from php.walk_teleport_logical import T_STATE, audit, score, score_identity


class TeleportLogicalTests(unittest.TestCase):
    def test_no_injection(self):
        self.assertEqual(score_identity(), dict(zz=1, xx=1, xy=0, yx=0, yy=-1, fidelity=1))
        for xr, zr, xd, zd in product((0, 1), repeat=4):
            actual = score_identity(xr, zr, xd, zd)
            self.assertEqual(actual["fidelity"], int((xr, zr) == (xd, zd)))

    def test_direction_and_selector(self):
        for a in (0, 1):
            ideal = score(T_STATE, a, a)
            self.assertAlmostEqual(ideal["fidelity"], 1)
            self.assertEqual(ideal["zz"], 1)
            self.assertAlmostEqual(ideal["xx"], 1 / sqrt(2))
            self.assertAlmostEqual(ideal["xy"], 1 / sqrt(2))
            # A wrong decision is T dagger or S T depending on a.
            wrong = score(T_STATE, a, 1 - a)
            self.assertAlmostEqual(wrong["fidelity"], 0.5)
            self.assertAlmostEqual(wrong["xy" if a else "xx"], -1 / sqrt(2))

        # T dagger and T agree on XX. A swapped resource is visible in XY.
        dagger = score(tuple(v.conjugate() for v in T_STATE), 0, 0)
        self.assertAlmostEqual(dagger["xx"], ideal["xx"])
        self.assertAlmostEqual(dagger["xy"], -ideal["xy"])
        self.assertAlmostEqual(dagger["fidelity"], 0.5)
        self.assertAlmostEqual(score(T_STATE, 0, 0, zd=1)["fidelity"], 0)

    def test_invalid_or_missing_resource(self):
        for r, a, j in (
            ((0, 0), 0, 0),
            ((1, float("nan")), 1, 0),
            (T_STATE, 2, 1),
            (T_STATE, 1, -1),
        ):
            with self.assertRaises(ValueError):
                score(r, a, j)
        with self.assertRaises(ValueError):
            score_identity(xr=-1)

    @unittest.skipUnless(find_spec("numpy"), "requires optional NumPy")
    def test_direct_correlations(self):
        import numpy as np

        x = np.array([[0, 1], [1, 0]])
        z = np.diag([1, -1])
        axes = {"x": x, "y": 1j * x @ z, "z": z}

        def pauli(u, v):
            return np.linalg.matrix_power(x, u) @ np.linalg.matrix_power(z, v)

        target = np.array([1, 0, 0, (1 + 1j) / sqrt(2)]) / sqrt(2)
        for r in (T_STATE, (1, 0), (2 + 1j, 3 - 4j)):
            for a, j, xr, zr, xd, zd in product((0, 1), repeat=6):
                predicted = score(r, a, j, xr, zr, xd, zd)
                state = np.array([r[a], 0, 0, 1j**j * r[1 - a]])
                state = np.kron(pauli(xr, zr), pauli(xd, zd)) @ state
                state /= np.linalg.norm(state)
                self.assertAlmostEqual(predicted["fidelity"], abs(np.vdot(target, state)) ** 2)
                for name in ("xx", "xy", "yx", "yy", "zz"):
                    op = np.kron(axes[name[0]], axes[name[1]])
                    self.assertAlmostEqual(predicted[name], np.vdot(state, op @ state))

    @unittest.skipUnless(find_spec("numpy"), "requires optional NumPy")
    def test_all_teleportation_records(self):
        result = audit()
        self.assertEqual(
            result["transfer_branches"],
            dict(HV=16, VH=16, HHHV=256, VHHH=256, HHHHHV=4096, VHHHHH=4096),
        )
        self.assertEqual(result["round_trip_branches"], 2**16)
        self.assertEqual(result["dock_branches"], 5 * 2**14)


if __name__ == "__main__":
    unittest.main()
