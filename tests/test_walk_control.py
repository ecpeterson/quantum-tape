"""Compare the fixed local update with the spatial circuit compiler."""

import importlib.util
import unittest
from collections import Counter

from php.walk_control import Controller, Fanout, verify_drive


class WalkControl(unittest.TestCase):
    def test_single_pin_pipeline(self):
        for d in (3, 5, 7, 15, 31):
            wire = Fanout(d)
            self.assertEqual(wire.lead, 2*d+2)
            self.assertEqual(wire.parents.count(None), 1)
            self.assertEqual(len(wire.sites), 2*d*d + 13*d + 5)
            self.assertLessEqual(max(Counter(wire.sites).values()), 7)
            self.assertLessEqual(max(Counter(wire.parents).values()), 3)
            for i, parent in enumerate(wire.parents[1:], 1):
                self.assertLess(parent, i)
                x, y = wire.sites[i]
                u, v = wire.sites[parent]
                self.assertIn((abs(x-u), abs(y-v)), [(0, 0), (1, 1)])
            gap = 2*wire.lead - 1
            contacts = {(x, y) for x in range(gap-2, gap+3)
                        for y in range(x % 2, 2*d+1, 2)}
            pulses = {0, 1, 5, 7}
            for t in range(wire.lead + 10):
                self.assertEqual(wire.tick(t in pulses),
                                 contacts if t-wire.lead in pulses else set())

    def test_one_pulse_retires_itself(self):
        for d in (3, 5, 7, 11):
            memory, gate = Controller(d), Controller(d)
            initial = memory.labels
            for k in range(memory.width):
                ref = memory.tick()
                ops = gate.tick(zz=k == 0)
                self.assertEqual(ref == ops, k >= d)
                # All changes stay within five columns of the moving seam.
                x = 2*(2*d+2) - 1 + k
                for a, b in zip(ref, ops):
                    for _, *targets in a ^ b:
                        for u, v in targets:
                            self.assertLessEqual(abs(u-x), 2)
                if k == d-1:
                    self.assertEqual(memory.labels, gate.labels)
            self.assertEqual(initial, gate.labels)

    def test_successive_commands_from_one_pin(self):
        immediate = Controller(5)
        wired = Controller(5, local=True)
        for t in range(2 * wired.width):
            issue = t in (0, 12, 36, 48)
            # An extra off-phase high bit cannot open part of a seam.
            delayed = t in (12, 24, 48, 60)
            self.assertEqual(wired.tick(zz=issue or t == 4), immediate.tick(zz=delayed))

    @unittest.skipUnless(importlib.util.find_spec("stim"), "requires optional Stim")
    def test_compiler_equivalence(self):
        from php.walk_ring import Ring

        for d, n, command, arrival, laps in [
                (3, 3, "I", 0, 1), (3, 3, "FLY", 0, 1),
                (5, 4, "FLY", 1, 1), (7, 3, "FLY", 2, 1),
                (3, 4, "FLY", 6, 2)]:
            with self.subTest(distance=d, slots=n, command=command, arrival=arrival):
                ring = Ring(d, n, "Z", command, arrival, laps)
                compiled = ring.compile()
                verify_drive(ring, compiled)
                verify_drive(ring, compiled, local=True)

    @unittest.skipUnless(importlib.util.find_spec("stim"), "requires optional Stim")
    def test_wrong_station_pulse_is_detected(self):
        from php.walk_ring import Ring

        ring = Ring(3, command="FLY", arrival=1)
        other = Ring(3, command="FLY", arrival=2)
        with self.assertRaisesRegex(ValueError, "tick"):
            verify_drive(other, ring.compile())
