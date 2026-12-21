"""Physical signatures, packed pair generation and two live register banks."""

import unittest
from importlib.util import find_spec

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    from php.walk_dual import WIDTH, Join
    from php.walk_dual_audit import (
        _finish,
        _key,
        _lanes,
        _local,
        projected,
        replay,
        window,
    )


@unittest.skipUnless(HAVE, "needs walk extras")
class DualAuditTests(unittest.TestCase):
    def test_packing_including_repetitions_and_padding(self):
        sigs = [((i, i + 1), 1 << (i % 10)) for i in range(11)]
        count, words, truth = _lanes(sigs[:5], sigs)
        self.assertEqual(count, 11 + 10 + 9 + 8 + 7)
        for i in range(5):
            for j in range(16):
                bit = 1 << (16 * i + j)
                actual = {v for v, b in words.items() if b & bit}
                mask = sum(1 << k for k, b in enumerate(truth) if b & bit)
                if i <= j < 11:
                    self.assertEqual(actual, set(sigs[i][0]) ^ set(sigs[j][0]))
                    self.assertEqual(mask, sigs[i][1] ^ sigs[j][1])
                else:
                    self.assertFalse(actual)
                    self.assertEqual(mask, 0)

    def test_packet_order(self):
        # X on control and Z on target both spread. A late X on
        # control corrects control only. SWAP then trades the outputs.
        both = 1 | (2 << 5)
        self.assertEqual(_finish(both | (1 << WIDTH), ("CX0", "SWAP0")), 1 | (3 << 5))

    def test_distance_three_pair_control(self):
        ops = ("WAIT", "CX0")
        for axis in "ZX":
            row = window(3, projected(3, axis, ops), 1, ops)
            self.assertEqual(row["singles"]["wrong"], 0)
            self.assertGreater(row["near_pairs"]["wrong"], 0)
            self.assertGreater(row["singles"]["straddling_pairs"], 0)

    def test_swap_transition_and_pending_hits(self):
        ops = ("WAIT", "SWAP3")
        ref = projected(5, "Z", ops)
        g = Join(5, _key("WAIT"), _key("SWAP3"))
        successor = Join(5, _key("SWAP3"), _key("WAIT"))
        for k, field in [(-1, "straddling_pairs"), (3, "live_hits")]:
            t = g.a.nt + k
            first, second, third = [_local(ref, g, 0, u, ops) for u in range(t, t + 3)]
            row = replay(g, t, ops[1:], first, first + second + third, successor)
            self.assertGreater(row[field], 0)
            self.assertEqual(row["wrong"], 0)
            self.assertEqual(row["promotions"], 0)
