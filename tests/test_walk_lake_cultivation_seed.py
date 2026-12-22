"""Small state-vector checks independent of the external MSC-LS generator."""

from importlib.util import find_spec
import unittest


HAVE = all(find_spec(m) for m in ("numpy", "stim"))
if HAVE:
    import numpy as np
    import stim

    from php.walk_lake_cultivation_seed import _classify, _faults, _reset, _weights, audit_seed


@unittest.skipUnless(HAVE, "walking dependencies")
class CultivationSeedTests(unittest.TestCase):
    def test_logical_weights(self):
        # Enumerate the classical Hamming code by its Z parity checks. In
        # this encoding total bit parity gives the logical computational bit.
        words = np.arange(128)
        check = (0b0110011, 0b0101101, 0b1010101)
        amplitude = np.zeros(128, dtype=complex)
        for x in range(128):
            if not any((x & m).bit_count() % 2 for m in check):
                amplitude[x] = np.exp(1j * (x.bit_count() % 2) * np.pi / 4) / 4
        np.testing.assert_allclose(_weights(amplitude), (1, 1, 1), atol=1e-12)
        np.testing.assert_allclose(_weights(amplitude.conj()), (1, 1, 0.5))
        # All-bit Z changes the logical phase. X on one data wire takes
        # the accepted state outside the stabilizer code.
        z = np.array([(-1) ** x.bit_count() for x in range(128)])
        np.testing.assert_allclose(_weights(amplitude * z), (1, 1, 0), atol=1e-12)
        np.testing.assert_allclose(_weights(amplitude[words ^ 1]), (1, 0, 0))
        # A spectator in |1> and postselection weight 1/4.
        padded = np.concatenate((np.zeros(128), amplitude / 2))
        np.testing.assert_allclose(_weights(padded), (0.25, 0.25, 0.25))

    def test_silent_logical_fault_cannot_count_as_accepted_ideal(self):
        self.assertEqual(_classify((1, 1, 1)), "accepted_ideal")
        self.assertEqual(_classify((0, 0, 0)), "rejected")
        self.assertEqual(_classify((1, 0, 0)), "accepted_outside_code")
        self.assertEqual(_classify((0.5, 0, 0)), "half_accepted_outside_code")
        for weights in ((1, 1, 0), (1, 1, 0.5), (0.5, 0.5, 0), (1, 0.5, 0.5)):
            with self.assertRaisesRegex(ValueError, "unexpected seed fault"):
                _classify(weights)

    def test_single_fault_at_reset_idle_and_acquisition(self):
        # One wire is sufficient to test the branch probabilities. The
        # occupancy is RX, idle, MX. Only a single X on the idle is benign.
        gates = [(op, 1, None) for op in ("RX", "I", "MX")]
        faults = list(_faults(gates, True))
        self.assertEqual([(name, error) for name, error, _ in faults],
                         [("RX", "Z"), ("I", "X"), ("I", "Y"), ("I", "Z"), ("MX", "Z")])
        np.testing.assert_allclose([p for _, _, (p, _, _) in faults], (0, 1, 0, 0, 0), atol=1e-12)

    def test_reset_requires_separable_and_preserves_weight(self):
        pair = np.eye(2, dtype=complex) / np.sqrt(2)
        with self.assertRaisesRegex(ValueError, "entangled"):
            _reset(*pair, plus=False)
        pair = np.array([[0, 0], [0.25j, -0.25j]])
        _reset(*pair, plus=True)
        np.testing.assert_allclose(pair[0], pair[1])
        self.assertAlmostEqual(np.sum(np.abs(pair)**2), 1 / 8)
        _reset(*pair, plus=False)
        np.testing.assert_allclose(pair[1], [0, 0])
        self.assertAlmostEqual(np.sum(np.abs(pair)**2), 1 / 8)

    def test_rejects_noisy_or_unchecked_prefix(self):
        with self.assertRaisesRegex(ValueError, "unexpected seed instruction"):
            audit_seed(stim.Circuit("X_ERROR(0.01) 0"), {0: (0, 0)})
        with self.assertRaisesRegex(ValueError, "missing second"):
            audit_seed(stim.Circuit("M 0"), {0: (0, 0)})
        with self.assertRaisesRegex(ValueError, "postselection"):
            audit_seed(stim.Circuit("M 0\nDETECTOR rec[-1]"), {0: (0, 0)})
