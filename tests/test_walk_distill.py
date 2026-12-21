"""Five-wire product rotations, resource errors, and postselection."""
from itertools import combinations
import unittest

from php.walk_distill import MASKS, outcome, phases, probabilities, spectrum, verify


class DistillTests(unittest.TestCase):
    def test_paper_order_and_output_sign(self):
        self.assertEqual(sorted(MASKS), [i for i in range(2, 32) if i.bit_count() % 2])
        self.assertEqual(phases(), (0, 1)*16)  # X applied to T-dagger|+>
        self.assertEqual(outcome(), (0, 0))
        # Litinski Fig. 3 labels rotations starting at 1.
        triple = sum(1 << (i-1) for i in (5, 11, 14))
        self.assertEqual(outcome(triple), (0, 1))
        self.assertEqual(phases(triple), (0, 5)*16)
        self.assertEqual(verify(), 32768)

    def test_low_weight_faults_and_reordering(self):
        order = list(reversed(MASKS))
        for size in (1, 2, 3):
            for bad in combinations(MASKS, size):
                a = sum(1 << MASKS.index(m) for m in bad)
                b = sum(1 << order.index(m) for m in bad)
                self.assertEqual(outcome(a), outcome(b, order))
                self.assertEqual(phases(a), phases(b, order))
                if size <= 2:
                    self.assertNotEqual(outcome(a)[0], 0)

    def test_spectrum(self):
        counts = spectrum()
        self.assertEqual(sum(a+b for a, b in counts), 2048)
        self.assertEqual(counts[:4], ((1, 0), (0, 0), (0, 0), (0, 35)))
        # Complementing all inputs flips the logical error only.
        self.assertEqual(counts, tuple((b, a) for a, b in reversed(counts)))

    def test_probabilities(self):
        # Independent check via the dual code. Each nonzero product of
        # the four checks covers 8 rotations. The corresponding signed
        # acceptance terms cover 15-8=7, plus the all-15 parity.
        for p in (0, .001, .01, .3, .5, .9, 1):
            stats = probabilities(p)
            t = 1 - 2*p
            accept = (1 + 15*t**8)/16
            bad = (accept - (t**15 + 15*t**7)/16)/2
            self.assertAlmostEqual(stats["accept"], accept)
            self.assertAlmostEqual(stats["bad_accept"], bad)
            self.assertAlmostEqual(stats["output_error"], bad/accept)
        self.assertAlmostEqual(probabilities(1e-10)["output_error"]/1e-30, 35)

    def test_invalid(self):
        for f in (-1, 1 << 15):
            with self.assertRaises(ValueError):
                outcome(f)
        for order in (MASKS[:-1], MASKS + (1,), (1,) + MASKS[1:]):
            with self.assertRaises(ValueError):
                phases(0, order)
        for p in (-.1, 1.1):
            with self.assertRaises(ValueError):
                probabilities(p)
