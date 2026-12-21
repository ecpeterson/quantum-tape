"""Bounded wiring and carried state of the clocked moving-seam front."""

import unittest
from importlib.util import find_spec
from shutil import which

HAVE = find_spec("stim") and find_spec("pymatching")
SIM = which("iverilog") and which("vvp")
if HAVE:
    from php.walk_carry import Carry, CarryGeometry
    from php.walk_inline import pack
    from php.walk_surgery import Geometry, noisy
    from php.walk_surgery_rtl import Layout, verify


@unittest.skipUnless(HAVE, "requires walk dependencies")
class SurgeryRTLTest(unittest.TestCase):
    def test_fixed_clocks(self):
        for d in (5, 7):
            layout = Layout(CarryGeometry(d))
            self.assertEqual(layout.cycles, 67)
            self.assertEqual(layout.g.n, 6)
            self.assertEqual(layout.labels[0], 0)
            self.assertTrue(any(m.bit_count() > 1 for m in layout.labels))
            self.assertLess(len(set(layout.rom)), layout.g.nt)
        self.assertEqual(Layout(CarryGeometry(5, trial="XX")).cycles, 55)

    def test_reject_conflicting_color(self):
        g = Geometry(5, "live")
        links = next(s.unit for s in g.slices if s.unit)
        links.insert(0, links[0])
        with self.assertRaisesRegex(ValueError, "not a matching"):
            Layout(g)

    @unittest.skipUnless(SIM, "requires Icarus Verilog")
    def test_overlap_and_promotions(self):
        # Lane zero deliberately activates all detector nodes, carrying
        # hints and hits across adjacent seam changes. Lane one forces an
        # isolated promotion from each joined pair. No flush in between.
        g = CarryGeometry(5, gap=0)
        words = [1] * g.circuit.num_detectors
        for start in g.ring.starts:
            v = next(a for a in g.slices[start + 2].sites if a not in g.exit)
            words[v] |= 2
        row = verify(g, words, 2)
        self.assertEqual(row["retirements"], 2 * (g.nt + 2))
        self.assertGreater(row["set_bits"]["hints"], 0)
        self.assertGreaterEqual(row["set_bits"]["promote"], 3)
        self.assertGreater(row["set_bits"]["boundary_delta"], 0)

    @unittest.skipUnless(SIM, "requires Icarus Verilog")
    def test_recycled_masks(self):
        g = CarryGeometry(5, pairs=(0, 1, 0, 1, 0))
        register = Carry(g).compiled
        self.assertLess(register.n, g.n)
        # Drive activity through the first result slot's reuse.
        words = [int(v % 4 == 1) for v in range(g.circuit.num_detectors)]
        row = verify(register, words, 1)
        self.assertGreater(row["set_bits"]["hints"], 0)

    @unittest.skipUnless(SIM, "requires Icarus Verilog")
    def test_live_and_x(self):
        for g in (Geometry(5, "live"), CarryGeometry(5, trial="XX", gap=0)):
            sampler = noisy(g.circuit, 0.001).compile_detector_sampler(seed=255)
            row = verify(g, pack(sampler.sample(2)), 2)
            self.assertGreater(row["set_bits"]["events"], 0)
            self.assertEqual(row["signs"], 1)
