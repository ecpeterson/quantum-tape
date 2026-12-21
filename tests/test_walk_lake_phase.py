"""Check each serialized parity phase on the full five-qubit computational basis."""

import cmath
import math
import unittest
from itertools import product

from php.walk_lake_program import Image, compile_ccz, compile_phase


def apply(bits, gates):
    """D0 is the low bit. Operate directly on one five-bit basis label."""
    for op, a, b in gates:
        if op == "CX":
            bits ^= ((bits >> a) & 1) << b
        elif op == "SWAP":
            if ((bits >> a) ^ (bits >> b)) & 1:
                bits ^= (1 << a) | (1 << b)
        else:
            raise AssertionError(f"unexpected route {op}")
    return bits


def execute(image, accepted, head):
    machine = image.program.machine()
    before = []
    for attempt in range(1, accepted + 1):
        check = 0 if attempt == accepted else 1 << (attempt - 1)
        for lap in range(35):
            pc, issue, _ = machine.step(
                lap,
                head=head if lap >= 3 else None,
                checks=check if lap == 34 else None,
            )
            if issue:
                before.append(image.routes[pc])
    _, invert, _ = machine.step(35, head=head)
    if not machine.halted:
        raise AssertionError("FIX must halt the controller")
    # FIX phases D4, then always applies the return CX04.
    phase = cmath.exp((-1j if invert else 1j) * math.pi / 4)
    return before, phase, (("CX", 0, 4), *image.tail)


class PhaseTests(unittest.TestCase):
    def test_ccz_ideal_composition(self):
        for wires in [(0, 1, 2), (4, 1, 3)]:
            mask = sum(1 << i for i in wires)
            instructions = compile_ccz(*wires)
            self.assertEqual(len(instructions), 7)
            paths = [
                execute(image, 1 + i % 3, i % 2) for i, image in enumerate(instructions)
            ]
            for word in range(32):
                state, amplitude = word, 1
                for before, phase, after in paths:
                    dock = apply(state, before)
                    amplitude *= phase if dock & 16 else 1
                    state = apply(dock, after)
                self.assertEqual(state, word)
                self.assertAlmostEqual(amplitude, -1 if word & mask == mask else 1)

    def test_all_signed_parities_and_retry_lengths(self):
        for mask, inverse in product(range(1, 32), (False, True)):
            target = cmath.exp((-1j if inverse else 1j) * math.pi / 4)
            image = Image.from_bytes(compile_phase(mask, inverse=inverse).to_bytes())
            for accepted, head in product((1, 2, 3), (0, 1)):
                with self.subTest(
                    mask=mask, inverse=inverse, accepted=accepted, head=head
                ):
                    before, phase, after = execute(image, accepted, head)
                    for word in range(32):
                        dock = apply(word, before)
                        actual = phase if dock & 16 else 1
                        expected = target if (word & mask).bit_count() % 2 else 1
                        self.assertAlmostEqual(actual, expected, msg=f"D={word:05b}")
                        self.assertEqual(apply(dock, after), word)
