"""Lane marginals and multi-lane parity during physical Steane recovery."""

from collections import defaultdict
from copy import deepcopy
import json
import unittest

from php.s4_3_microscope import microscope
from php.s4_3_reference import SteaneReference, _cx, _encode
from php.s4_3_steane import encoder


def syndrome(word):
    """Three parity checks, ordered by the binary digits of the lane column."""
    return sum(((word & row).bit_count() % 2) << k
               for k, row in enumerate((0b1010101, 0b1100110, 0b1111000)))


class MicroscopeTests(unittest.TestCase):
    def test_physical_preparation(self):
        view = microscope()
        json.dumps(view, allow_nan=False)
        self.assertEqual(view["encoder"], list(encoder()))
        self.assertEqual(len(view["encoder"]), 21)
        for name, initial in (("plus", "+"), ("zero", "0"), ("mixed", "½")):
            rows = view["ancillas"][name]
            self.assertEqual(len(rows), 22)
            self.assertEqual(rows[0], [initial] + ["0"] * 6)
            self.assertEqual(rows[3], [initial, "+", "0", "+", "0", "0", "+"])
            self.assertEqual(rows[4], [initial, "+", "½", "½", "0", "0", "+"])
            self.assertEqual(rows[-1], ["½"] * 7)
        self.assertEqual(view["words"], [w for w in range(128) if syndrome(w) == 0])

    def test_information_is_in_joint_checks(self):
        clean = microscope()["words"]
        for lane in (None, *range(7)):
            with self.subTest(y_fault=lane):
                chip = SteaneReference(1, seed=22)
                chip.h(0)
                chip.t(0)
                chip.h(0)
                initial = chip.bloch(0)
                state, anc = chip.state, chip.ancilla
                if lane is not None:
                    chip.fault(0, lane, "Y")
                error = 0 if lane is None else 1 << lane

                def mixed_data():
                    for q in range(7):
                        self.assertEqual(state.bloch(q), (0, 0, 0))

                mixed_data()
                for plane in ("X", "Z"):
                    if plane == "X":
                        state.h(anc)  # |+_L> target
                    _encode(state, anc)
                    for q in range(7):
                        if plane == "X":
                            _cx(state, q, anc + q)
                        else:
                            _cx(state, anc + q, q)  # |0_L> control
                        mixed_data()  # including every partial transversal CX
                        # Compare the diagram's three moving expectations to
                        # the Born probabilities after this individual CNOT.
                        rotated = deepcopy(state)
                        if plane == "Z":
                            for j in range(7):
                                rotated.h(anc + j)
                        distribution = rotated.probabilities()
                        done = (1 << (q+1)) - 1
                        for row in (85, 102, 120):
                            mean = sum(p * (-1)**((int(w[anc:][::-1], 2) & row).bit_count())
                                       for w, p in distribution.items())
                            expected = (1 if not row & done else 0 if row & ~done
                                        else -1 if row & error else 1)
                            self.assertAlmostEqual(mean, expected)

                    if plane == "Z":
                        for q in range(anc, anc + 7):
                            state.h(q)  # measure the second work block in X

                    # Every bit is unbiased. The joint support reveals the
                    # same column in both planes for a Y on this data lane.
                    probs = defaultdict(float)
                    for bits, p in state.probabilities().items():
                        word = int(bits[anc:][::-1], 2)
                        probs[word] += p
                    self.assertEqual(set(probs), {w ^ error for w in clean})
                    self.assertEqual(len(probs), 16)
                    for word, p in probs.items():
                        self.assertAlmostEqual(p, 1 / 16)
                        self.assertEqual(syndrome(word), error.bit_length())

                    measured = 0
                    for q in range(7):
                        measured |= state.reset(anc + q, 0) << q
                        prefix = (1 << (q+1)) - 1
                        possible = [w for w in probs if not ((w ^ measured) & prefix)]
                        for j in range(q+1, 7):
                            p_one = sum((w >> j) & 1 for w in possible) / len(possible)
                            self.assertEqual(state.bloch(anc+j), (0, 0, 1-2*p_one))
                        mixed_data()
                    self.assertIn(measured, probs)
                    column = syndrome(measured)
                    if column:
                        chip.fault(0, column - 1, plane)
                    mixed_data()
                self.assertEqual(chip.bloch(0), initial)
