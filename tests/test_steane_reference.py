"""Check level-one Steane gadgets at the physical-lane level."""

from math import sqrt
import unittest

from php.s4_3_reference import SteaneReference
from php.state import State


class PhysicalSteaneTests(unittest.TestCase):
    def test_encoder_and_destructive_readout(self):
        p = SteaneReference(1)
        simplex = {sum(((i & j).bit_count() % 2) << (j-1) for j in range(1, 8))
                   for i in range(8)}
        for bit in (0, 1):
            support = {int(word[:7][::-1], 2): prob
                       for word, prob in p.state.probabilities().items()}
            self.assertEqual(support, {v ^ (127 * bit): 1/8 for v in simplex})
            p.fault(0, 5, "X")
            self.assertEqual(p.reset(0), bit)

    def test_s_t_and_injection_branches(self):
        observed = set()
        for seed in range(6):
            p = SteaneReference(1, seed=seed)
            p.h(0)
            observed.add(p.t(0))
            self.assertEqual(p.bloch(0), (sqrt(2)/2, sqrt(2)/2, 0))
            p.t(0, dagger=True)
            p.s(0)
            self.assertEqual(p.bloch(0), (0, 1, 0))
            p.h(0)
            self.assertEqual(p.bloch(0), (0, -1, 0))
        self.assertEqual(observed, {0, 1})

    def test_controlled_phase_on_entangled_data(self):
        p = SteaneReference(2, seed=1)
        ideal = State(2)
        for chip in (p, ideal):
            chip.h(0)
            chip.h(1)
            chip.t(0)
            chip.cs(0, 1)
            chip.h(1)
        decoded = p.decoded()
        for q in range(2):
            self.assertEqual(decoded.bloch(7*q), ideal.bloch(q))
        physical = decoded.probabilities()
        self.assertTrue(all(word[1:7] + word[8:] == "0" * 19 for word in physical))
        self.assertEqual({w[0] + w[7]: v for w, v in physical.items()}, ideal.probabilities())

    def test_correction_on_arbitrary_phase(self):
        p = SteaneReference(1, seed=3)
        p.h(0)
        p.t(0)
        initial = p.bloch(0)
        for lane in range(7):
            for pauli in "XYZ":
                p.fault(0, lane, pauli)
                mask = 1 << lane
                self.assertEqual(p.recover(0), (mask if pauli != "Z" else 0,
                                                mask if pauli != "X" else 0))
                self.assertEqual(p.bloch(0), initial)
        # Two bit flips imitate the syndrome of column 3. The resulting
        # weight-three operator is a logical X outside the stabilizer.
        p.fault(0, 0, "X")
        p.fault(0, 1, "X")
        self.assertEqual(p.recover(0), (4, 0))
        self.assertEqual(p.bloch(0), (initial[0], -initial[1], 0))

    def test_ancilla_fault_propagation_and_hook_order(self):
        p = SteaneReference(1)
        stages = []

        def faults(stage, data, aux):
            stages.append(stage)
            if stage == "x.prepare":
                p.state.z(aux + 2)  # target Z spreads to the control
            if stage == "x.extract":
                p.state.x(aux)  # corrupt the measurement and trigger a bad X
            if stage == "z.prepare":
                p.state.x(aux + 1)  # control X spreads to the target
            if stage == "z.extract":
                p.state.z(data + 3)  # too late for the second syndrome

        self.assertEqual(p.recover(0, hook=faults), (1, 4))
        self.assertEqual(stages, ["x.prepare", "x.extract", "z.prepare", "z.extract"])
        self.assertEqual(p.recover(0), (4, 8))
        self.assertEqual(p.probability(0), 1)

    def test_transversal_faults_do_not_fan_out_within_a_block(self):
        p = SteaneReference(2)
        p.fault(0, 3, "X")
        p.fault(1, 5, "Z")
        p.cx(0, 1)
        self.assertEqual(p.recover(0), (8, 32))
        self.assertEqual(p.recover(1), (8, 32))
        self.assertEqual(p.decoded().probabilities(), {"0" * 21: 1})
