"""Checks at launches, delayed deadlines, and circular reuse of result bits."""

import unittest
from importlib.util import find_spec
from shutil import which

HAVE = find_spec("stim") and find_spec("pymatching")
if HAVE:
    import numpy as np

    from php.walk_carry import Carry, CarryGeometry, replay
    from php.walk_carry_audit import registers
    from php.walk_carry_demo import trace
    from php.walk_carry_meter import read
    from php.walk_carry_rtl import verify
    from php.walk_inline import pack
    from php.walk_sequence import single_station
    from php.walk_surgery import noisy
    from php.walk_surgery_audit import exhaustive
    from php.walk_surgery_meter import hidden_inputs


@unittest.skipUnless(HAVE, "needs walk packages")
class CarryTest(unittest.TestCase):
    def test_one_station(self):
        g = CarryGeometry(5, gap=single_station(5))
        self.assertEqual(g.ring.bridge_x, (23, 23, 23))
        samples = hidden_inputs(g, 0).compile_sampler(seed=128).sample(128)
        a, b, c = pack(samples[:, -3:])
        self.assertEqual(read(g, pack(samples[:, :-3])), ([a ^ b, b ^ c, a ^ b, a, b, c], 0))
        self.assertGreater(registers(g)["tie_checks"], 0)

    def test_reuse_stress(self):
        # A hint from the old AB lip and one from its replacement can both
        # reach an expiring slice. Numeric priority must survive compression.
        g = CarryGeometry(5, pairs=(1, 0, 0, 1, 0, 1, 1, 1, 1), gap=1)
        self.assertLess(registers(g)["slots"], len(g.ring.pairs))
        shots = noisy(g.circuit, 0.01).compile_detector_sampler(seed=4321).sample(2500)
        words = pack(shots)
        self.assertEqual(replay(g, words), replay(g, words, reuse=False))

    def test_commit_without_terminal(self):
        g = CarryGeometry(5, pairs=(0, 1, 0, 1, 0, 1), after=36)
        c = Carry(g)
        self.assertEqual(c.offset, 4)
        self.assertLess(max(c.deadline), g.ring.steps)
        # Same prefix, arbitrary different future records, including bogus
        # data at readout. The first emitted bit can't depend on these.
        records = np.random.default_rng(99).integers(
            0, 2, size=(2, g.circuit.num_measurements), dtype=np.uint8
        )
        from php.walk_carry_meter import Taps

        plan = Taps(g)
        stop = 1 + plan.ids[min(c.deadline)][-1]
        records[1, :stop] = records[0, :stop]
        raw, _ = read(g, pack(records))
        self.assertIn(raw[0], (0, 3))
        x, y = g.circuit.compile_m2d_converter().convert(
            measurements=records.astype(bool), separate_observables=True
        )
        predicted, _, _ = replay(g, pack(x), reuse=False)
        self.assertEqual(raw, [a ^ b for a, b in zip(predicted, pack(y))])

    def test_single_and_pair(self):
        g = CarryGeometry(5, gap=0)
        res = exhaustive(g)
        self.assertEqual(res["near_pairs"], {"trials": 3083456, "wrong": 0, "promoted": 0})

    def test_carried_charge(self):
        data = trace()
        frames = data["frames"]
        self.assertTrue(frames[31]["up"])
        self.assertTrue(all(any(f["layers"]) for f in frames[31:61]))
        self.assertIsNone(frames[48]["committed"][0])
        self.assertEqual(frames[49]["committed"][0], frames[61]["committed"][0])
        self.assertNotEqual(frames[60]["correction"][2], frames[61]["correction"][2])
        self.assertEqual(frames[-1]["committed"], data["truth"])

    @unittest.skipUnless(which("iverilog") and which("vvp"), "needs Icarus")
    def test_combined_rtl(self):
        r = verify(CarryGeometry(7, after=32), 1)
        self.assertEqual(r["enabled_clocks_per_round"], 81)
        f = r["results"][0]
        self.assertEqual(f["occupied_rounds"], 30)
        self.assertEqual(f["emitted"], [[49, 1], [65, 1], [81, 1]])
        self.assertFalse(f["pending"])
