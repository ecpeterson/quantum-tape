"""Physical clocks and logical invariants for the packed forward schedules."""

import unittest
from collections import Counter
from functools import partial
from importlib.util import find_spec
from itertools import pairwise
from unittest.mock import patch

HAVE = all(find_spec(m) for m in ("stim", "numpy", "pymatching"))
if HAVE:
    from php import walk_lake_flow_check as flows
    from php.walk_lake_channel import meter, wire
    from php.walk_lake_flyby import _FlybyRun
    from php.walk_lake_gallery import compile_examples
    from php.walk_lake_machine import columns, inputs, steps
    from php.walk_lake_sources import SourceShot, rounds


def clean(d, kind, *_, **kwargs):
    return [SourceShot(rounds(d, kind), (), 0, 0, (), 0, 0, ())]


@unittest.skipUnless(HAVE, "walking dependencies")
class FastTiming(unittest.TestCase):
    def test_signed_columns_and_charts(self):
        # The X stabilizers at a cold start are gauge. The fast prefetched
        # sign columns are the identity map, just like a HOLD, after birth.
        with (
            patch.object(flows, "columns", partial(columns, packed=True)),
            patch.object(flows, "steps", partial(steps, packed=True)),
        ):
            self.assertEqual(flows.audit()["disjoint_pairs"], 544)
            self.assertEqual(flows._fused(flows._template("HOLD", Counter())), 32)
        for name in ("DUMP+NARROW", "S+NARROW"):
            def wires(packed):
                timeline = {}
                for layer in steps(name, packed=packed):
                    touched = [q for op in layer for q in op[2:]]
                    self.assertEqual(len(set(touched)), len(touched))
                    for op in layer:
                        for q in op[2:]:
                            timeline.setdefault(q, []).append(op)
                return timeline
            self.assertEqual(wires(True), wires(False))

    def test_all_physical_cuts(self):
        # Include the old standalone NARROW as an extra reservation even
        # though block 1 of the accelerated machine now only issues HOLD.
        cases = [(a, b, None) for a, b in flows.parallel_pairs()]
        cases += [("INIT", "FIX0", 0), ("INIT", "FIX0", 1), ("INIT", "TAKE", None)]
        self.assertEqual(len(cases), 544)
        with patch("php.walk_lake_pair.sample", clean):
            for d in (7, 17):
                for timing in ("fast", "short"):
                    for left, right, choice in cases:
                        with self.subTest(d=d, timing=timing, left=left, right=right, choice=choice):
                            self.check_block(d, timing, left, right, choice)

    def check_block(self, d, timing, left, right, choice):
        sim = _FlybyRun(reverse=False, d=d, p=0, timing=timing)
        c = sim.ch
        for slot in (*inputs(left), *inputs(right)):
            if slot not in c.active:
                c.prep(slot)
        incoming = len(c.geo.life)
        readings = []
        read = c.readings

        def observe(masks):
            readings.append((c.t, set(masks)))
            return read(masks)

        c.readings = observe
        sim.block(left, right, choose=None if choice is None else lambda _: choice)
        h, b, pitch = c.h, c.cal.drain, 2 * (d+1)
        self.assertGreater(h // 2, b)
        # On each connected chart, openings still get the full preparation
        # and merged intervals. Only a split can precede another cut by G.
        for i, life in enumerate(c.geo.life):
            # Already live inputs have no new physical birth at block entry.
            events = [] if i < incoming else [(life.birth, "birth")]
            for joint in c.links:
                if i in (joint.a, joint.b):
                    events.extend([(joint.start, "join"), (joint.stop, "split")])
            events.append((life.end if life.end is not None else c.t, "read" if life.end else "packet"))
            for (t, kind), (u, next_kind) in pairwise(sorted(events)):
                if kind == "join":
                    self.assertEqual(next_kind, "split")
                    self.assertEqual(u - t, pitch if sim.aperture and t == sim.aperture.start else h)
                else:
                    shorter = (timing == "short" and kind == "split" and next_kind != "packet"
                               and (not sim.aperture or t != sim.aperture.stop))
                    self.assertGreaterEqual(u - t, h // 2 if shorter else h)
            if life.end is not None:
                mask = (wire(i, 0) | wire(i, 1)) if life.read == "Y" else wire(i, "ZX".index(life.read))
                self.assertTrue(any(t >= life.end + h and mask in m for t, m in readings))
        for j in c.links:
            # Scalar sign is sampled after all the delayed links close.
            delay = next(t - j.stop for t, bits in readings if t >= j.stop and meter(j) in bits)
            self.assertIn(delay, (h, h // 2))
            if j == sim.aperture:
                self.assertEqual(delay, h)
            if timing == "fast" and delay < h:
                self.assertTrue(any(q.end == j.stop + h for q in c.geo.life))
            # A packet snapshot needs more clearance than a scalar meter.
            self.assertGreaterEqual(c.t - j.stop, h)
        for source in c.sources:
            self.assertLessEqual(source["rounds"], pitch)
            self.assertEqual(c.geo.life[source["i"]].birth, source["t"])

    def test_optimized_jobs(self):
        for timing, expected in (
            ("fast", (4032, 288288, 310688, 375536, 183792, 9184)),
            ("short", (3696, 278320, 298592, 355936, 174720, None)),
        ):
            images = compile_examples(optimized=True)
            names = ("direct-raw", "direct-factory", "conditional", "reuse", "handoff", "direct-cultivated")
            self.assertEqual(set(names), images.keys())
            for name, seed, target in zip(names, (29, 1, 1, 3, 4, 1), expected, strict=True):
                with self.subTest(name=name, timing=timing):
                    sim = _FlybyRun(reverse=False, p=0, timing=timing, seed=seed, input_label=5)
                    if target is None:
                        with self.assertRaisesRegex(ValueError, "cultivation needs a cold d=7 fast forward port"):
                            sim.execute_sequence(images[name])
                        continue
                    result = sim.execute_sequence(images[name], strikes=(0,) if seed == 1 else ())
                    self.assertTrue(result["released"])
                    self.assertEqual(sim.ch.terminal_tick, target)
                    if name == "direct-cultivated":
                        self.assertEqual([a["syndrome"].bit_count() for a in sim.attempts], [7, 0])
                    elif seed == 1:
                        self.assertEqual([a["syndrome"] for a in sim.attempts], [3, 0])
                    if name == "reuse":
                        self.assertEqual(result["readout"]["value"], 5)
                    else:
                        self.assertEqual(result["residual"], 0)
