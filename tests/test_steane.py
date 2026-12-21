"""Physical and classical cross-checks for concatenated Steane blocks."""

from itertools import combinations
from random import Random
import unittest

from php.s4_3_steane import Steane, encoder
from php.state import State


def apply_gates(state, gates):
    for gate in gates:
        if gate[0] == "H":
            state.h(gate[1])
        else:
            control, target = gate[1:]
            state.h(target)
            state.cz(control, target)
            state.h(target)


def apply_pauli(state, x, z):
    for i in range(7):
        if x >> i & 1:
            state.x(i)
        if z >> i & 1:
            state.z(i)


def scalar_decoder(word, levels):
    """Independent recursive decoder using the XOR of nonzero columns."""
    if levels == 0:
        return 0, word
    width = 7 ** (levels - 1)
    mask = (1 << width) - 1
    changes = parity = syndrome = 0
    for i in range(7):
        delta, bit = scalar_decoder((word >> (i * width)) & mask, levels - 1)
        changes |= delta << (i * width)
        parity ^= bit
        if bit:
            syndrome ^= i + 1
    if syndrome:
        changes ^= mask << ((syndrome - 1) * width)
        parity ^= 1
    return changes, parity


class SteaneTests(unittest.TestCase):
    def test_encoder_matches_exact_states(self):
        code = Steane(1)

        class Draw:
            def __init__(self, value):
                self.value = value

            def getrandbits(self, count):
                assert count == 3
                return self.value

        for bit in range(2):
            state = State(7)
            if bit:
                state.x(0)
            apply_gates(state, encoder())
            # State.probabilities lists q0 first, opposite to integer printing.
            measured = {int(k[::-1], 2): p for k, p in state.probabilities().items()}
            words = [code.word(bit, Draw(i)) for i in range(8)]
            self.assertEqual(len(set(words)), 8)
            self.assertEqual(measured, dict.fromkeys(words, 1 / 8))
            for w in words:
                self.assertEqual(code.recover(w), 0)
                self.assertEqual(code.decode(w), bit)
            # Transversal H followed by decoding must give |+⟩ or |−⟩.
            for i in range(7):
                state.h(i)
            apply_gates(state, reversed(encoder()))
            state.h(0)
            self.assertEqual(state.probabilities(), {str(bit) + "0"*6: 1.0})

    def test_one_fault_preserves_entanglement_and_phase(self):
        rng = Random(831)
        code = Steane(1)
        for i in range(7):
            for x, z in ((1 << i, 0), (0, 1 << i), (1 << i, 1 << i)):
                state = State(8)
                state.h(0)
                state.t(0)
                apply_gates(state, [("CX", 0, 7)])
                apply_gates(state, encoder())
                apply_pauli(state, x, z)
                cx = code.recover(x ^ code.word(rng.randrange(2), rng))
                cz = code.recover(z ^ code.word(rng.randrange(2), rng))
                apply_pauli(state, cx, cz)
                apply_gates(state, reversed(encoder()))
                apply_gates(state, [("CX", 0, 7)])
                for _ in range(7):
                    state.t(0)
                state.h(0)
                self.assertEqual(state.probabilities(), {"0"*8: 1.0})

    def test_every_single_and_double_leaf(self):
        rng = Random(42)
        for level in (1, 2):
            code = Steane(level)
            for bit in (0, 1):
                word = code.word(bit, rng)
                for i in range(code.n):
                    self.assertEqual(code.recover(word ^ (1 << i)), 1 << i)
                    self.assertEqual(code.decode(word ^ (1 << i)), bit)
                for i, j in combinations(range(code.n), 2):
                    error = (1 << i) | (1 << j)
                    expected = error
                    if i // 7 == j // 7:
                        third = ((i % 7 + 1) ^ (j % 7 + 1)) - 1
                        expected = 1 << third
                        if level > 1:
                            expected ^= 127  # parent applies logical X or Z
                        expected <<= i // 7 * 7
                    self.assertEqual(code.recover(word ^ error), expected)
                    self.assertEqual(code.decode(word ^ error), bit ^ (level == 1))

    def test_nested_blocks_match_scalar_decoder(self):
        rng = Random(732)
        for level in range(5):
            code = Steane(level)
            for _ in range(15):
                bits = rng.getrandbits(code.n)
                delta, logical = scalar_decoder(bits, level)
                self.assertEqual(code.recover(bits), delta)
                self.assertEqual(code.decode(bits), logical)
                self.assertEqual(code.recover(bits ^ delta), 0)
                for bit in (0, 1):
                    shifted = bits ^ code.word(bit, rng)
                    self.assertEqual(code.recover(shifted), delta)
                    self.assertEqual(code.decode(shifted), logical ^ bit)

    def test_encoder_propagates_input_pauli_planes(self):
        rng = Random(91)
        for level in range(4):
            code = Steane(level)
            self.assertEqual(code.encode_fault(1, 0), (code.mask, 0))
            self.assertEqual(code.encode_fault(0, 1), (0, code.mask))
            for _ in range(5):
                x, z = rng.getrandbits(code.n), rng.getrandbits(code.n)
                expected = code.encode_fault(x, z)
                for width in (7**k for k in reversed(range(level))):
                    for start in range(0, code.n, 7 * width):
                        for gate in encoder():
                            i = start + gate[1] * width
                            if gate[0] == "H":
                                if (x ^ z) >> i & 1:
                                    x ^= 1 << i
                                    z ^= 1 << i
                            else:
                                j = start + gate[2] * width
                                x ^= ((x >> i) & 1) << j
                                z ^= ((z >> j) & 1) << i
                self.assertEqual((x, z), expected)

    def test_decoder_gates_can_fail_individually(self):
        code = Steane(1)
        cases = [("xor", 3, 2), ("and", 0, 1), ("and", 5, 4), ("flip", 6, 64)]
        for gate, index, expected in cases:
            fault = lambda l, g, k, i: (k, i) == (gate, index)
            self.assertEqual(code.recover(0, fault=fault), expected)
            self.assertEqual(code.decode(0, fault=fault), 1)
        parity = lambda l, g, k, i: (k, i) == ("parity", 0)
        self.assertEqual(code.recover(0, fault=parity), 0)
        self.assertEqual(code.decode(0, fault=parity), 1)

    def test_child_parity_fault_enters_parent_syndrome(self):
        code = Steane(2)
        calls = []
        trace = []

        def fault(level, group, gate, index):
            calls.append((level, group, gate, index))
            return calls[-1] == (1, 3, "parity", 2)

        self.assertEqual(code.recover(0, fault=fault, trace=trace), 127 << 21)
        self.assertEqual(len(calls), 8 * 36)
        self.assertEqual(len(set(calls)), len(calls))
        self.assertEqual(len(trace), 8)
        self.assertEqual(trace[3]["corrected"], 0)
        self.assertEqual(trace[3]["bit"], 1)
        self.assertEqual(trace[-1], dict(level=2, group=0, input=8, syndrome=4,
                                         correction=8, corrected=0, bit=0))

    def test_packed_readout(self):
        rng = Random(1001)
        width = 128
        for level in range(4):
            code = Steane(level)
            words = list(range(width)) if level == 1 else [
                rng.getrandbits(code.n) for _ in range(width)
            ]
            planes = [sum(((word >> i) & 1) << j for j, word in enumerate(words))
                      for i in range(code.n)]
            expected = sum(code.decode(word) << j for j, word in enumerate(words))
            self.assertEqual(code.decode_many(planes, width), expected)
            self.assertEqual(code.decode_many(planes, width, lambda: 0), expected)

    def test_noisy_packed_readout_matches_individual_gates(self):
        code = Steane(2)
        width = 39
        rng = Random(128)
        planes = [rng.getrandbits(width) for _ in range(code.n)]
        flips = [rng.getrandbits(width) for _ in range(8 * 36)]
        masks = iter(flips)
        result = code.decode_many(planes, width, lambda: next(masks))
        self.assertIsNone(next(masks, None))
        for j in range(width):
            bits = sum(((p >> j) & 1) << i for i, p in enumerate(planes))
            masks = iter(flips)
            bit = code.decode(bits, fault=lambda *args: (next(masks) >> j) & 1)
            self.assertEqual((result >> j) & 1, bit)

    def test_faulty_decoder_acts_equivariantly_on_codewords(self):
        # The packed interface can decode only the errors and XOR the
        # residual bit into the payload, even with fixed logic faults.
        rng = Random(129)
        code = Steane(3)
        for _ in range(12):
            errors = rng.getrandbits(code.n)
            flips = [rng.getrandbits(1) for _ in range(57 * 36)]

            def fault():
                stream = iter(flips)
                return lambda *args: next(stream)

            for bit in (0, 1):
                word = code.word(bit, rng) ^ errors
                self.assertEqual(code.decode(word, fault=fault()),
                                 code.decode(errors, fault=fault()) ^ bit)
                self.assertEqual(code.recover(word, fault=fault()),
                                 code.recover(errors, fault=fault()))

    def test_validation(self):
        with self.assertRaises(ValueError):
            Steane(-1)
        code = Steane(1)
        for bits in (-1, 128):
            with self.assertRaises(ValueError):
                code.recover(bits)
        with self.assertRaises(ValueError):
            code.word(2, Random(0))
        with self.assertRaises(ValueError):
            code.decode(0, fault=lambda *args: 2)
        with self.assertRaises(ValueError):
            code.decode_many([0], 2)
        with self.assertRaises(ValueError):
            code.decode_many([4]*7, 2)
        with self.assertRaises(ValueError):
            code.decode_many([0]*7, 2, lambda: 4)
