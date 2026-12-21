"""Verify intact-channel tables, priority conflicts and cross-cut ownership."""
from importlib.util import find_spec
from itertools import combinations
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HAVE = all(find_spec(pkg) for pkg in ("numpy", "pymatching", "stim"))
if HAVE:
    import stim
    from php.walk_stream_channels import Book, _ordered, book, mechanisms, pages, select


@unittest.skipUnless(HAVE, "requires walking dependencies")
class ChannelTests(unittest.TestCase):
    def test_parallel_label_tie(self):
        # The earlier physical error must win even if its sign is larger.
        for j in (1, 2):
            c = stim.Circuit(f"""
                R 0 1
                TICK
                X_ERROR(0.001) 0
                TICK
                X_ERROR(0.001) 1
                M 0 1
                DETECTOR rec[-1] rec[-2]
                OBSERVABLE_INCLUDE(0) rec[-{j}]
            """)
            choices = _ordered(c)
            self.assertEqual(choices, [((0,), j-1), ((0,), 2-j)])
            self.assertEqual(select([0], Book(1, choices)), (j-1, (), [(0,)]))

    def test_all_subsets(self):
        # A proposal can defeat a neighbor even if it loses somewhere else.
        records = [((0, 2), 1), ((1, 3), 2), ((2, 3), 4), ((3, 4), 8),
                   ((0, 2, 4), 16), ((1, 2, 3), 32), ((1, 2, 4), 64),
                   ((0, 2, 4), 128), ((1,), 256), ((1, 2, 4, 5), 0)]
        table = Book(6, records)
        for size in range(7):
            for subset in combinations(range(6), size):
                active = set(subset)
                ranks = [((-len(g), max(g), g, i), set(g), m)
                         for i, (g, m) in enumerate(records) if set(g) <= active]
                word = 0
                want = []
                for rank, group, mask in ranks:
                    if not any(other < rank and group & h for other, h, _ in ranks):
                        word ^= mask
                        active.difference_update(group)
                        want.append(tuple(sorted(group)))
                got, rest, wins = select(subset, table)
                self.assertEqual((got, rest, sorted(wins)),
                                 (word, tuple(sorted(active)), sorted(want)))

    def test_stitch(self):
        slabs = [SimpleNamespace(name="A", pos=[None]*4, outgoing=2),
                 SimpleNamespace(name="B", pos=[None]*3, outgoing=0)]
        a = Book(4, [((2,), 512), ((2, 3), 8192)])
        b = Book(3, [((0,), 4), ((0, 1), 1024), ((0, 1, 2), 1)])
        with patch("php.walk_stream_channels.book", side_effect=lambda d,n: {"A": a, "B": b}[n]):
            table = pages(7, slabs)
            self.assertEqual(len(table), 5)
            self.assertEqual(table[2], [((2,), 512), ((2,), 4 << 14)])
            self.assertEqual(select([2, 3], table), (8192, (), [(2, 3)]))
            self.assertEqual(select([2, 3, 4], table), (1 << 14, (), [(2, 3, 4)]))

    def test_real_park(self):
        # There must be intact correlated mechanisms, beyond the two-hit
        # incidence columns used by the later box solver.
        records = mechanisms(3, "PARK")
        self.assertEqual(len(set(records)), len(records))
        self.assertEqual(set(len(g) for g, m in records), {1, 2, 3, 4})
        table = book(3, "PARK")
        self.assertEqual(len(table), 32)
        self.assertCountEqual([record for page in table for record in page], records)
        for v, entries in enumerate(table):
            for hits, mask in entries:
                self.assertEqual(hits[-1], v)
                self.assertEqual(mask & ~33, 0)
