"""Differential tests of the RTL graph selector and hierarchy scheduler.

Use loose static ROM bounds to force the selector to clip an entire block.
No test input contains preselected vertices, arcs, islands, or survivors.
"""

from importlib.util import find_spec
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest


def code(v):
    return 0 if v is None else (v[0] << 20) | (v[1] + 1)


@unittest.skipUnless(
    which("iverilog") and which("vvp") and find_spec("stim") and find_spec("numpy"),
    "Icarus and walking dependencies",
)
class GridBoxesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        root = Path(__file__).resolve().parents[1]
        cls.exe = Path(folder.name) / "boxes"
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "walk_pair_grid_boxes_tb",
                "-o",
                cls.exe,
                root / "rtl/walk_stream_priority.sv",
                root / "rtl/walk_pair_boxes.sv",
                root / "rtl/walk_pair_grid_boxes.sv",
                root / "tests/walk_pair_grid_boxes_tb.sv",
            ],
            check=True,
        )

    def run_graph(self, tape, hits, through=65535):
        lines = [f"{len(tape.blocks)} {tape.period} {len(tape.scales)} {through} {len(hits)}"]
        for k, b in enumerate(tape.blocks):
            first = len(b.ids) if b.start else 0
            lines.append(f"{code((k, first)):x} {len(b.piece.pos) - first}")
            for i in range(first, len(b.piece.pos)):
                t, x, y = tape.position((k, i))
                edges = list(tape.neighbors((k, i), None))
                lines.append(f"{t:04x}{x:04x}{y:04x} {len(edges)}")
                for u, (owner, index) in edges:
                    label = tape.blocks[owner].piece.edges[index].label
                    lines.append(f"{code(u):x} {(owner << 14) | label:x}")
        lines.extend(f"{code(v):x}" for v in hits)
        p = subprocess.run(
            ["vvp", self.exe],
            input="\n".join(lines) + "\n",
            text=True,
            capture_output=True,
            check=True,
        )
        commits = []
        for line in p.stdout.splitlines():
            if line.startswith("W"):
                _, r, key, members, owners, masks = line.split()
                r = int(r)
                k, m, o, a = (int(v, 16) for v in (key, members, owners, masks))
                center = (k >> 32) - r // 2, (k >> 16) & 65535, (k & 65535) - r // 2
                word = 0
                for i in range(4):
                    word ^= ((a >> (14 * i)) & 16383) << (14 * ((o >> (8 * i)) & 255))
                group = tuple(v for i in range(8) if (v := (m >> (28 * i)) & 0xFFFFFFF))
                commits.append((r, center, word, group))
            elif line.startswith("D"):
                _, fault, pending, clocks = line.split()
                return int(fault), int(pending), sorted(commits)
        self.fail(p.stdout)

    def compare(self, tape, through=65535):
        from php.walk_pair_boxes import decode

        hits = [v for v in sorted(tape.hits, reverse=True) if tape.raw(v)[0] <= through]
        fault, pending, actual = self.run_graph(tape, hits, through)
        self.assertFalse(fault)
        ref = decode(tape, hits, through, cache=False)
        expected = [(*c, tuple(map(code, g))) for c, g in zip(ref.commits, ref.groups, strict=True)]
        self.assertEqual((pending, actual), (ref.pending, expected))
        return ref

    def test_doubling_time_islands_and_pending_cells(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        t = Tape(7, policy="bare")
        piece = Part(
            "path",
            81,
            [(i, 0, 0) for i in range(11)] + [(41, 0, 1), (40, 2, 1), (57, 2, 1), (80, 3, 1)],
            (),
            (),
            [Edge((i, i + 1), 1 << i) for i in range(10)] + [Edge((14,), 71)],
            None,
        )
        t.add(piece, 0, ((0, 10, 11, 12, 13, 14), 0))
        result = self.compare(t)
        self.assertEqual((result.stages, result.pending), ((1, 0, 1), 2))
        self.assertEqual(self.compare(t, 8).pending, 1)

    def test_shared_cut_and_future_neighbor(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        t = Tape(7, policy="bare")
        a = Part("A", 1, [(0, 0, 0), (1, 0, 0)], (), ((0, 0),), [Edge((0, 1), 4)], None)
        b = Part(
            "B", 1, [(0, 0, 0), (1, 0, 0)], ((0, 0),), (), [Edge((0, 1), 32), Edge((1,), 1)], None
        )
        t.add(a, 0, ((0,), 0))
        t.add(b, 1, ((), 0))
        self.assertEqual(self.compare(t, 1).pending, 1)
        self.assertEqual(self.compare(t).word, 4 ^ (33 << 14))

    def test_hash_collision_and_exact_lane_masks(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        # IDs (0,0) and (1,256) collide in the default bucket map. The
        # first block's edge has to find the correct older chain member.
        t = Tape(7, policy="bare")
        for i in (0, 256):
            piece = Part(
                "A",
                2,
                [(0, 20, 0)] * i + [(0, 0, 0), (1, 1, 0)],
                (),
                (),
                [Edge((i, i + 1), i + 31)],
                None,
            )
            t.add(piece, 0, ((i, i + 1), 0))
        self.assertEqual(self.compare(t).word, 31 ^ (287 << 14))

    def test_random_unsorted_hits_and_periodic_bonds(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part
        from php.walk_stream_check import Edge

        rng = Random(173)
        for i in range(9):
            t = Tape((3, 5, 7)[i % 3], policy="bare")
            points = [
                (rng.randrange(10), rng.randrange(-3, 4) % t.width, rng.randrange(4))
                for _ in range(36)
            ]
            edges = [Edge(tuple(rng.sample(range(36), 2)), rng.randrange(16384)) for _ in range(65)]
            edges.extend([Edge((0,), 12), Edge((0,), 1), Edge((1,), 1024)])
            t.add(Part("random", 10, points, (), (), edges, None), 0, (rng.sample(range(36), 8), 0))
            self.compare(t, 3)
            self.compare(t)

    def test_no_hits_duplicates_and_capacity(self):
        from php.walk_pair_graph import Tape
        from php.walk_pair_parts import Part

        t = Tape(7, policy="bare")
        t.add(Part("many", 2, [(1, 0, 0)] * 9, (), (), [], None), 0, ((), 0))
        self.assertEqual(self.run_graph(t, []), (0, 0, []))
        self.assertEqual(self.run_graph(t, [(0, 1), (0, 1)])[0], 1)
        self.assertEqual(self.run_graph(t, [(0, i) for i in range(9)])[0], 1)
        self.assertEqual(self.run_graph(t, [(0, 0)], 0)[0], 1)
