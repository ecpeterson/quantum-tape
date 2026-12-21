"""Classical wires, §§2.3 and 5.1."""

import json
import unittest
from itertools import combinations

from php.s5_1_interfaces import (
    K, LOOKAHEAD, N, control, decode, encode, extra_control, metronome, readout,
)


class ProgramCodeTests(unittest.TestCase):
    def test_all_messages_and_every_correctable_error_pattern(self):
        words = [int(encode(f"{i:04b}"), 2) for i in range(1 << K)]
        self.assertEqual(min((a ^ b).bit_count() for a, b in combinations(words, 2)), 8)
        for weight in range(4):
            for positions in combinations(range(N), weight):
                mask = sum(1 << i for i in positions)
                for i, word in enumerate(words):
                    self.assertEqual(decode(f"{word ^ mask:016b}"), f"{i:04b}")

    def test_beyond_decoding_radius_can_silently_corrupt_a_command(self):
        # 0011 has weight eight. Five of its set bits move a zero codeword
        # strictly inside the decoding radius of 0011.
        positions = [j for j, bit in enumerate(encode("0011")) if bit == "1"]
        tx = control([0] * N, flips=[(6, j) for j in positions[:5]])
        self.assertEqual(tx.mismatches, (10, 11))
        self.assertEqual(tx.decoded[10:12], (2, 2))
        self.assertEqual(tx.errors, 5)


class InterfaceTests(unittest.TestCase):
    def test_wire_order_and_zero_padding(self):
        source = [1, 0, 0, 2, 2, 2, 3] + [0] * 9 + [3]
        tx = control(iter(source))
        self.assertEqual(tx.decoded, tuple(source))
        self.assertEqual(tx.frame(0)["sent"], tuple(map(encode, (
            "1000", "0010", "0000", "0000",
            "0001", "1110", "0000", "0000",
        ))))
        self.assertEqual(tx.frame(1)["sent"][4], encode("1000"))
        self.assertEqual(tx.frame(1)["decoded"], (3,))
        self.assertEqual(len(tx.tail), LOOKAHEAD)
        self.assertEqual(tx.pulses, metronome(tx.clock + tx.tail))
        json.dumps(tx.frame(1))
        with self.assertRaises(IndexError):
            tx.frame(2)

    def test_three_flips_on_every_wire_and_seven_missing_marks(self):
        faults = [(wire, t) for wire in range(8) for t in [0, 2, 3, 16, 18, 19]]
        faults += [(8, N * i) for i in range(7)]
        tx = control([0, 1, 2, 3] * 8, flips=faults)
        self.assertEqual(tx.errors, len(faults))
        self.assertEqual(tx.mismatches, ())
        self.assertEqual(tx.framing_errors, ())
        self.assertEqual(tx.clock[0], "0")
        self.assertEqual(tx.pulses[0], "1")
        self.assertEqual(tx.frame(1)["received"][7], tx.frame(0)["received"][7])

    def test_metronome_tie_loses_one_frame_in_both_directions(self):
        tx = control([3] * (2 * N), flips=[(8, N * i) for i in range(8)])
        self.assertEqual(tx.framing_errors, (0,))
        self.assertEqual(tx.mismatches, tuple(range(N)))
        rx = readout([1] * (2 * N), pulses=tx.pulses)
        self.assertEqual(rx.errors, 0)
        self.assertEqual(rx.mismatches, tuple(range(N)))
        self.assertEqual(rx.sent[0][:N], "0" * N)

    def test_false_mark_merges_a_sliding_window_across_a_frame_boundary(self):
        tx = control([1] * (2 * N), flips=[(8, 1 + N * i) for i in range(9)])
        self.assertEqual(tx.framing_errors, (1,))
        # A one-tick-shifted 1111 word decodes to 1101. The extra staggered
        # data XORs into ticks 1–16, cancelling tick 16 in the next frame.
        self.assertEqual(tx.decoded, (1,) + (0, 0, 1, 0) * 4 + (1,) * 15)

    def test_readout_decodes_on_host_with_four_eject_wires(self):
        bits = [1, 0, 1, 1, 0, 0, 0, 1] * 4
        rx = readout(bits, flips=[(0, 2), (1, 3), (2, 4), (3, 20)])
        self.assertEqual(len(rx.sent), 4)
        self.assertEqual(rx.sent[0][:N], encode("1011"))
        self.assertEqual(rx.decoded, tuple(bits))
        self.assertEqual(rx.errors, 4)
        self.assertNotEqual(rx.sent, rx.received)

    def test_extra_control_uses_existing_phase_without_another_clock_wire(self):
        tx = control([0] * (2 * N), flips=[(8, N * i) for i in range(8)])
        bits = [1] * (2 * N)
        extra = extra_control(bits, pulses=tx.pulses, flips=[(1, N + 3)])
        self.assertEqual(len(extra.sent), 4)
        self.assertEqual(extra.tail, "")
        self.assertEqual(extra.sent[0], encode("1111") * 2)
        self.assertEqual(extra.mismatches, tuple(range(N)))
        self.assertEqual(extra.errors, 1)
        self.assertEqual(extra_control(bits).decoded, tuple(bits))

    def test_noise_is_reproducible_and_faults_compose_mod_two(self):
        source = [3, 2, 1, 0] * 12
        a = control(source, seed=42, p=0.08)
        b = control(source, seed=42, p=0.08, flips=[(0, 2), (0, 2)])
        self.assertEqual(a, b)
        self.assertGreater(a.errors, 0)
        self.assertNotEqual(a, control(source, seed=43, p=0.08))

    def test_empty_and_invalid_streams(self):
        self.assertEqual(control([]).decoded, ())
        self.assertEqual(readout([]).decoded, ())
        with self.assertRaises(ValueError):
            control([4])
        with self.assertRaises(ValueError):
            readout([2])
        with self.assertRaises(ValueError):
            readout([1], pulses="0")
        with self.assertRaises(ValueError):
            control([1], flips=[(-1, 0)])
        with self.assertRaises(ValueError):
            readout([1], flips=[(4, 0)])
        with self.assertRaises(ValueError):
            control([1], p=1.01)
