"""Checks for the coarsened strip, finite registers, and live raw meter."""

from importlib.util import find_spec
from unittest import TestCase, skipUnless
from unittest.mock import patch

HAVE = all(find_spec(lib) for lib in ("numpy", "stim", "pymatching"))

if HAVE:
    import numpy as np

    from php import walk_carry_audit
    from php.walk_carry_meter import Taps
    from php.walk_hierarchy_carry import (
        Decoder,
        geometry,
        meter,
        replay,
        trial,
        witness,
    )
    from php.walk_inline import pack
    from php.walk_sequence import single_station


@skipUnless(HAVE, "needs walking packages")
class HierarchyCarryTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = geometry(7)

    def test_witness(self):
        data = witness(self.g)
        self.assertEqual(data["lags"], [4, 18, 42])
        self.assertEqual(data["commits"], [57, 73, 89])
        self.assertEqual(data["active_at_commit"], [1, 1, 0])
        self.assertEqual(data["truth"], data["decoded"])
        frames = data["frames"]
        self.assertTrue(frames[43]["scales"][1]["waiting"])
        self.assertTrue(frames[44]["scales"][1]["charges"])
        self.assertTrue(frames[68]["scales"][2]["charges"])
        self.assertEqual(frames[83]["committed"], frames[84]["committed"])
        self.assertEqual(frames[83]["corrections"][2] ^ frames[84]["corrections"][2], 1)
        self.assertLess(data["commits"][-1], data["readout"])

    def test_masks_and_reuse(self):
        g = geometry(5, pairs=(0, 1, 0, 1, 0, 1))
        self.assertLess(Decoder(g).offset, len(g.ring.pairs))
        # Reuse the independent audit of every possible gauge, lip and
        # boundary hint label with the actual spatial layer deadlines.
        with patch.object(walk_carry_audit, "Carry", Decoder):
            for case in (g, self.g):
                data = walk_carry_audit.registers(case)
                self.assertGreater(data["tie_checks"], 0)
                self.assertEqual(data["lag"], Decoder(case).lag)
        stats = trial(g, 0.01, 512, 17493)
        self.assertEqual(stats["unfinished"], 0)
        self.assertEqual(stats["audit_disagreements"], 0)

    def test_arbitrary_suffix(self):
        g = self.g
        t = min(Decoder(g).deadline)
        raw = np.random.default_rng(814).integers(
            0, 2, (2, g.circuit.num_measurements), dtype=np.uint8
        )
        cutoff = Taps(g).ids[t][-1] + 1
        raw[1, :cutoff] = raw[0, :cutoff]
        observed, pending, active, reached = meter(g, pack(raw))
        self.assertIn(observed[0], (0, 3))
        self.assertEqual(pending, 0)
        events, obs = g.circuit.compile_m2d_converter().convert(
            measurements=raw.astype(bool), separate_observables=True
        )
        pred, left = replay(g, pack(events))
        self.assertEqual(left, 0)
        self.assertEqual(observed, [a ^ b for a, b in zip(pred, pack(obs), strict=True)])

    def test_noiseless_at_one_station(self):
        g = geometry(5, gap=single_station(5))
        self.assertEqual(len(set(g.ring.bridge_x)), 1)
        data = trial(g, 0, 512, 900)
        self.assertEqual(data["wrong_any"], 0)
        self.assertEqual(data["unfinished"], 0)
