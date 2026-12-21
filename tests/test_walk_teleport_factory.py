"""Cross-check the shared-port factory and the full conditional output."""

from dataclasses import replace
from importlib.util import find_spec
from types import SimpleNamespace
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class TeleportFactoryTests(unittest.TestCase):
    def test_compact_physical_pages(self):
        from php.walk_stream_channels import book
        from php.walk_teleport_factory import cached_book

        expected = book(3, "T+Y")
        for _ in range(2):
            cached_book.cache_clear()
            actual = cached_book(3, "T+Y")
            self.assertEqual(actual.offsets, expected.offsets)
            self.assertEqual(actual.data, expected.data)

    def test_cached_annotated_circuit(self):
        from php.walk_stream_inputs import _circuit
        from php.walk_teleport_factory import _physical

        for name in ("T+Y", "S+NARROW", "ACCEPT"):
            for p in (1e-4, 3e-5):
                self.assertEqual(_physical(3, name, p), _circuit(3, name, p))

    def test_sparse_views_preserve_every_global_id(self):
        from php.walk_box_decoder import Boxes
        from php.walk_stream_check import stitch
        from php.walk_teleport_factory import decode_joined, factory_prefix

        slabs = factory_prefix(3, 1e-4, 97).slabs[:4]
        # Cancel two independent contributions on the shared port and
        # keep a hit from its neighbor. Include the same vertex twice
        # across the cut to exercise both sides of global adjacency.
        first, second, *rest = slabs
        n = len(first.pos) - first.outgoing
        a = replace(first, hits=(n,))
        b = replace(second, hits=(0, 1))
        slabs = (a, b, *rest)
        joined = stitch(slabs)
        dense = Boxes(joined.pos, joined.edges, period=28, trace=True)
        scales = (2, 4)
        expected = dense.decode(joined.hits, scales, prefer_count=True)
        word, left, log, view, hits = decode_joined(slabs, scales, 28, return_boxes=True)
        self.assertNotIn(n, hits)
        self.assertIn(n + 1, hits)
        self.assertEqual(joined.hits, hits)
        self.assertEqual(joined.pos, list(view.pos))
        self.assertEqual(dense.columns, tuple(view.columns))
        for k in range(len(joined.pos)):
            self.assertEqual(dense.adj[k], list(view.adj[k]))
        self.assertEqual((word, left, log), expected)
        wrong = replace(b, pos=[b.pos[1], b.pos[0], *b.pos[2:]])
        with self.assertRaisesRegex(ValueError, "handoff"):
            decode_joined((a, wrong), scales, 28)

    def test_common_prefix(self):
        from php.walk_teleport_factory import factory_prefix, decode_joined

        f = factory_prefix(3, 1e-4, 7653)
        self.assertEqual(f.rows, 35 * 56)
        self.assertEqual(len(f.slabs), 35)
        self.assertEqual(f.slabs[-1].name, "ACCEPT")
        self.assertEqual(f.slabs[-1].outgoing, 8)
        scales = (2, 4)
        self.assertGreater(f.margins(scales)["selector_slack"], 0)
        w, _, _ = decode_joined(f.slabs, scales, 28)
        self.assertEqual(f.verify_prefixes(w, scales, 28), 16)
        with self.assertRaisesRegex(ValueError, "future"):
            f.verify_prefixes(w ^ 1, scales, 28)

    def test_two_fault_handoff_negative_control(self):
        from php.walk_teleport_factory import decode_joined, factory_prefix, handoff_pair
        from php.walk_teleport_noise import model

        m = model(3, 0)
        f, draw = handoff_pair(factory_prefix(3, 0, 123), m.circuit)
        last = f.slabs[-1]
        self.assertEqual((last.hits, last.mask), ((441, 444, 450), 1))
        self.assertEqual(draw, ((2, 17), 5))
        word, left, log, _, hits = decode_joined(
            (*f.slabs, m.slab(*draw)), m.scales, m.decoder.period, return_boxes=True
        )
        self.assertEqual([u - f.offset for u in hits], [-7, -4, 17])
        self.assertFalse(left)
        self.assertEqual(log[0]["winners"], [(f.rows, 0, 1)])
        self.assertEqual(word >> (35 * 14), 5)
        # At d=3 a legal local lift can still leave a logical phase.
        self.assertEqual(word >> (34 * 14) & 16383, 33)
        self.assertEqual(f.state(word).fidelity, 0)

    def test_ideal_output_and_explicit_rejection(self):
        import numpy as np
        from php.walk_teleport_factory import factory_prefix

        f = factory_prefix(3, 0, 5)
        clean = f.state(0)
        self.assertEqual(f.physical, 0)
        self.assertTrue(clean.accepted)
        self.assertEqual(clean.probability, 1)
        self.assertAlmostEqual(clean.amplitudes[1] / clean.amplitudes[0], np.exp(1j * np.pi / 4))
        # This simulation treats unmeasured receiver bits as independent
        # fields even when the joint solve returns one huge packed word.
        self.assertEqual(clean, f.state(15 << (35 * 14)))
        rejected = f.state(1 << (32 * 14 + 10))
        self.assertFalse(rejected.accepted)
        self.assertEqual(rejected.probability, 0)
        self.assertEqual(rejected.amplitudes, ())
        self.assertIsNone(rejected.fidelity)

    def test_amplitudes_against_five_wire_state_vector(self):
        import numpy as np
        from php.walk_logical import LogicalBatch
        from php.walk_program import early_y_program
        from php.walk_teleport_factory import Prefix

        # Draw each physical and inferred packet independently. The
        # existing simulator selects adaptive S requests and samples all
        # sixteen measurement sectors. Compare every accepting output.
        rng = np.random.default_rng(314)
        n = 768
        sim = LogicalBatch(n, seed=226)
        choices = np.zeros(n, dtype=int)
        rotation, words = 0, []
        for lap in early_y_program():
            name = "T+Y" if lap.name == "T" else lap.name
            pair = rng.integers(2, size=(2, n, 14), dtype=np.uint8)
            if name != "CHECK":
                pair[:, :, 11:13] = 0
            if name in ("CHECK", "WAIT", "EXIT"):
                pair[:, :, [1, 2, 3, 4, 6, 7, 8, 9]] = 0
            words.append((pair[0] ^ pair[1]) @ (1 << np.arange(14)))
            sim.apply(name, *pair)
            if name == "T+Y":
                choices |= sim.need_s.astype(int) << rotation
                rotation += 1
        good = np.flatnonzero(sim.checks == 0)
        self.assertGreater(len(good), 20)
        for j in good:
            f = Prefix(tuple(SimpleNamespace(mask=int(p[j])) for p in words), int(choices[j]), 0)
            result = f.state(0)
            x, z = int(sim.x[j] ^ sim._true_x[j]), int(sim.z[j] ^ sim._true_z[j])
            a, b = sim._output[j]
            expected = (a, b * (-1) ** z)
            if x:
                expected = expected[::-1]
            self.assertTrue(result.accepted)
            self.assertAlmostEqual(abs(np.vdot(result.amplitudes, expected)), 1)
            self.assertAlmostEqual(result.fidelity, sim.fidelity[j])
