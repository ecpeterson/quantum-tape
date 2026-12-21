"""Compare the optional CPU implementation with the signed Python forest."""

from importlib.util import find_spec
from random import Random
from shutil import which
import unittest


@unittest.skipUnless(
    which("c++") and find_spec("stim") and find_spec("numpy"), "C++17 and walking dependencies"
)
class FastBoxesTests(unittest.TestCase):
    def compare(self, tape, through=None):
        tape.fast = False
        reference = tape.solve(through=through)
        tape.fast = True
        self.assertEqual(tape.solve(through=through), reference)
        return reference

    def test_actual_templates_and_cut(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import part

        for d in (3, 5, 7):
            w = part(d, "WAIT")
            n = len(w.pos) - len(w.outputs)
            rng = Random(12 + d)
            for policy in ("bare", "guard", "isolated", "pairs", "defer"):
                tape = Tape(d, policy=policy)
                # Two reports on the shared cut cancel before either solver.
                a = (*rng.sample(range(n - 60, n), 7), n, n + 3)
                b = (0, 4, *rng.sample(range(len(w.inputs), len(w.inputs) + 60), 7))
                tape.add(w, 0, (a, 0), True)
                tape.add(w, w.rows, (b, 0), True)
                self.assertNotIn((0, n), tape.hits)
                self.compare(tape, w.rows)
                self.compare(tape)

    def test_sparse_random_graphs(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        rng = Random(317)
        for i in range(18):
            tape = Tape((3, 5, 7)[i % 3], policy="bare")
            w = tape.width
            n = 45
            pos = [
                (rng.randrange(8), (w - 3 + rng.randrange(7)) % w, rng.randrange(7))
                for j in range(n)
            ]
            edges = [Edge(tuple(rng.sample(range(n), 2)), rng.randrange(16384)) for _ in range(64)]
            # Parallel exits carry different labels. Preserve edge order.
            edges.extend([Edge((0,), 1024), Edge((0,), 2), Edge((1,), 512), Edge((1,), 8)])
            p = Part("random", 9, pos, (), (), edges, None)
            tape.add(p, 0, (rng.sample(range(n), 9), 0))
            self.compare(tape, 3)
            self.compare(tape)

    def test_propagation_through_shared_detector(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        t = Tape(7, policy="bare")
        port = ((0, 0),)
        before = Part("a", 1, [(0, 0, 0), (1, 0, 0)], (), port, [Edge((0, 1), 4)], None)
        after = Part(
            "b", 1, [(0, 0, 0), (1, 0, 0)], port, (), [Edge((0, 1), 32), Edge((1,), 1)], None
        )
        t.add(before, 0, ((0,), 0))
        t.add(after, 1, ((), 0))
        self.assertEqual(self.compare(t, 1).pending, 1)
        self.assertEqual(self.compare(t, 2).word, 4 ^ (33 << 14))

    def test_third_level_and_pending(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        t = Tape(7, policy="bare")
        p = Part(
            "path",
            16,
            [(i, 0, 0) for i in range(12)],
            (),
            (),
            [Edge((i, i + 1), 1 << i) for i in range(10)],
            None,
        )
        t.add(p, 0, ((0, 10), 0))
        result = self.compare(t)
        self.assertEqual(result.stages, (0, 0, 1))
        self.assertEqual(result.word, (1 << 10) - 1)
        self.assertEqual(self.compare(t, 9).pending, 1)
        t.hits.clear()
        self.assertEqual(self.compare(t).stages, (0,))
