"""Adaptive source errors, branches and the distinction between release and success."""

import unittest
from collections import Counter
from fractions import Fraction
from importlib.util import find_spec
from itertools import pairwise, product
from unittest.mock import patch

HAVE = all(find_spec(name) for name in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_factory_theory import MASKS, phase_only
    from php.walk_lake_adaptive import (
        ccz_masks,
        ccz_phase_only,
        factory,
        initial_gauges,
    )
    from php.walk_lake_channel import meter, wire
    from php.walk_lake_flow_check import parallel_pairs
    from php.walk_lake_machine import inputs
    from php.walk_lake_pair import Run
    from php.walk_lake_program import Image, Measure, compile_ccz
    from php.walk_lake_sources import SourceShot, rounds, sample


@unittest.skipUnless(HAVE, "walking dependencies")
class AdaptiveTests(unittest.TestCase):
    def test_initial_gauge_and_source_maps(self):
        self.assertEqual(initial_gauges(), 512)
        self.assertEqual(factory(), {3: 35, 5: 168})

    def test_live_layer_guards(self):
        # Exercise Run.block and Channel.join, including coissue and padding.
        # Only source sampling is stubbed. Its two durations are the real ones.
        def clean(d, kind, *_, **kw):
            return [SourceShot(rounds(d, kind), (), 0, 0, (), 0, 0, ())]

        with patch("php.walk_lake_pair.sample", clean):
            for d in (7, 19):
                for left, right in parallel_pairs():
                    with self.subTest(d=d, left=left, right=right):
                        self._check_block(d, left, right)
                for j in (0, 1):
                    self._check_block(d, "INIT", "FIX0", choice=j)
                self._check_block(d, "INIT", "TAKE")

    def _check_block(self, d, left, right, choice=None):
        run = Run(d=d, p=0)
        ch = run.ch
        for q in (*inputs(left), *inputs(right)):
            if q not in ch.active:
                ch.prep(q)
        times = []
        original = ch.readings

        def observe(masks):
            times.append((ch.t, set(masks)))
            return original(masks)

        ch.readings = observe
        run.block(left, right, choose=None if choice is None else lambda zz: choice)
        if isinstance(right, Measure) or right == "TAKE":
            slot = f"D{right.wire}" if isinstance(right, Measure) else "D4"
            old, new = [life for life in ch.geo.life if life.slot == slot]
            self.assertEqual(
                old.read, right.basis if isinstance(right, Measure) else "Z"
            )
            if (
                isinstance(right, Measure)
                and right.basis in "XY"
                and right.reset == "Z"
            ):
                self.assertEqual(
                    new.birth - old.end, (2 * d + 2) if right.basis == "Y" else 0
                )
            else:
                self.assertGreaterEqual(new.birth - old.end, ch.h)
            self.assertIsNone(new.end)
            if right == "TAKE":
                self.assertEqual(run.steps[-1]["left"], "INIT+NARROW")
                self.assertTrue(set(inputs("HOLD")).issubset(ch.active))
                self.assertNotIn("D5", ch.active)
            elif right.reset in ("Y", "T"):
                self.assertEqual(new.birth - old.end, 2 * ch.h)
                self.assertEqual(ch.sources[0]["i"], ch.active[slot])
                self.assertEqual(ch.sources[0]["kind"], right.reset)
        # The last real switch must also precede the cut by a full slot.
        events = {0, ch.t}
        for i, life in enumerate(ch.geo.life):
            if i in ch.spare_until:
                # Disconnected, fresh chart in a free V bank. Group the
                # physical reuse with the cut at the start of this guard.
                (before,) = [
                    v
                    for v in ch.geo.life
                    if v.slot == life.slot
                    and v.end is not None
                    and 0 <= life.birth - v.end < ch.h
                ]
                self.assertIn(before.read, "XY")
                self.assertIn(life.birth - before.end, (0, 2 * d + 2))
                self.assertEqual(ch.spare_until[i], life.birth + ch.h)
                self.assertTrue(
                    all(
                        c.a != i and c.b != i
                        for c in ch.links
                        if c.start < life.birth + ch.h
                    )
                )
                self.assertGreaterEqual(ch.t - life.birth, ch.h)
            else:
                events.add(life.birth)
            if life.end is not None:
                events.add(life.end)
                bit = (
                    (wire(i, 0) | wire(i, 1))
                    if life.read == "Y"
                    else wire(i, "ZX".index(life.read))
                )
                drain = next(
                    (
                        until
                        for j, until in ch.spare_until.items()
                        if ch.geo.life[j].slot == life.slot
                        and 0 <= ch.geo.life[j].birth - life.end < ch.h
                    ),
                    life.end + ch.h,
                )
                self.assertTrue(any(t == drain and bit in m for t, m in times))
        for c in ch.links:
            events.update((c.start, c.stop))
            self.assertEqual(c.stop - c.start, ch.h)
            self.assertTrue(any(t == c.stop + ch.h and meter(c) in m for t, m in times))
        self.assertGreaterEqual(ch.h, 2 * ch.cal.drain)
        self.assertTrue(all(b - a >= ch.h for a, b in pairwise(sorted(events))))

    def test_y_reset_runway(self):
        from php.walk_circuit import data_sites, step
        from php.walk_source import source

        # In coordinates relative to the parked D4 launch, end time is
        # zero (even). Compare all moving footprints over the preceding
        # pitch, including hostile occupancy of the retired wire and D5.
        for d in range(7, 20, 2):
            pitch = rounds(d, "Y")
            ring = 7 * pitch
            parked = {(x % ring, y) for x, y in source(d).footprint}
            memory = [data_sites(d, k) | step(d, k).reset.keys() for k in range(2)]
            conflicts = set()
            for row, i in product("FWDV", range(7)):
                top = ("FWDV".index(row) - 2) * pitch
                for dt in range(-pitch, 0):
                    left = dt - dt % 2 + (i - 4) * pitch
                    if any(
                        ((left + x) % ring, top + y) in parked
                        for x, y in memory[dt % 2]
                    ):
                        conflicts.add(f"{row}{i}")
                        break
            self.assertEqual(conflicts, {"D4", "D5"}, d)

    def test_deferred_resource_signs(self):
        # X and Z discrepancy pairs on the two sides of each cut. The S
        # byproduct and the port use different masks on the far side.
        cuts = [
            (30, "F5", (8192, 1024), (8192, 512)),
            (30, "F4", (16, 1040), (512, 512)),
            (32, "F0", (1, 1), (32, 32)),
            (33, "F0", (1, 1), (32, 2)),
            (34, "D5", (1, 1024), (2, 544)),
        ]
        word = [Image.bind().to_bytes()]
        baseline = Run(p=0)
        baseline.execute_sequence(word, coins=[1])
        self.assertEqual(baseline.steps[31]["left"], "S")

        def discrepancy(pair):
            return pair[0] ^ pair[1]

        for (block, slot, x, z), axis, lead, coin in product(
            cuts, "XZ", (1, 9), (0, 1)
        ):
            with self.subTest(block=block, slot=slot, axis=axis, lead=lead, coin=coin):
                sim = Run(p=0)
                t = baseline.steps[block]["stop"]
                site = (2, 6) if axis == "X" else (6, 0)
                sim.ch.add_idle_fault(t - lead, slot, site, axis)
                out = sim.execute_sequence(word, coins=[coin])
                # Corrections switch rings only at PORT -> FIX.
                before = sim.steps[block]["packets"][0]
                after = sim.steps[block + 1]["packets"][int(block == 34)]
                self.assertEqual(
                    (discrepancy(before), discrepancy(after)), x if axis == "X" else z
                )
                self.assertTrue(out["released"])
                self.assertEqual(out["requests"][0]["checks"], [0])
                self.assertEqual(out["requests"][0]["installed"], coin)
                self.assertEqual(out["residual"], 0)
                self.assertAlmostEqual(out["fidelity"], 1)

    def test_exact_seed_floor(self):
        # Enumerate all raw phase patterns independently of the character sums.
        counts = Counter()
        for word in range(1 << 15):
            label = 0
            for i, m in enumerate(MASKS):
                if word >> i & 1:
                    label ^= m
            if label < 2:
                counts[label, word.bit_count()] += 1
        self.assertEqual(sum(counts.values()), 2048)
        self.assertEqual(counts[1, 3], 35)
        zeros = ccz_masks()
        self.assertEqual(zeros, [1, 0, 0, 7, 7, 0, 0, 1])
        for q in (Fraction(0), Fraction(1, 1000), Fraction(1, 2), Fraction(1)):
            good, bad = (
                sum(counts[z, w] * q**w * (1 - q) ** (15 - w) for w in range(16))
                for z in range(2)
            )
            accept = good + bad
            for limit in range(1, 4):
                got = ccz_phase_only(q, limit)
                self.assertEqual(got["batch_accept"], accept)
                self.assertEqual(got["accepted_Z"], bad / accept)
                self.assertEqual(got["release"], (1 - (1 - accept) ** limit) ** 7)
                mass = sum(n * bad**w * good ** (7 - w) for w, n in enumerate(zeros))
                self.assertEqual(got["conditional_infidelity"], 1 - mass / accept**7)
        for d in (7, 17):
            q, accept, bad = phase_only(d, Fraction(1, 1000))
            self.assertEqual(ccz_phase_only(q)["accepted_Z"], bad / accept)

    def test_noiseless_except_for_seed_strikes(self):
        # These are real Z_ERROR(1) insertions at the source. Keep matching,
        # all controller decisions, Bell delivery and the final probe live.
        word = [im.to_bytes() for im in compile_ccz(0, 1, 2)]

        def experiment(indices):
            t = 0

            def strike(d, kind, p, seed, **kw):
                nonlocal t
                if kind == "T":
                    t += 1
                    kw["seed_z"] = int(t in indices)
                return sample(d, kind, p, seed, **kw)

            with patch("php.walk_lake_pair.sample", strike):
                result = Run(p=0).execute_sequence(word)
            self.assertFalse(result["rejected"])
            return result

        # Masks 7,13,11 sum to 1. The wrong resource passes all four X checks.
        bad = experiment({1, 2, 5})
        self.assertTrue(bad["released"])
        self.assertEqual([r["checks"] for r in bad["requests"]], [[0]] * 7)
        self.assertEqual(bad["residual"], 1 << 5)
        self.assertAlmostEqual(bad["fidelity"], 0)
        # Three single faults in different attempts give a heralded failure.
        exhausted = experiment({1, 16, 31})
        self.assertFalse(exhausted["released"])
        self.assertTrue(exhausted["exhausted"])
        self.assertEqual(exhausted["requests"][0]["checks"], [3, 3, 3])
