"""Reference comparisons for the sparse two-ring box RTL."""

from importlib.util import find_spec
from random import Random
from shutil import which
import unittest


@unittest.skipUnless(
    which("iverilog") and which("vvp") and find_spec("stim") and find_spec("numpy"),
    "Icarus and walking dependencies",
)
class PairBoxTests(unittest.TestCase):
    def compare(self, tape, through=None, *, cache=False):
        from php.walk_box_decoder import Boxes
        from php.walk_pair_boxes import decode
        from php.walk_pair_graph import Lookup

        live = {v for v in tape.hits if through is None or tape.raw(v)[0] <= through}
        rtl = decode(tape, live, through, cache=cache)
        expected = Boxes([], [], period=tape.period, trace=True)
        expected.pos = Lookup(tape.position)
        expected.adj = Lookup(lambda v: tuple(tape.neighbors(v, through)))
        expected.columns = Lookup(tape.column)
        commits = []
        word, pending, logs = expected.decode(
            live,
            tape.scales,
            prefer_count=True,
            on_commit=lambda r, c, lift: commits.append((r, c, lift.label)),
        )
        self.assertEqual((rtl.word, rtl.pending), (word, len(pending)))
        self.assertEqual(rtl.stages, tuple(len(row["winners"]) for row in logs))
        self.assertEqual(rtl.commits, commits)
        self.assertEqual(rtl.stats["proposals"], sum(row["valid"] for row in logs))
        self.assertEqual(len(rtl.groups), len(commits))
        for (r, (t, x, y), _), members in zip(commits, rtl.groups, strict=True):

            def inside(v):
                a, b, c = tape.position(v)
                return -r <= a - t < r and -r <= c - y < r and (b - x + r) % tape.period < 2 * r

            self.assertEqual(set(members), {v for v in live if inside(v)})
            live.difference_update(members)
        return rtl

    def test_reduced_roots_and_odd_pending(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        # Two reports at one coordinate have separate IDs. The first
        # component reaches a winning box with no residual root. The
        # distant isolated detector should survive every level.
        t = Tape(7, policy="bare")
        t.add(
            Part(
                "duplicate",
                18,
                [(0, 0, 0), (0, 0, 0), (18, 1, 2)],
                (),
                (),
                [Edge((0, 1), 57)],
                None,
            ),
            0,
            ((0, 1, 2), 0),
        )
        q = self.compare(t)
        self.assertEqual((q.word, q.pending, q.stages), (57, 1, (1, 0, 0)))

    def test_winning_lift_restarts_at_smallest_internal_vertex(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        # Opposite signs around the square force a deterministic tie.
        # Both shortest paths from 1 to 3 have equal length.
        p = Part(
            "cycle",
            6,
            [(0, 55, 0), (1, 0, 0), (1, 55, 0), (0, 0, 0)],
            (),
            (),
            [Edge((0, 1), 2), Edge((0, 2), 4), Edge((1, 3), 8), Edge((2, 3), 16)],
            None,
        )
        tape = Tape(7, policy="bare")
        tape.add(p, 0, ((1, 2), 0))
        q = self.compare(tape)
        self.assertEqual(q.word, 6)

    def test_third_level_and_open_cut(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        t = Tape(7, policy="bare")
        t.add(
            Part(
                "path",
                16,
                [(i, 0, 0) for i in range(12)],
                (),
                (),
                [Edge((i, i + 1), 1 << i) for i in range(10)],
                None,
            ),
            0,
            ((0, 10), 0),
        )
        self.assertEqual(self.compare(t).stages, (0, 0, 1))
        before = Part("before", 1, [(0, 0, 0), (1, 0, 0)], (), ((0, 0),), [Edge((0, 1), 4)], None)
        after = Part(
            "after",
            1,
            [(0, 0, 0), (1, 0, 0)],
            ((0, 0),),
            (),
            [Edge((0, 1), 32), Edge((1,), 1)],
            None,
        )
        tape = Tape(7, policy="bare")
        tape.add(before, 0, ((0,), 0))
        tape.add(after, 1, ((), 0))
        self.assertEqual(self.compare(tape, 1, cache=True).pending, 1)
        self.assertEqual(self.compare(tape, cache=True).word, 4 ^ (33 << 14))
        cached = self.compare(tape, cache=True)
        self.assertEqual(cached.stats["reused"], cached.stats["jobs"])

    def test_overlap_and_parallel_edges(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        rng = Random(177)
        for i in range(8):
            tape = Tape((3, 5, 7)[i % 3], policy="bare")
            pos = [
                (rng.randrange(8), (rng.randrange(7) - 3) % tape.width, rng.randrange(6))
                for _ in range(36)
            ]
            edges = [
                Edge(tuple(rng.sample(range(len(pos)), 2)), rng.randrange(1 << 14))
                for _ in range(58)
            ]
            edges.extend([Edge((0,), 1024), Edge((0,), 2), Edge((1,), 512)])
            tape.add(
                Part("random", 9, pos, (), (), edges, None), 0, (rng.sample(range(len(pos)), 8), 0)
            )
            self.compare(tape, 3)
            self.compare(tape)

    def test_actual_memory_and_zero_hits(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import part

        t = Tape(7, policy="bare")
        t.add(part(7, "WAIT"), 0, ((25216,), 0), True)
        self.assertEqual(self.compare(t).word, 32)
        self.assertEqual(self.compare(t, 0).stages, (0,))
