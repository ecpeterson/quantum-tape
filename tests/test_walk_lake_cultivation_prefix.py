"""Physical T trajectories, measured instruments and the interface to escape."""

from importlib.util import find_spec
from random import Random
import unittest
from unittest.mock import Mock


HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    import numpy as np
    import stim

    from php.walk_lake_cultivation import distinguish_syndromes
    from php.walk_lake_cultivation_install import installed
    from php.walk_lake_cultivation_prefix import (
        PrefixSampler, _clean, _measure, _project, _trajectory, sample_prefix,
    )


def encoded(a, b):
    """Independent enumeration by Z check parities and logical parity."""
    state = np.zeros(128, dtype=complex)
    for u in range(128):
        if all((u & mask).bit_count() % 2 == 0 for mask in (51, 45, 85)):
            state[u] = (a, b)[u.bit_count() % 2] / np.sqrt(8)
    return state


@unittest.skipUnless(HAVE, "walking dependencies")
class PrefixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        i = installed()
        cls.sampler = PrefixSampler(i.body, i.coords)

    def test_all_syndrome_labels_and_logical_phase(self):
        target = (0.6, 0.8j)
        data = encoded(*target)
        rng = Random(49)
        for x in range(8):
            for z in range(8):
                v = data.copy()
                if z < 7:
                    v[np.arange(128) & (1 << z) != 0] *= -1
                if x < 7:
                    v = v[np.arange(128) ^ (1 << x)]
                labels, amplitudes = _project(v, rng)
                self.assertEqual([q for q, p in enumerate(labels) if p in "XY"], [x] if x < 7 else [])
                self.assertEqual([q for q, p in enumerate(labels) if p in "ZY"], [z] if z < 7 else [])
                np.testing.assert_allclose(amplitudes, target, atol=1e-12)

    def test_installed_escape_distinguishes_all_sectors(self):
        # distinguish_syndromes injects its probes just before the first
        # TICK. Remove the earlier ticks so they land at our actual cut.
        i = installed()
        _, cut = [k for k, op in enumerate(i.body) if op.name == "TICK" and op.tag == "Check T"]
        proxy = stim.Circuit()
        for op in i.body[:cut]:
            if op.name != "TICK":
                proxy.append(op)
        proxy += i.body[cut:]
        self.assertEqual(distinguish_syndromes(proxy, i.coords), [1, 32, 64])
        # The remaining unmeasured ancillary site is never touched again.
        spectator = next(q for q, xy in i.coords.items() if xy == (6, 14))
        self.assertFalse(any(t.is_qubit_target and t.value == spectator
                             for op in i.body[cut:] for t in op.targets_copy()))

    def test_entangled_spectator_must_be_traced_out(self):
        state = np.concatenate((0.6 * encoded(1, 0), 0.8 * encoded(0, 1)))
        for draw, logical in [(0.35, (1, 0)), (0.37, (0, 1))]:
            rng = Mock()
            rng.random.return_value = draw
            labels, amplitudes = _project(state, rng)
            self.assertEqual(labels, ("I",) * 7)
            np.testing.assert_allclose(amplitudes, logical, atol=1e-12)

    def test_measurement_of_bell_pair(self):
        for x_basis in (False, True):
            for bit in (0, 1):
                state = np.array([1, 0, 0, 1], dtype=complex) / np.sqrt(2)
                rng = Mock()
                rng.random.return_value = 0.25 + bit / 2
                self.assertEqual(_measure(state, 2, x_basis, rng), bit)
                target = np.eye(2)[bit] if not x_basis else np.array([1, (-1)**bit]) / np.sqrt(2)
                np.testing.assert_allclose(state, [*target, 0, 0], atol=1e-12)

    def test_clean_shortcut_matches_physical_trajectory_and_injected_strike(self):
        i = installed()
        shot = sample_prefix(i.body, i.coords, 0, Random(9))
        reports, paulis, amps = _trajectory(self.sampler.gates, {}, Random(9))
        self.assertEqual((reports, paulis, shot.faults), ((0,) * 15, ("I",) * 7, 0))
        self.assertEqual((shot.reports, shot.paulis), (reports, paulis))
        np.testing.assert_allclose(shot.amplitudes, amps, atol=1e-12)
        np.testing.assert_allclose(amps, (1 / np.sqrt(2), (1 + 1j) / 2), atol=1e-12)
        with self.assertRaisesRegex(ValueError, "deterministic"):
            _clean(())
        strike = self.sampler.sample(0, Random(9), strike=True)
        self.assertEqual(strike.faults, 1)
        self.assertEqual(strike.reports, tuple(int(k in (8, 10)) for k in range(15)))

    def test_report_error_does_not_change_collapse(self):
        gates = self.sampler.gates
        k = next(k for k, g in enumerate(gates) if g[0] == "MX")
        bits, paulis, amps = _trajectory(gates, {k: "Z"}, Random(9))
        self.assertEqual(bits, (1,) + (0,) * 14)
        self.assertEqual(paulis, self.sampler.clean.paulis)
        np.testing.assert_allclose(amps, self.sampler.clean.amplitudes, atol=1e-12)

    def test_nonclifford_sector_split_and_unheralded_logical(self):
        gates = self.sampler.gates
        # A transversal T followed by X and later T dagger. Two
        # equiprobable syndromes survive identical prefix reports.
        k = gates.index(("S_DAG", 1, None))
        for draw, label in [(0.49, "X"), (0.51, "Y")]:
            rng = Mock()
            rng.random.return_value = draw
            bits, paulis, amps = _trajectory(gates, {k: "X"}, rng)
            self.assertEqual(bits, (0,) * 15)
            self.assertEqual(paulis, (label,) + ("I",) * 6)
            self.assertAlmostEqual(abs(np.vdot(amps, self.sampler.clean.amplitudes)), 1)
        # Logical Z after the final rotation must survive unnoticed.
        errors = {gates.index(("S", 1 << q, None)): "Z" for q in (1, 4, 6)}
        bits, paulis, amps = _trajectory(gates, errors, Random(9))
        self.assertEqual((bits, paulis), ((0,) * 15, ("I",) * 7))
        self.assertAlmostEqual(abs(np.vdot(amps, self.sampler.clean.amplitudes)), 0)

    def test_active_and_idle_channels(self):
        for p, idle, count in ((1, 0, 145), (0, 1, 242), (1, 1, 387)):
            shot = self.sampler.sample(p, Random(0), idle=idle)
            self.assertEqual(shot.faults, count)
            self.assertEqual(len(shot.reports), 15)
            self.assertAlmostEqual(np.linalg.norm(shot.amplitudes), 1)
        for p, idle in ((0, -0.1), (1.1, 0), (float("nan"), 0)):
            with self.assertRaises(ValueError):
                self.sampler.sample(p, Random(9), idle=idle)
