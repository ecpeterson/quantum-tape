"""Check the reference sampler, single changes and interpretation of failures."""

import json
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which

HAVE = find_spec("numpy")
if HAVE:
    import numpy as np

    from php.walk_lake import bits, differences, evaluate, interval

WALK = HAVE and find_spec("stim") and find_spec("pymatching")
if WALK:
    from php.walk_lake_path import density, equivalent, grid_graph, physical


@unittest.skipUnless(HAVE, "needs numpy")
class Sampling(unittest.TestCase):
    def test_differences_match_accumulated_frame(self):
        rng = np.random.default_rng(456)
        h = bits(rng, 0.17, (66, 6, 5, 5))
        v = bits(rng, 0.17, (66, 6, 4, 4))
        m = bits(rng, 0.17, (66, 5, 4, 5))
        phi, ans = differences(h, v, m)
        x = np.zeros_like(h[:, 0])
        y = np.zeros_like(v[:, 0])
        previous = np.zeros_like(m[:, 0])
        for t in range(6):
            x ^= h[:, t]
            y ^= v[:, t]
            actual = x[:, :-1] ^ x[:, 1:]
            actual[:, :, :-1] ^= y
            actual[:, :, 1:] ^= y
            if t < 5:
                actual ^= m[:, t]
            np.testing.assert_array_equal(phi[:, t], actual ^ previous)
            previous = actual
        np.testing.assert_array_equal(ans, np.logical_xor.reduce(x[:, -1], axis=-1))
        self.assertFalse(bits(rng, 0, (20,)).any())
        self.assertTrue(bits(rng, 1, (20,)).all())

    def test_published_reconstruction(self):
        ref = json.loads(
            (Path(__file__).resolve().parents[1] / "docs/walk-figure16.json").read_text()
        )
        self.assertEqual(len(ref["rows"]), 65)
        for row in ref["rows"]:
            f, n = row["inferred_failures"], row["inferred_shots"]
            self.assertAlmostEqual(f / n, row["figure"], places=8)
            np.testing.assert_allclose(interval(f, n), [row["low"], row["high"]], rtol=1e-6)

    @unittest.skipUnless(which("c++"), "needs C++17")
    def test_unfinished_is_a_failure_regardless_of_sign(self):
        from unittest.mock import patch

        with patch(
            "php.walk_lake.decode",
            return_value=(np.array([0, 1, 0, 1], bool), np.array([0, 0, 1, 1], bool)),
        ):
            row = evaluate(lambda n: (np.zeros((n, 1, 2, 2), bool), np.zeros(n, bool)), 4, 1)
        self.assertEqual((row["wrong"], row["residual"], row["failed"]), (1, 2, 3))


@unittest.skipUnless(WALK, "needs optional walk packages")
class Changes(unittest.TestCase):
    def test_intermediate_channels(self):
        counts = {}
        for stage in ("no_final", "readout", "resets", "ancillas", "cx", "idle"):
            exp = physical(5, 0.003, stage)
            ops = [op.name for op in exp.circuit if op.gate_args_copy()]
            counts[stage] = [
                ops.count(k)
                for k in ("X_ERROR", "Z_ERROR", "MPAD", "M", "DEPOLARIZE2", "DEPOLARIZE1")
            ]
        self.assertEqual(counts["no_final"], [5, 0, 5, 0, 0, 0])
        self.assertEqual(counts["readout"], [5, 0, 0, 5, 0, 0])
        self.assertEqual(counts["resets"], [10, 5, 0, 5, 0, 0])
        self.assertEqual(counts["ancillas"], [5, 5, 0, 5, 0, 0])
        self.assertEqual(counts["cx"], [5, 5, 0, 5, 20, 0])
        self.assertGreater(counts["idle"][5], 0)

    def test_density_matching(self):
        for d in (3, 7):
            target = density(physical(d, 0.003, "idle"))
            q = equivalent(d, target)
            self.assertGreater(q, 0.003)
            self.assertAlmostEqual(density(physical(d, q, "no_final")), target, places=12)

    def test_reference_matching_handles_all_single_errors(self):
        d, h = 5, 3
        graph = grid_graph(d, h, 0.01)
        hsh, vsh, msh = (d + 1, d, h), (d + 1, d - 1, h - 1), (d, d - 1, h)
        a, b, c = [int(np.prod(shape)) for shape in (hsh, vsh, msh)]
        n = a + b + c
        inputs = [
            part.reshape(n, *shape)
            for part, shape in zip(
                np.split(np.eye(n, dtype=bool), [a, a + b], axis=1), (hsh, vsh, msh)
            )
        ]
        phi, obs = differences(*inputs)
        np.testing.assert_array_equal(graph.decode_batch(phi.reshape(n, -1))[:, 0], obs)

    def test_interpolation_ends_at_physical_rotated_graph(self):
        from php.walk_lake_geometry import interpolate
        from tests.test_walk_bridge import _combine, _phenom

        for d in (5, 7):
            h = (d + 1) // 2
            shapes = [(d + 1, d, h), (d + 1, d - 1, h - 1), (d, d - 1, h), (d + 1, 2, h - 1)]
            sizes = np.array([np.prod(s) for s in shapes])
            n = sizes.sum()
            blocks = np.split(np.eye(n, dtype=bool), sizes.cumsum()[:-1], axis=1)
            variants = list(interpolate(*(x.reshape(n, *s) for x, s in zip(blocks, shapes))))
            model = {}
            phi, truth = variants[-1]
            for event, obs in zip(phi, truth):
                _combine(model, np.flatnonzero(event), obs, 0.003)
            self.assertEqual(model, _phenom(d, d, 0.003))
            self.assertEqual(
                [np.count_nonzero(a.reshape(n, -1).any(1)) for a, b in variants][1:4],
                [d * d * (d + 1) + d * (d - 1) * h - (d + 1) * 2 * (h - 1)] * 3,
            )
