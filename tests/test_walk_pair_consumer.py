"""Independent cut checks of the two-lap computer consumer."""

from importlib.util import find_spec
import unittest


@unittest.skipUnless(find_spec("stim") and find_spec("numpy"), "walking dependencies")
class ConsumerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from php.walk_pair_consumer import build

        cls.arms = [build(3, j) for j in (0, 1)]

    def test_exact_compute_projection(self):
        """The concurrent factory operation cannot change compute commands."""
        from php.walk_address_parity import BASE, stages
        from php.walk_drive import Window
        from php.walk_pair_consumer import schedule

        def compute(win):
            return Window(
                joins=tuple((i - BASE, j - BASE) for i, j in win.joins if i >= BASE),
                prep={i - BASE: b for i, b in win.prep.items() if i >= BASE},
                read={i - BASE: b for i, b in win.read.items() if i >= BASE},
                load=tuple(i - BASE for i in win.load if i >= BASE),
                rounds=win.rounds,
            )

        for d in (3, 5, 7):
            for j in (0, 1):
                expected = [compute(w) for lap, group in stages(d, j) if lap > 35 for w in group]
                self.assertEqual(list(schedule(d, j)), expected)

    def test_signed_flows_and_comparisons(self):
        from php.walk_incidence import ordered_signatures
        from php.walk_pair_consumer import SELECT

        for model in self.arms:
            stats = model.verify()
            self.assertEqual(stats["flows"], 11)
            self.assertEqual(stats["rows"], 112)
            self.assertEqual(len(model.inputs), 48)
            self.assertEqual(len(model.outputs), 40)
            self.assertEqual(model.pos, sorted(model.pos, key=lambda q: q[0]))
            for centers, positions, t in (
                (model.inputs, model.pos[:48], 0),
                (model.outputs, model.pos[-40:], model.rows),
            ):
                self.assertEqual([(t, x // 2, y // 2) for x, y in centers], positions)
            sig = ordered_signatures(model.elementary())
            self.assertTrue(all(1 <= len(hits) <= 2 for hits, _ in sig))
            self.assertEqual(
                max(model.pos[v][0] for hits, mask in sig if mask & SELECT for v in hits), 1
            )

    def test_input_pauli_map(self):
        """Force every logical X and Z immediately after the input labels.

        An incoming X on the resource changes the selector only. On D4 an
        X must also be carried to the output with Zs from the installed S.
        """
        import stim
        from php.walk_stream_inputs import _samples

        for model in self.arms:
            c = model.channel
            baseline = model.annotated().without_noise()
            start = next(i for i, op in enumerate(baseline) if op.name == "TICK")
            zz = (1 << 9) | (1 << 5)
            expected_x = [17, 2, 4, 8, 16 ^ 1024 ^ (zz * model.install), 1024]
            expected_z = [32, 64, 128, 256, zz, zz]
            for axis, words in (("X", expected_x), ("Z", expected_z)):
                for i, word in enumerate(words):
                    with self.subTest(j=model.install, axis=axis, slot=i):
                        errors = stim.Circuit()
                        errors.append(axis + "_ERROR", [c.ids[q] for q in c.line(i, axis, 0)], 1.0)
                        fault = baseline[:start] + errors + baseline[start:]
                        self.assertEqual(_samples(fault, 0, 1), [((), word)])

    def test_paired_draws(self):
        from php.walk_stream_inputs import _samples

        a, b = self.arms
        stop = a.rows // 2
        n = next(i for i, p in enumerate(a.pos) if p[0] >= stop)
        self.assertEqual(a.pos[:n], b.pos[:n])
        self.assertEqual(a.channel.detectors[:n], b.channel.detectors[:n])
        samples = [_samples(model.annotated(0.001), 471, 32) for model in self.arms]
        for (u, x), (v, y) in zip(*samples, strict=True):
            self.assertEqual((x ^ y) & 1024, 0)
            self.assertEqual([i for i in u if i < n], [i for i in v if i < n])
