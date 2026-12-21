"""§§2.3 and 5.1. Exercise the chip-side gate networks and their fault hooks."""

from itertools import combinations
import random
import unittest
from unittest.mock import patch

from php.s4_3_steane import Steane
from php.s5_1_encoded import BATCH, encoded_control, encoded_extra_control, encoded_readout
from php.s5_1_interfaces import N, control, extra_control, readout


def identity(stage, tick, value, width):
    assert 0 <= value < 1 << width
    return value


def flip_at(site, mask, batch=0):
    def protect(stage, tick, value, width):
        return value ^ mask if (stage, tick) == (site, batch) else value
    return protect


class ProtectedInterfaceTests(unittest.TestCase):
    def test_independent_steane_block_at_every_boundary_bit(self):
        # Deliberately use the scalar block implementation on a small frame.
        rng = random.Random(57)
        code = Steane(1)

        def protect(stage, tick, value, width):
            result = 0
            for i in range(width):
                word = code.word((value >> i) & 1, rng)
                # All blocks take a single X, except the very last low bit
                # of the command at tick zero, which takes two.
                fault = 3 if stage == "control.out" and i == 0 else 1 << (i % 7)
                result |= code.decode(word ^ fault) << i
            return result

        tx = encoded_control([0, 1, 2, 3] * 4, protect)
        self.assertEqual(tx.mismatches, (0,))
        self.assertEqual(tx.decoded[0], 1)
        rx = encoded_readout([0, 1] * 8, protect, pulses=tx.pulses)
        self.assertEqual(rx.mismatches, ())

    def test_all_correctable_16_bit_words(self):
        # Two frames put all 16 messages through the eight parallel wires.
        # Repeat for all 697 masks of weight at most three.
        commands, flips = [], []
        for weight in range(4):
            for positions in combinations(range(N), weight):
                for base in (0, 8):
                    start = len(commands)
                    for i in range(N):
                        lane, bit = divmod(i, 4)
                        lo = ((base + lane) >> (3 - bit)) & 1
                        hi = ((base + lane + 4) >> (3 - bit)) & 1
                        commands.append(lo + 2 * hi)
                    flips.extend((wire, start + i) for wire in range(8) for i in positions)
        tx = encoded_control(commands, identity, flips=flips)
        self.assertEqual(tx.errors, len(flips))
        self.assertEqual(tx.mismatches, ())

    def test_hardware_and_host_can_disagree_beyond_radius(self):
        flips = [(0, t) for t in (0, 1, 3, 6, 14)]
        tx = encoded_control([0] * N, identity, flips=flips)
        self.assertEqual(tx.mismatches, (1,))
        self.assertEqual(control([0] * N, flips=flips).mismatches, (1, 2, 3))

    def test_clock_vote_and_readout_across_batch_boundaries(self):
        rng = random.Random(28)
        for n in (0, 1, 16, BATCH, BATCH + 19, 1000):
            with self.subTest(n=n):
                ops = rng.choices(range(4), k=n)
                bits = rng.choices(range(2), k=n)
                tx = encoded_control(ops, identity)
                self.assertEqual(tx, control(ops))
                self.assertEqual(encoded_extra_control(bits, identity, pulses=tx.pulses),
                                 extra_control(bits))
                # At high wire noise even false marks and ties must match Eq. (4).
                noisy = encoded_control(ops, identity, seed=n, p=.47)
                self.assertEqual(noisy.pulses, control(ops, seed=n, p=.47).pulses)
                params = dict(seed=n, pulses=noisy.pulses, p=.1)
                self.assertEqual(encoded_readout(bits, identity, **params), readout(bits, **params))

    def test_no_ideal_chip_codec(self):
        with patch("php.s5_1_interfaces.decode", side_effect=AssertionError), \
             patch("php.s5_1_interfaces.metronome", side_effect=AssertionError):
            tx = encoded_control(range(4), identity)
            extra = encoded_extra_control([1] * 4, identity, pulses=tx.pulses)
        with patch("php.s5_1_interfaces.encode", side_effect=AssertionError):
            rx = encoded_readout(extra.decoded, identity, pulses=tx.pulses)
        self.assertEqual(rx.decoded, (1,) * 4)

    def test_vote_fault_propagates_through_all_tiles(self):
        tx = encoded_control([3] * N, flip_at("clock.vote", 1))
        self.assertEqual(tx.errors, 0)
        self.assertEqual(tx.framing_errors, (0,))
        self.assertEqual(tx.decoded, (0,) * N)
        for send in (encoded_extra_control, encoded_readout):
            observed = send([1] * N, identity, pulses=tx.pulses)
            self.assertEqual(observed.decoded, (0,) * N)

    def test_fault_in_discarded_window_can_reach_next_batch(self):
        # At t=255 the clock is low. A fault *after* gating, in high plane
        # column 3, contributes at 255+3 even though that window is unmarked.
        mask = 1 << ((N + 3) * BATCH + BATCH - 1)
        tx = encoded_control([0] * (BATCH + 12), flip_at("control.mask", mask))
        self.assertEqual(tx.mismatches, (BATCH + 2,))
        self.assertEqual(tx.decoded[BATCH + 2], 2)

    def test_fault_on_encoded_readout_then_external_correction(self):
        # Toggle a message bit before the XOR gates. A different but valid
        # codeword reaches the host. An isolated final flip is correctable.
        rx = encoded_readout([0] * N, flip_at("readout.window", 1))
        self.assertEqual(rx.mismatches, (0,))
        self.assertEqual(rx.sent, rx.received)
        rx = encoded_readout([0] * N, flip_at("readout.out", 1))
        self.assertEqual(rx.mismatches, ())
        self.assertEqual(rx.sent[0][0], "1")

    def test_deterministic_boundary_addresses(self):
        calls = {}

        def record(stage, tick, value, width):
            self.assertNotIn((stage, tick), calls)
            calls[stage, tick] = width
            return identity(stage, tick, value, width)

        tx = encoded_control([0] * 1000, record)
        encoded_readout(tx.decoded, record, pulses=tx.pulses)
        self.assertEqual(calls["control.out", 0], 2 * BATCH)
        self.assertEqual(calls["control.out", 768], 2 * 240)
        self.assertEqual(calls["clock.inject", 1024], 224)
        self.assertEqual(sum(calls.values()), 2364 * 1008 + 240)
        encoded_extra_control(tx.decoded, record, pulses=tx.pulses)
        self.assertEqual(sum(calls.values()), (2364 + 915) * 1008 + 240)
        with self.assertRaises(ValueError):
            encoded_control([0], flip_at("control.out", 1 << 32))
