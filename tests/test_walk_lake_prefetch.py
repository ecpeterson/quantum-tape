"""Check signed factory state across the consumer and next request."""

import unittest
from importlib.util import find_spec
from itertools import product

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_factory_theory import canonical, signature
    from php.walk_lake_channel import wire
    from php.walk_lake_machine import steps
    from php.walk_lake_pair import Run
    from php.walk_lake_program import Image, compile_phase
    from php.walk_pair_program import Program, fix, port, run
    from php.walk_route import frame

    INIT = steps("INIT")[0]


@unittest.skipUnless(HAVE, "walking dependencies")
class FactoryPrefetchTests(unittest.TestCase):
    def test_merged_init_signs(self):
        class Perturbed(Run):
            def layer(self, ops):
                result = super().layer(ops)
                if ops == INIT:
                    bit = wire(self.ch.active[f"F{i % 5}"], i // 5)
                    if lane:
                        self.ch.ca.word ^= bit
                    else:
                        self.ch.truth ^= bit
                return result

        for lane, suffix, i in product(range(2), range(2), range(10)):
            with self.subTest(lane=lane, suffix=suffix, bit=i):
                sim = Perturbed(p=0)
                sim.ch.prep("D5")
                factory, _ = sim.block("INIT", "FIX0", choose=lambda _, j=suffix: j)
                expected = frame(1 << (i % 5), "XZ"[i // 5]) << (5 * (i // 5))
                self.assertEqual(factory[lane], expected)
                self.assertEqual(factory[1 - lane], 0)
                for branch in (0, 0x7FFF, 0x1973):
                    merged = signature([0, factory[lane]] + [0] * 33, branch)
                    split = signature([1 << i] + [0] * 34, branch)
                    # INIT prepares |+> on each wire, so X there is redundant.
                    if i < 5:
                        self.assertEqual(
                            canonical(merged, branch), canonical(split, branch)
                        )
                    else:
                        self.assertEqual(merged, split)

    def test_prep_and_three_holds_reach_next_check(self):
        class Tagged(Run):
            def layer(self, ops):
                result = super().layer(ops)
                if ops == INIT and len(self.attempts) == 1:
                    # Z1 before NARROW flips CHECK bit 0.
                    self.ch.truth ^= wire(self.ch.active["F1"], 1)
                return result

            def block(self, left, right, **kwargs):
                if left == "HOLD":
                    # Post-NARROW Z1, Z2, Z3 flip CHECK bits 1, 2, 3.
                    slot = next(self.tags)
                    bit = wire(self.ch.active[slot], 1)
                    if slot == "F2":
                        self.ch.ca.word ^= bit
                    else:
                        self.ch.truth ^= bit
                return super().block(left, right, **kwargs)

        # One HOLD during the first tail, then two for the next RUN.
        # A rejected attempt consumes its prefetched factory exactly once.
        swap = ("SWAP", 1, 2)
        body = Program.compile(
            run(2, when=True), run(32), port(0, when="check_ok"), fix()
        )
        requests = compile_phase(16).to_bytes(), Image.bind(body, {0: swap}).to_bytes()
        sim = Tagged(p=0)
        sim.tags = iter(("F1", "F2", "F3"))
        sim.execute_sequence(requests, coins=[0, 1])
        self.assertEqual([a["syndrome"] for a in sim.attempts], [0, 15, 0])
        checks = [item for item in sim.decisions if item["kind"] == "CHECK"]
        self.assertEqual((checks[1]["raw"], checks[1]["correction"]), (11, 4))
        holds = [s["right"] for s in sim.steps if s["left"] == "HOLD"]
        self.assertEqual(holds[1:], [swap, swap])
