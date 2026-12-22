"""From physical T gates to a corrected program branch on a moving strip."""
from dataclasses import replace
from importlib.util import find_spec
import unittest
from unittest.mock import patch

from php.walk_lake_gallery import compile_examples
from php.walk_lake_program import (
    Clifford, TakeT, compile_parity_t, pack_sequence, unpack_sequence,
)

HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_lake_auto_t import branch_score
    from php.walk_lake_cultivation_source import Source, decode
    from php.walk_lake_flyby import _FlybyRun


def direct(supply="cultivated", limit=3, inverse=False):
    ops = compile_parity_t(supply=supply, limit=limit, inverse=inverse, direct=True)
    return pack_sequence(op.to_bytes() for op in ops)


class SupplyTests(unittest.TestCase):
    def test_old_bytes_and_new_packets(self):
        examples = compile_examples()
        self.assertEqual(direct("raw"), examples["direct-raw"])
        self.assertEqual(direct("distilled"), examples["direct-factory"])
        for k in range(1, 4):
            w = direct(limit=k)
            self.assertEqual(len(w), 15)
            self.assertEqual(w[1], 0xe3 + k)
            self.assertEqual(unpack_sequence(w)[0], TakeT(k, "cultivated"))
            self.assertEqual(w[3:-4], examples["direct-factory"][3:-4])

    def test_unsafe_acquisition_and_invalid_sources(self):
        with self.assertRaises(ValueError):
            pack_sequence([Clifford((("CX", 0, 1),)).to_bytes(), TakeT(2, "cultivated").to_bytes()])
        with self.assertRaises(ValueError):
            compile_parity_t(supply="typo")
        with self.assertRaises(ValueError):
            compile_parity_t(supply="cultivated", raw=True)


@unittest.skipUnless(HAVE, "walking dependencies")
class LiveTests(unittest.TestCase):
    def test_report_interface(self):
        src = Source(7)
        seen = set()
        for _ in range(64):
            trial = src.sample(0)
            readout = decode(trial.reports)
            self.assertTrue(readout.accepted)
            self.assertEqual((readout.frame, readout.face),
                             (trial.physical_frame, trial.physical_face))
            seen.add(readout.frame)
        self.assertEqual(seen, set(range(4)))
        struck = src.sample(0, strike=True)
        self.assertFalse(decode(struck.reports).accepted)
        with self.assertRaises(ValueError):
            struck.cut(decode(struck.reports))

    def test_accepted_cut_has_real_syndromes(self):
        sim = _FlybyRun(reverse=False, seed=1023, p=3e-5)
        r = sim.execute_sequence(direct())
        self.assertTrue(r["released"])
        first = sim.ch.sources[0]
        self.assertEqual(first["t"], 128)
        self.assertEqual(set(first["raw_checks"]) ^ set(first["correct_checks"]),
                         {(6, 10), (6, 12), (8, 10), (8, 12)})
        self.assertEqual((sim.aperture.start, r["terminal_tick"]), (2080, 9184))
        self.assertEqual(r["residual"], 0)
        self.assertLess(branch_score(sim, meter_bits=4)["max_entry_error"], 1e-12)

    def test_retries_never_prepare_over_the_data(self):
        for limit in (1, 2):
            sim = _FlybyRun(reverse=False, p=0)
            sim.ch.add_idle_fault(127, "D0", (2, 2), "Z")
            r = sim.execute_sequence(direct(limit=limit, inverse=True), strikes=(0,))
            self.assertTrue(r["attempts"][0]["syndrome"])
            self.assertFalse(r["rejected"])
            self.assertEqual(r["released"], limit == 2)
            self.assertEqual(r["terminal_tick"], 128 if limit == 1 else 9184)
            if limit == 1:
                self.assertTrue(r["exhausted"])
                self.assertFalse(sim.ch.sources or sim.ch.links or sim.steps)
            else:
                self.assertEqual(sim.ch.sources[0]["t"], 256)
                self.assertIsNone(sim.prepared)
                self.assertLess(branch_score(sim, meter_bits=4, inverse=True)["max_entry_error"], 1e-12)

    def test_hidden_amplitude_is_not_corrected_by_fiat(self):
        # Keep every report and Pauli lane fixed, replace T by ZT.
        sample = Source.sample

        def corrupted(src, *args, **kwargs):
            shot = sample(src, *args, **kwargs)
            a, b = shot.amplitudes
            return replace(shot, amplitudes=(a, -b))

        sim = _FlybyRun(reverse=False, p=0)
        with patch.object(Source, "sample", corrupted):
            r = sim.execute_sequence(direct())
        self.assertTrue(r["released"])
        self.assertEqual(r["residual"], 0)
        self.assertGreater(branch_score(sim, meter_bits=4)["max_entry_error"], 0.2)

    def test_follow_with_cold_distillation(self):
        import numpy as np

        ops = (*compile_parity_t(supply="cultivated", direct=True),
               *compile_parity_t(supply="distilled", direct=True, inverse=True))
        sim = _FlybyRun(reverse=False, p=0)
        result = sim.execute_sequence(pack_sequence(op.to_bytes() for op in ops))
        self.assertTrue(result["released"])
        self.assertFalse(result["requests"][4]["prefetched"])
        op = sim.evolution.corrected_operator()[:, :8]
        self.assertAlmostEqual(abs(op[0, 0]), 1 / 16)
        np.testing.assert_allclose(op, np.eye(32, 8) * op[0, 0], atol=1e-12)

    def test_requires_matching_installation(self):
        for kw in (dict(reverse=True), dict(reverse=False, d=9), dict(reverse=False, timing="short")):
            with self.assertRaisesRegex(ValueError, "cold d=7"):
                _FlybyRun(**kw).execute_sequence(direct())
