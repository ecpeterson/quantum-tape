"""The hierarchy must carry errors both between gates and into an adaptive sign."""

import json
import unittest
from importlib.util import find_spec
from itertools import product
from pathlib import Path
from random import Random
from shutil import which

HAVE = all(find_spec(s) for s in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_blind import _signs
    from php.walk_dual import forward
    from php.walk_dual_audit import _key
    from php.walk_factory import Controller
    from php.walk_gate_audit import ROUTE
    from php.walk_hierarchy import Hierarchy
    from php.walk_hierarchy_decision import inject, replay, schedule
    from php.walk_hierarchy_factory import (
        FactoryHierarchy,
        StreamRow,
        combine,
        occupied,
    )


@unittest.skipUnless(HAVE, "requires walking dependencies")
class TestHierarchyFactory(unittest.TestCase):
    def test_s_packet_equivalence(self):
        # Exhaust the D4 inputs and the incoming Y eigenvalue. Compare
        # editing a single readout parity with editing just the Z4 bit.
        for x, z, y, dx, dz, a, b, r in product(range(2), repeat=8):

            def apply(op, edit):
                c = Controller(x=x << 4, z=z << 4, y=y, need_s=1)
                bits = [0] * 14
                bits[4], bits[9], bits[10], bits[11], bits[12] = dx, dz, a, b, r
                bits[edit] ^= 1
                c.latch(op, _signs((op, False, ""), bits))
                return c

            self.assertEqual(apply("S", 9), apply("S", 10))
            self.assertNotEqual(apply("T", 9).need_s, apply("T", 10).need_s)

    @unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
    def test_s_packet_equivalence_rtl(self):
        from php.walk_program import pin_samples
        from tests.test_walk_frame import _job, _simulate, _synthetic

        samples = pin_samples("1", 1, 112)
        words = list(_synthetic(samples, 112, Random(112), 0))
        s = next(w for w in words if w["template"] == "S")
        # Toggle both inputs. Every frame, dispatch and reply should stay
        # identical to the unmodified software reference on all 124 laps.
        s["packet"] ^= 512 | 1024
        _simulate(7, _job(7, samples, words))

    def test_crossing_cnot_and_swaps(self):
        # Use only the two final detector IDs of each independently
        # injected three-fault route from walk_dual_wave. No truth enters
        # the decoder. All five laps run including the quiet SWAPs.
        examples = json.loads(
            (Path(__file__).resolve().parents[1] / "docs/walk-dual-wave.json").read_text()
        )
        for v in examples["examples"]:
            d = v["d"]
            case = FactoryHierarchy(d, 0.001, 0.0001, 61, record=True)
            live = case.stream()
            line = live.line = StreamRow(case.make_decoder(_key(ROUTE[0]), ...), case)
            w = 14 * (d + 1)
            line.clock = w
            offset = frame = 0
            for op, nxt in zip(ROUTE, (*ROUTE[1:], "T"), strict=True):
                key, following = _key(op), _key(nxt)
                for t in range(line.t, w + d):
                    if t == w // 2 - 6:
                        live.issue(following)
                    g = line.g
                    line.push(
                        {
                            a - offset: 1
                            for a in v["live_ids"]
                            if g.cuts[t] <= a - offset < g.cuts[t + 1]
                        }
                    )
                offset += line.g.n
                frame = forward(frame, op) ^ live.retire(key)
            self.assertEqual(frame, v["expected"])
            self.assertEqual(case.stats["hits"], 2)
            self.assertEqual(case.stats["promotions"], 2)
            if d == 7:
                self.assertTrue(
                    any(
                        row["kind"] == "transfer" and row["old"] == 64 and row["new"] == 192
                        for row in case.log
                    )
                )

    def test_late_sign(self):
        d = 7
        case = FactoryHierarchy(d, 0.001, 0.0001, 1, record=True)
        data = inject(d)
        exit_times = set()
        for lap in range(7, 120, 8):
            q = replay(d, case, data, lap)
            self.assertEqual(q["correction"], q["needed"])
            self.assertEqual(q["packets"], [0, 1040])
            self.assertEqual(q["events"][2]["pending"], [1040])
            t = next(v["t"] for v in q["events"] if v["kind"] == "exit")
            self.assertGreater(t, 7)
            exit_times.add(t)
        self.assertEqual(exit_times, {14, 18, 22, 26, 30})

    def test_windows(self):
        timing = schedule(7)
        self.assertEqual(timing["support"]["T"]["ambiguity"], 14)
        self.assertEqual(timing["support"]["CHECK"]["ambiguity"], 6)
        times = timing["decisions"]
        self.assertEqual(len(times), 16)
        self.assertEqual(max(q["last"] for q in times), 92)
        self.assertEqual(min(q["spare"] for q in times), 67)
        self.assertTrue(all(q["one_lap_spare"] < 0 for q in times))

    def test_alias(self):
        first, second = Hierarchy(7), Hierarchy(7)
        for ca in (first, second):
            ca.advance({(3, 1): 1})
            ca.inbox[1][1, 0] = 1
            ca.pipes[0][0][1, 0] = 1
        self.assertTrue(occupied(first))
        combine(first, second)
        self.assertFalse(occupied(first))


if __name__ == "__main__":
    unittest.main()
