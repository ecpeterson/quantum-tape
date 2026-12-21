"""Independent physical and logical checks of the three-source H on D4."""

import unittest
from importlib.util import find_spec
from itertools import product

HAVE = all(find_spec(k) for k in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_machine import (
        H4,
        carry_gate,
        columns,
        hadamard_byproduct,
        inputs,
        outputs,
        packet,
        steps,
    )


@unittest.skipUnless(HAVE, "walking dependencies")
class HadamardTests(unittest.TestCase):
    def test_surgery_and_meter_columns(self):
        data = tuple(f"D{i}" for i in range(5))
        self.assertEqual(inputs(H4), data)
        self.assertEqual(outputs(H4), data)
        for name in ("EMPTY", "HOLD"):
            self.assertEqual(steps(name), [])
            self.assertEqual(inputs(name), outputs(name))
            self.assertTrue(set(inputs(name)).isdisjoint(data + ("V4", "D5")))
        self.assertEqual(inputs("EMPTY"), ())
        self.assertEqual(columns("EMPTY"), ((), {}, {}))
        self.assertEqual(columns(H4)[0], (16, 16, 528, 528, 512, 512))
        zz = [
            [("prep", "Y", "D5")],
            [("join", "Z", "D4", "D5")],
            [("read", "X", "D5")],
        ]
        xx = [
            [("prep", "Y", "V4")],
            [("join", "X", "D4", "V4")],
            [("read", "Z", "V4")],
        ]
        self.assertEqual(steps(H4), zz + xx + zz)
        for malformed in (("H", 4, 4.0), ("H", 0, 0), ("H", 3, 4)):
            with self.assertRaises(ValueError):
                columns(malformed)
        for ms in ([0] * 5, [1] * 7, [0] * 5 + [2]):
            with self.assertRaises(ValueError):
                hadamard_byproduct(ms)

    def test_incoming_frames(self):
        # Commute a Pauli through the three products and the final cut.
        for frame in range(1024):
            x = {q: frame >> i & 1 for i, q in enumerate(inputs(H4))}
            z = {q: frame >> (5 + i) & 1 for i, q in enumerate(inputs(H4))}
            a, b = x["D4"], z["D4"]
            out = packet(H4, (a, 0, b, 0, a, 0), x, z)
            self.assertEqual(out, (frame & ~528) | (b << 4) | (a << 9))
            self.assertEqual(carry_gate(H4, frame), out)

    def test_all_kraus_branches(self):
        # Evaluate the actual two-qubit projectors independently of Stim
        # and of the classical flow masks. Matrix equality up to phase
        # checks arbitrary inputs, including entanglement with spectators.
        eye = np.eye(2)
        x = np.array([[0, 1], [1, 0]])
        z = np.diag([1, -1])
        h = (x + z) / np.sqrt(2)
        pauli = {
            16 * a + 512 * b: (x if a else eye) @ (z if b else eye)
            for a, b in product(range(2), repeat=2)
        }

        def leg(axis, m, n, y_minus):
            p = x if axis == "X" else z
            seed = np.array([1, (-1) ** y_minus * 1j]) / np.sqrt(2)
            bra = eye[n] if axis == "X" else h[n]
            projector = (np.eye(4) + (-1) ** m * np.kron(p, p)) / 2
            return np.kron(eye, bra) @ projector @ np.kron(eye, seed[:, None])

        legs = {
            (axis, m, n, y): leg(axis, m, n, y)
            for axis in "XZ"
            for m, n, y in product(range(2), repeat=3)
        }
        for ms in product(range(2), repeat=6):
            branch = hadamard_byproduct(ms)
            for a, b, c in product(range(2), repeat=3):
                # A Y- is a Z fault on the launched ancilla. Move each
                # such Z through the corresponding measurement pair.
                errors = packet(H4, (0, a, b, 0, 0, c), {}, {})
                k = (
                    legs["Z", ms[4], ms[5], c]
                    @ legs["X", ms[2], ms[3], b]
                    @ legs["Z", ms[0], ms[1], a]
                )
                for frame, operator in pauli.items():
                    target = pauli[branch ^ errors ^ carry_gate(H4, frame)] @ h
                    relative = target.conj().T @ k @ operator
                    phase = relative[0, 0]
                    self.assertAlmostEqual(abs(phase) ** 2, 1 / 64)
                    self.assertLess(np.max(np.abs(relative - phase * eye)), 1e-12)

    def test_stationary_source_clearance(self):
        from php.walk_circuit import data_sites, step
        from php.walk_lake_patient import Calendar
        from php.walk_source import source

        # Use each actual alignment tick. A parked launch occupies the
        # final pitch of its runway as all other data slots keep moving.
        # Check the entire support, including the stationary memory suffix.
        for d in range(7, 18, 2):
            pitch = 2 * d + 2
            ring = 7 * pitch
            slot = Calendar.scaled(d).slot
            memory = [data_sites(d, k) | step(d, k).reset.keys() for k in range(2)]
            support = source(d).footprint
            self.assertTrue(
                (data_sites(d) | step(d, stationary=True).reset.keys()) <= support
            )
            for k, layer in enumerate(steps(H4)):
                if layer[0][0] != "prep":
                    continue
                q = layer[0][2]
                row = "FWDV".index(q[0])
                end = (2 * k + 1) * slot
                self.assertEqual(end % 2, 0)
                site = ((end + int(q[1]) * pitch) % ring, row * pitch)
                parked = {((site[0] + x) % ring, site[1] + y) for x, y in support}
                for t in range(end - pitch, end):
                    for moving in inputs("HOLD") + inputs(H4):
                        origin = t - t % 2 + int(moving[1]) * pitch
                        top = "FWDV".index(moving[0]) * pitch
                        active = {
                            ((origin + x) % ring, top + y) for x, y in memory[t % 2]
                        }
                        self.assertTrue(parked.isdisjoint(active), (d, q, t, moving))
