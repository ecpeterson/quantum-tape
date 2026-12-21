"""Physical seed growth on D4, including silent raw source failures."""

import unittest
from importlib.util import find_spec
from itertools import product
from shutil import which
from tempfile import TemporaryDirectory
from unittest.mock import patch

HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))
if HAVE:
    import numpy as np

    from php.walk_lake_pair import Run
    from php.walk_lake_program import (
        Measure,
        compile_auto_t,
        compile_parity_t,
        pack_sequence,
    )
    from php.walk_lake_rtl import RTLRun, compile_rtl
    from php.walk_lake_sources import SourceShot

    MAGIC = np.array([1, np.exp(1j * np.pi / 4)]) / np.sqrt(2)


@unittest.skipUnless(HAVE, "walking dependencies")
class RawLaunchTests(unittest.TestCase):
    def test_both_source_lanes_survive_the_cut(self):
        # X and Z are independently observable on a T state. A Y+
        # launcher's X XOR Z shortcut would silently lose the XZ case.
        for actual, estimated in product(range(4), repeat=2):
            with self.subTest(actual=actual, estimated=estimated):
                shot = SourceShot(
                    8,
                    (),
                    actual & 1,
                    actual >> 1,
                    (),
                    estimated & 1,
                    estimated >> 1,
                    (),
                )
                sim = Run(p=0)
                with patch("php.walk_lake_pair.sample", return_value=[shot]):
                    result = sim.execute(request=Measure(4, reset="T").to_bytes())
                diff = actual ^ estimated
                self.assertEqual(result["residual"], (diff & 1) << 4 | (diff >> 1) << 9)
                state = MAGIC * [1, (-1) ** (diff >> 1)]
                if diff & 1:
                    state = state[::-1]
                self.assert_state(sim, np.kron(np.outer(state, [1, 0]), np.eye(16)))

    def assert_state(self, sim, expected):
        actual = sim.evolution.corrected_operator()
        phase = np.vdot(expected, actual) / np.vdot(expected, expected)
        self.assertAlmostEqual(abs(phase), 1)
        np.testing.assert_allclose(actual, phase * expected, rtol=0, atol=1e-12)

    def test_one_seed_strike_passes_to_the_target(self):
        # Both circuits accept a bad raw seed. Its Z reaches the output.
        cx = (Measure(4, reset="T", dest=3), *compile_auto_t()[1:])
        cases = ((cx, 2), (compile_parity_t(raw=True), 8))
        for (job, scale), strike in product(cases, (False, True)):
            program = pack_sequence(q.to_bytes() for q in job)
            sim = Run(p=0)
            r = sim.execute_sequence(program, strikes=(0,) if strike else ())
            self.assertTrue(r["released"])
            self.assertFalse(r["attempts"])
            self.assertEqual(r["residual"], int(strike) << 7)
            self.assertEqual([s["kind"] for s in sim.ch.sources], ["T", "Y"])
            # Retain the two spectators and all scratch output rows.
            expected = np.zeros((32, 32), dtype=complex)
            expected[:8, :8] = np.eye(8) / scale
            expected[4:8] *= (-1 if strike else 1) * np.exp(1j * np.pi / 4)
            self.assert_state(sim, expected)

    @unittest.skipUnless(which("iverilog") and which("vvp"), "Icarus required")
    def test_protected_read_and_raw_launch(self):
        with TemporaryDirectory() as tmp:
            exe = compile_rtl(protected=True, build=tmp)
            for strike in (False, True):
                sim = RTLRun(
                    p=0,
                    input_label=16,
                    protected=True,
                    executable=exe,
                    delay_meters=True,
                )
                result = sim.execute_sequence(
                    [Measure(4, reset="T").to_bytes()], strikes=(0,) if strike else ()
                )
                self.assertTrue(result["released"])
                self.assertEqual(result["terminal_tick"], 1344)
                self.assertEqual(result["mid"], 1)
                self.assertFalse(result["attempts"])
                self.assertEqual(len(sim.steps), 1)
                (shot,) = sim.ch.sources
                self.assertEqual((shot["kind"], shot["rounds"]), ("T", 8))
                self.assertEqual(shot["raw_z"], strike)
                self.assertEqual(shot["internal"], ())
                self.assertEqual(shot["correct_z"], 0)
                self.assertEqual(result["residual"], int(strike) << 9)
                state = MAGIC * [1, -1 if strike else 1]
                self.assert_state(sim, np.kron(np.outer(state, [0, 1]), np.eye(16)))
