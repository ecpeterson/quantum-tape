"""Two-axis physical transport in a five-lap sequence without intermediate probes."""

import unittest
from importlib.util import find_spec
from itertools import product

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np

    from php.walk_circuit import logical_sites
    from php.walk_faults import _wire
    from php.walk_gate_audit import (
        KINDS,
        ROUTE,
        gate_trial,
        stretch,
        stretch_flows,
        tile_flows,
    )
    from php.walk_lap import compile_lap
    from php.walk_program import DATA, SLOTS
    from php.walk_surgery_distance import audit


@unittest.skipUnless(HAVE, "needs walk extras")
class GateAuditTests(unittest.TestCase):
    def test_signed_all_paulis(self):
        for kind, phase in product(KINDS, range(2)):
            self.assertEqual(tile_flows(3, kind, phase), 15)
        self.assertEqual(stretch_flows(3), 15)

    def test_exchanged_control(self):
        trial = gate_trial(5, "CX", 0)
        for basis, changed in (("Z", 3), ("X", 4)):
            self.assertEqual(trial[basis]["native"]["distances"], [5, 5])
            self.assertEqual(trial[basis]["exchanged"]["distances"], [changed, changed])
            self.assertEqual(trial[basis]["protected"]["distances"], [5, 5])

    def test_clifford_stretch(self):
        d, pitch = 3, 8
        self.assertEqual(ROUTE, ("CX0", "XC1", "SWAP1", "SWAP2", "SWAP3"))
        n = sum(compile_lap(d, op).circuit.num_measurements for op in ROUTE)
        for basis in "ZX":
            c = stretch(d, basis)
            self.assertEqual(c.num_ticks, 6 * len(ROUTE) * SLOTS * pitch + 1)
            self.assertEqual(c.num_measurements, n + len(DATA) * d * d)
            self.assertEqual(c.count_determined_measurements(), c.num_detectors + 5)
            self.assertEqual([s["distance"] for s in audit(c, basis)["signs"]], [d] * 5)
            # Flip two physical logical lines right after initialization.
            # Slot 2 controls the second CNOT. The three swaps move slot 1
            # to slot 4. In the X basis the CNOT direction is reversed.
            run = c[:1]
            pauli = "X" if basis == "Z" else "Z"
            for i in (1, 2):
                sites = logical_sites(d, pauli, offset=i * pitch)
                run.append(pauli, [_wire(d, v) for v in sites])
            run += c[1:]
            meas = run.compile_sampler(seed=319).sample(12)
            hits, flips = c.compile_m2d_converter().convert(
                measurements=meas, separate_observables=True
            )
            self.assertFalse(hits.any())
            expected = [0, 1, 0, 0, 0] if basis == "Z" else [1, 0, 0, 0, 1]
            self.assertTrue(np.all(flips == expected))

    def test_only_pair_gates(self):
        for ops in (("CX0", "T"), (), ("INIT",)):
            with self.assertRaisesRegex(ValueError, "pair gates"):
                stretch(3, "X", ops)
