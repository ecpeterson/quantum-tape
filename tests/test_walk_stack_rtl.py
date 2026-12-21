"""Every retained age, message, promotion and flip through seam changes."""

import unittest
from importlib.util import find_spec
from shutil import which

HAVE = find_spec("stim") and find_spec("pymatching")
SIM = which("iverilog") and which("vvp")
if HAVE:
    from php.walk_carry import Carry, CarryGeometry
    from php.walk_stack_rtl import CYCLES, emit, stress, verify


@unittest.skipUnless(HAVE, "requires walk dependencies")
class StackRTLTest(unittest.TestCase):
    def test_valid_inputs(self):
        g = CarryGeometry(5)
        self.assertEqual(CYCLES, 13)
        with self.assertRaisesRegex(ValueError, "bad promotion time"):
            verify(g, [[[g.slices[0].sites[0]]]])
        with self.assertRaisesRegex(ValueError, "Z sector"):
            emit(CarryGeometry(5, "XX"))

    @unittest.skipUnless(SIM, "requires Icarus Verilog")
    def test_all_levels_and_reuse(self):
        # Two independent runs using deliberately overloaded promotion
        # buses. Full-state equivalence includes all charge and message ages.
        g = CarryGeometry(5, pairs=(0, 1, 0, 1, 0))
        compiled = Carry(g).compiled
        self.assertLess(compiled.n, g.n)
        ticks = g.nt + compiled.lag + 1
        rows = [a[:ticks] for a in stress(compiled, 2)]
        counts = verify(compiled, rows)
        self.assertTrue(all(counts["ticks_with_upper_state"]))
        self.assertGreater(counts["ticks_with_flips"], 0)
        self.assertGreater(counts["promotions"], 100)

    @unittest.skipUnless(SIM, "requires Icarus Verilog")
    def test_immediate_partner_change(self):
        # Inject isolated seam charges in all three consecutive joins.
        g = CarryGeometry(5, gap=0)
        stream = [[] for _ in range(g.nt + 40)]
        for start, p in zip(g.ring.starts, g.ring.pairs, strict=True):
            for t in (start + 1, start + 4):
                a = next(v for v in g.slices[t].sites if g.site(v) == ((p + 1) * 5, 0))
                stream[t + 2].append(a)
        counts = verify(g, [stream])
        self.assertEqual(counts["promotions"], 6)
        self.assertGreater(counts["ticks_with_flips"], 0)
