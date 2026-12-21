"""Frame comparison at decision points and physical handoffs."""

import unittest
from importlib.util import find_spec

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np

    from php.walk_blind import _signs
    from php.walk_dual_cutcheck import branch_orbits, controls, corrected_phase, seam
    from php.walk_dual_rtl import _keys
    from php.walk_factory import Controller, Phases
    from php.walk_lap import name
    from php.walk_logical import LogicalBatch
    from php.walk_program import sequence


@unittest.skipUnless(HAVE, "requires walk extras")
class CutTests(unittest.TestCase):
    def test_physical_boundaries(self):
        joins = [seam(3, a, b) for a, b in _keys() if b]
        self.assertEqual(len(joins), 17)
        self.assertEqual(sum(r["trials"] for r in joins), 1917)
        self.assertEqual(sum(r["unexplained"] for r in joins), 0)
        self.assertEqual(sum(r["free_initial_X"] for r in joins), 30)
        self.assertEqual(sum(r["cancelled_S_sign"] for r in joins), 6)

    def test_gauge_controls(self):
        report = controls()
        self.assertEqual(report["free_X"]["wrong_s_histogram"], {0: 1, 7: 15, 8: 15, 15: 1})
        self.assertEqual(report["free_X"]["all_fifteen_wrong_mask"], [31])
        self.assertEqual(report["free_X"]["equal_state_checkpoints"], 30)
        self.assertEqual(report["late_Z"]["fidelity"], 0)

    def test_branch_orbits_against_signed_physical_states(self):
        # Independently apply gates on physical slots, including arbitrary
        # sign packets, S decisions and signed T seeds. Compute complex
        # overlaps with and without S on D4 in this basis.
        expected = branch_orbits()
        self.assertEqual([r["relating_paulis"] for r in expected], [16, 8, 4, 2, 1] + [0] * 10)
        self.assertEqual([r["max_squared_overlap"] for r in expected], [1] * 5 + [0.5] * 10)
        rng = np.random.default_rng(42)
        j = np.arange(32)
        walsh = np.array([[(-1) ** ((x & z).bit_count()) for x in range(32)] for z in range(32)])
        counter = 0
        physical = Phases()
        for req in sequence():
            if req.name == "CHECK":
                break
            op = ("S" if rng.integers(2) else "DUMP") if req.name == "FIX" else req.name
            key = (op, req.source, req.wait_for)
            packet = rng.integers(2, size=14).tolist()
            power = (2 if op == "S" else 1) + 4 * int(rng.integers(2))
            physical.act(op, _signs(key, packet), power)
            if op == "T":
                psi = np.exp(1j * np.pi / 4 * np.array(physical.e))
                alt = psi * np.where(j < 16, 1, 1j)
                overlaps = np.abs((psi[j[:, None] ^ j] * alt.conj()) @ walsh / 32) ** 2
                self.assertEqual(
                    np.count_nonzero(np.isclose(overlaps, 1)), expected[counter]["relating_paulis"]
                )
                self.assertAlmostEqual(overlaps.max(), expected[counter]["max_squared_overlap"])
                counter += 1
        self.assertEqual(counter, 15)

    def test_state_against_scalar_phases(self):
        # Scalar oracle acts directly on the amplitude vector, without
        # keeping the X and Z masks of the simulated physical state.
        rng = np.random.default_rng(71)
        state = LogicalBatch(1)
        controller = Controller()
        true = Phases()
        current_y = None
        for req in sequence():
            if req.name == "CHECK":
                break
            op = controller.choose(req.name)
            key = (op, req.source, req.wait_for)
            p, q = rng.integers(2, size=(2, 1, 14), dtype=np.uint8)
            if req.source:
                current_y = int(p[0, 13])
            true.act(op, _signs(key, p[0].tolist()), 2 + 4 * current_y if op == "S" else 1)
            controller.latch(op, _signs(key, q[0].tolist()))
            state.apply(name(req.name, req.source, req.wait_for), p, q)
            corrected = Phases()
            corrected.e = true.e.copy()
            corrected.pauli(controller.x, controller.z)
            for j in range(16, 32):
                if controller.need_s:
                    corrected.e[j] = (corrected.e[j] + 2) % 8
            np.testing.assert_array_equal(
                corrected_phase(state)[0], (np.array(corrected.e) - corrected.e[0]) % 8
            )
