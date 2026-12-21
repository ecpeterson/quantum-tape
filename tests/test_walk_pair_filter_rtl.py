"""Differential tests on complete and truncated physical filter records."""

from importlib.util import find_spec
from random import Random
from shutil import which
from unittest import TestCase, skipUnless


@skipUnless(
    which("iverilog") and which("vvp") and find_spec("stim") and find_spec("numpy"),
    "Icarus and walking dependencies",
)
class FilterRTLTests(TestCase):
    def compare(self, tape, through=None, *, cache=True, hits=None):
        from php.walk_pair_filter_rtl import decode
        from php.walk_pair_filter import paired
        from php.walk_pair_graph import Lookup
        from php.walk_stream_channels import select

        r = decode(tape, hits=hits, through=through, cache=cache)
        active = {
            v
            for v in (tape.hits if hits is None else hits)
            if through is None or tape.raw(v)[0] <= through
        }
        old = select(active, Lookup(tape.pages), isolate=Lookup(tape.position), period=tape.period)
        overrides = {}
        if tape.policy == "guard":
            word, left, groups = old
        else:
            word, left, claims = paired(
                tape, active, Lookup(tape.raw), old, through, defer=tape.policy == "defer"
            )
            groups = [g for g, _ in claims]
            overrides = {g: c for g, c in claims if c}
        self.assertEqual(
            (r.word, r.remaining, r.wins, r.overrides), (word, left, groups, overrides)
        )
        self.assertEqual(set(r.masks), set(groups))
        for g in groups:
            if g in overrides:
                mask = 0
                for _, value in overrides[g]:
                    mask ^= value
            else:
                mask = next(value for support, value in tape.pages(g[-1]) if support == g)
            self.assertEqual(mask, r.masks[g])
        self.assertEqual(r.stats["hits"], len(active))
        return r

    def test_replay_and_hidden_cancellation(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import part

        t = Tape(7)
        t.add(part(7, "WAIT"), 0, ((24977, 24980, 25216), 0), True)
        before = self.compare(t)
        self.assertEqual(before.remaining, ((0, 25216),))
        t.policy = "pairs"
        fixed = self.compare(t)
        self.assertEqual((fixed.word, fixed.remaining, len(fixed.overrides)), (0, (), 1))
        self.assertGreater(fixed.stats["lookups"], 0)
        other = self.compare(t, hits={(0, 1236), (0, 1485)})
        self.assertEqual(other.word, 0)
        self.assertFalse(other.remaining)
        self.assertEqual(len(other.overrides), 1)

    def test_cut_with_an_entirely_hidden_partner(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_channels import Book

        port = ((2, 2),)
        a = Part("a", 1, [(0, 0, 1), (1, 1, 1)], (), port, [], Book(2, [((0, 1), 9)]))
        b = Part("b", 1, [(0, 1, 1)], port, (), [], Book(1, [((0,), 3)]))
        t = Tape(7, policy="pairs")
        t.add(a, 0, ((0, 1), 0))
        t.add(b, 1, ((0,), 0))
        self.assertEqual(self.compare(t, 0).remaining, ((0, 0),))
        complete = self.compare(t, 1)
        self.assertEqual(complete.word, 9 ^ (3 << 14))
        self.assertEqual(complete.remaining, ())
        self.assertEqual(next(iter(complete.overrides.values()))[1][0], {(0, 1)})

    def test_prefix_reuse_and_invalidation(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import part

        t = Tape(7, policy="pairs")
        t.add(part(7, "WAIT"), 0, ((262, 286, 500, 1236, 1485, 24977, 24980, 25216), 0), True)
        for cutoff in (0, 1, 2, 4, 14, 66, 111, 112, None):
            r = self.compare(t, cutoff)
            if cutoff == 66:
                self.assertGreater(r.stats["cache_hits"], 0)
        cold = self.compare(t, cache=False)
        self.assertEqual(cold.wins, r.wins)
        self.assertEqual(cold.stats["cache_hits"], 0)
        self.assertGreater(cold.stats["cycles"], 0)
        self.assertEqual(self.compare(t).stats["cycles"], 0)
        self.compare(t, hits=t.hits - {(0, 25216)})

    def test_oversize_fallback_and_wrap(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_channels import Book

        # The first region wraps at x=0. The next exceeds eight hits.
        # The last has only six hits but exceeds the component diameter.
        pos = [(0, x, 1) for x in (55, 0, 1)] + [(8, 1, 2)] * 9 + [(17, 2 * i, 3) for i in range(6)]
        entries = [((0,), 12), ((0, 1), 5), ((1, 2), 7)]
        entries += [((3, i), i) for i in range(4, 12)]
        entries += [((i, i + 1), 32 + i) for i in range(12, 17)]
        body = Part("graph", 18, pos, (), (), [], Book(len(pos), entries))
        t = Tape(7, policy="pairs")
        t.add(body, 0, (range(len(pos)), 0))
        r = self.compare(t)
        self.assertEqual(len(r.overrides), 1)
        self.assertTrue(r.remaining)
        t.policy = "defer"
        dropped = self.compare(t)
        self.assertEqual(len(dropped.wins), 1)
        self.assertGreater(len(dropped.remaining), len(r.remaining))

    def test_tied_signs_and_coposition(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_channels import Book

        # Physical row order breaks a tie even when the alternate label
        # would have a numerically smaller logical mask.
        entries = [((0,), 13), ((0,), 2), ((1, 2), 9), ((1, 2), 4)]
        t = Tape(7, policy="pairs")
        t.add(Part("ties", 1, [(0, 3, 3)] * 3, (), (), [], Book(3, entries)), 0, ((0, 1, 2), 0))
        r = self.compare(t)
        self.assertEqual(r.word, 13 ^ 9)
        self.assertEqual(len(r.overrides), 1)

    def test_real_sparse_books(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import part

        rng = Random(3705)
        for d in (3, 5, 7):
            piece = part(d, "WAIT")
            t = Tape(d, policy="pairs")
            hits = set()
            for _ in range(70):
                rows = piece.pages[rng.randrange(len(piece.pos))]
                if rows:
                    hits.symmetric_difference_update(rng.choice(rows)[0])
            t.add(piece, 0, (sorted(hits), 0), True)
            for policy in ("guard", "pairs", "defer"):
                t.policy = policy
                self.compare(t)
