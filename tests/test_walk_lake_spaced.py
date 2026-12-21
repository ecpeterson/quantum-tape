"""Spaced surgery windows stay in lockstep with the physical tapes."""

import unittest
from collections import Counter
from importlib.util import find_spec

HAVE = all(find_spec(x) for x in ("stim", "numpy", "pymatching"))


@unittest.skipUnless(HAVE, "walking dependencies")
class SpacedTests(unittest.TestCase):
    def test_timings_and_slots(self):
        from php.walk_lake_spaced import windows
        from php.walk_route import windows as packed

        original = list(packed(7, "NARROW"))
        for hold, gap, pad, laps in (
            (18, 18, 0, 3),
            (18, 21, 0, 3),
            (18, 24, 0, 3),
            (18, 18, 9, 3),
            (42, 42, 0, 6),
            (42, 42, 21, 6),
        ):
            with self.subTest(hold=hold, gap=gap, pad=pad):
                t, joins, prep, read = 0, [], [], []
                live = set(range(5))
                for win in windows(7, hold, gap, pad):
                    self.assertGreater(win.rounds, 0)
                    self.assertTrue(live.isdisjoint(win.prep))
                    live.update(win.prep)
                    if win.prep:
                        prep.append((t, win.prep))
                    if win.joins:
                        joins.append((t, win.joins))
                        self.assertEqual(win.rounds, hold)
                        self.assertTrue(all({a, b} <= live for a, b in win.joins))
                    t += win.rounds
                    if win.read:
                        read.append((t, win.read))
                        self.assertTrue(win.read.keys() <= live)
                        live.difference_update(win.read)
                self.assertEqual(t, 112 * laps)
                self.assertEqual(live, set(range(5)))
                start = joins[0][0]
                times = [start + i * (hold + gap) for i in range(7)]
                self.assertGreaterEqual(start - pad, 21)
                self.assertGreaterEqual(t - times[-1], max(42, hold + pad + 21))
                self.assertEqual(
                    joins, [(s, w.joins) for s, w in zip(times, original, strict=True)]
                )
                self.assertEqual(
                    prep,
                    [
                        (s - pad, w.prep)
                        for s, w in zip(times, original, strict=True)
                        if w.prep
                    ],
                )
                self.assertEqual(
                    read,
                    [
                        (s + hold + pad, w.read)
                        for s, w in zip(times, original, strict=True)
                        if w.read
                    ],
                )

    def test_physical_layers_match_drive(self):
        from php.walk_drive import Drive
        from php.walk_lake_spaced import circuit, windows

        for cfg in ((3, 3, 2, 1), (3, 4, 4, 0)):
            drive = Drive(3, slots=7, live=range(5))
            start = drive.physical
            c = circuit(*cfg).without_noise()
            layers = []
            for op in c:
                if op.name == "TICK":
                    layers.append([])
                elif op.name == "CX":
                    ids = [q.value for q in op.targets_copy()]
                    layers[-1].extend(zip(ids[::2], ids[1::2], strict=True))
                elif op.name in ("R", "RX", "M", "MX"):
                    layers[-1].extend(
                        (q.value, op.name[1:] or "Z") for q in op.targets_copy()
                    )
            for win in windows(*cfg):
                for frame in drive.run(win):
                    frame.check(drive.width, drive.height)
                    k = 6 * frame.t
                    for i, ops in ((k, frame.step.reset), (k + 5, frame.step.measure)):
                        self.assertCountEqual(
                            layers[i], [(drive.ids[q], b) for q, b in ops.items()]
                        )
                    for i, gates in enumerate(frame.step.cx, k + 1):
                        self.assertCountEqual(
                            layers[i], [(drive.ids[a], drive.ids[b]) for a, b in gates]
                        )
            self.assertEqual(c.num_ticks, drive.t * 6)
            self.assertEqual(drive.physical, start)
            self.assertEqual(c.num_observables, 10)

    def test_scored_ports_and_intact_signatures(self):
        from php.walk_lake_spaced import circuit, sheet, single_faults

        cfg = (3, 3, 2, 1)
        g = sheet(*cfg)
        c = circuit(*cfg)
        self.assertEqual(g.nt * 6, c.num_ticks)
        self.assertEqual(len(g.pos), c.num_detectors)
        self.assertEqual(len(g.incoming), 40)
        self.assertEqual(g.incoming, g.outgoing)
        self.assertEqual(g.pos[g.n :], [(g.nt, x // 2, y // 2) for x, y in g.outgoing])
        self.assertEqual((g.ambiguous, g.silent), (0, ()))
        self.assertEqual(
            len(
                c.detector_error_model(decompose_errors=True).shortest_graphlike_error()
            ),
            3,
        )
        actual = list(single_faults(*cfg))
        self.assertEqual(
            Counter(len(h) for h, _ in actual), {1: 4980, 2: 22354, 3: 24728, 4: 17719}
        )
        self.assertEqual(sum(h[0] < len(g.incoming) for h, _ in actual), 540)
        self.assertEqual(sum(h[-1] >= g.n for h, _ in actual), 540)
        self.assertEqual(sum(m.bit_count() > 1 for _, m in actual), 4291)

    def test_rates_preserve_signed_record(self):
        from php.walk_lake_spaced import circuit

        cfg = (3, 3, 2, 1)
        clean = circuit(*cfg, p=0, idle=0)
        self.assertFalse(
            clean.compile_detector_sampler(seed=3)
            .sample(4, append_observables=True)
            .any()
        )
        noisy = circuit(*cfg, p=1e-5, idle=1e-6)
        self.assertEqual(clean.without_noise(), noisy.without_noise())
        rates = {op.name: op.gate_args_copy() for op in noisy}
        for name in ("M", "MX", "X_ERROR", "Z_ERROR", "DEPOLARIZE2"):
            self.assertEqual(rates[name], [1e-5])
        self.assertEqual(rates["DEPOLARIZE1"], [1e-6])

    def test_invalid_requests(self):
        from php.walk_lake_spaced import circuit, windows

        for cfg in ((4,), (3, 0), (3, 4, -1), (3, 4, 3, 2), (3, 4, 3, -1)):
            with self.assertRaises(ValueError):
                windows(*cfg)
        for kwargs in ({"p": 0.2}, {"idle": -0.1}):
            with self.assertRaises(ValueError):
                circuit(3, **kwargs)
