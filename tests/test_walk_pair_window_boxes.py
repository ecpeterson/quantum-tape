"""Compare retirement after each clocked slice with a single complete solve."""

from collections import namedtuple
from pathlib import Path
from random import Random
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
import unittest

from php.walk_box_decoder import Boxes


Edge = namedtuple("Edge", "detectors label")


def packed(point):
    return "".join(f"{v:04x}" for v in point)


@unittest.skipUnless(which("iverilog") and which("vvp"), "Icarus Verilog")
class WindowBoxesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.exe = Path(tmp.name) / "window"
        root = Path(__file__).resolve().parents[1]
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-s",
                "walk_pair_window_boxes_tb",
                "-o",
                cls.exe,
                root / "rtl/walk_stream_priority.sv",
                root / "rtl/walk_pair_boxes.sv",
                root / "rtl/walk_pair_grid_boxes.sv",
                root / "rtl/walk_pair_window_boxes.sv",
                root / "tests/walk_pair_window_boxes_tb.sv",
            ],
            check=True,
        )

    def simulate(self, graph, sweeps, *, bad_pos=None, fault=None):
        lines = [f"{len(graph.pos)} {len(sweeps)}"]
        for i, p in enumerate(graph.pos):
            lines.append(f"{packed(p)} {len(graph.adj[i])}")
            for u, j in graph.adj[i]:
                lines.append(f"{0 if u is None else u + 1} {graph.columns[j].label}")
        for through, terminal, ids in sweeps:
            lines.append(f"{through} {int(terminal)} {len(ids)}")
            for i in ids:
                lines.append(f"{i + 1} {packed(bad_pos or graph.pos[i])}")
        run = subprocess.run(
            ["vvp", self.exe],
            input="\n".join(lines) + "\n",
            capture_output=True,
            text=True,
        )
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        actual, events = [], []
        failed = None
        for line in run.stdout.splitlines():
            if line.startswith("W "):
                _, g, r, k, m, w = line.split()
                k, m, w = (int(s, 16) for s in (k, m, w))
                b = int(r) // 2
                center = (k >> 32) - b, (k >> 16) & 65535, (k & 65535) - b
                ids = tuple(v - 1 for j in range(8) if (v := (m >> (28 * j)) & 0xFFFFFFF))
                events.append((int(g), int(r), center, w, ids))
            if line.startswith("D "):
                _, g, pending, occupancy, reads = line.split()
                self.assertEqual(int(g), len(actual))
                actual.append((int(pending), int(occupancy), int(reads)))
            if line.startswith("F "):
                failed = int(line.split()[1])
        self.assertEqual(failed, fault, run.stdout)
        self.assertEqual(len(actual), len(sweeps) if fault is None else fault)
        return actual, sorted(events)

    def compare(self, points, edges, hits, cuts):
        graph = Boxes(points, edges, period=56)
        sweeps = []
        lo = -1
        for j, cut in enumerate(cuts):
            ids = [i for i in hits if lo < points[i][0] <= cut]
            sweeps.append((cut, j + 1 == len(cuts), ids))
            lo = cut
        actual, events = self.simulate(graph, sweeps)
        through = [end if drain else end - 51 for end, drain, _ in sweeps]
        expected = []
        left = set(hits)

        def commit(r, center, lift):
            group = sorted((h for h in left if inside(h, r, center)), key=lambda h: (points[h], h))
            left.difference_update(group)
            start = points[group[0]][0]
            j = next(i for i, t in enumerate(through) if t >= start)
            expected.append((j, r, center, lift.label, tuple(group)))

        def inside(h, r, center):
            t, x, y = points[h]
            a, b, c = center
            return -r <= t - a < r and (x - b + r) % 56 < 2 * r and -r <= y - c < r

        graph.decode(hits, [2, 4, 8], prefer_count=True, on_commit=commit)
        self.assertEqual(events, sorted(expected))
        prev = -1
        for i, (pending, occupancy, reads) in enumerate(actual):
            self.assertEqual(
                pending,
                len({tuple(v // 4 for v in points[j]) for j in left if points[j][0] <= through[i]}),
            )
            retained = sum(through[i] - 51 < points[j][0] <= cuts[i] for j in hits)
            self.assertEqual(occupancy, 0 if sweeps[i][1] else retained)
            self.assertEqual(reads != 0, any(prev < points[j][0] <= through[i] for j in hits))
            prev = through[i]
        return events

    def test_radius_eight_members_in_different_slices(self):
        points = [(i, 55 if i % 2 else 0, 1) for i in range(11)]
        edges = [Edge((i, i + 1), 1 << i) for i in range(10)]
        events = self.compare(points, edges, [10, 0], [0, 9, 10, 50, 51, 60, 61, 102, 112])
        self.assertEqual([(i, r, w) for i, r, _, w, _ in events], [(4, 8, 1023)])

    def test_pending_cells_across_frontier_and_terminal_drain(self):
        points = [(40, 4, 0), (42, 6, 3), (42, 7, 2), (43, 7, 3), (44, 4, 0), (91, 5, 0)]
        edges = [Edge((5,), 31)]
        events = self.compare(points, edges, [4, 3, 1, 2, 0, 5], [43, 91, 92, 93, 94, 95])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][0], 5)

    def test_full_window_reused_after_eviction(self):
        points = [(t, i, 0) for t in range(0, 520, 128) for i in range(5)]
        edges = [Edge((i,), i + 1) for i in range(len(points))]
        events = self.compare(points, edges, list(reversed(range(25))), list(range(0, 620, 11)))
        self.assertEqual(len({i for i, *_ in events}), 5)

    def test_sparse_random_packed_hits(self):
        rng = Random(37)
        for _ in range(5):
            points = [
                (t + rng.randrange(16), rng.randrange(-3, 4) % 56, rng.randrange(5))
                for t in (6, 51, 116, 185)
                for _ in range(8)
            ]
            edges = [
                Edge(tuple(rng.sample(range(b, b + 8), 2)), rng.randrange(16384))
                for b in range(0, 32, 8)
                for _ in range(13)
            ]
            edges.extend(Edge((i,), i + 5) for i in range(0, 32, 6))
            hits = [i for b in range(0, 32, 8) for i in rng.sample(range(b, b + 8), 5)]
            self.compare(points, edges, hits, list(range(0, 270, 9)))

    def test_invalid_input_and_capacity(self):
        graph = Boxes([(i // 8, 0, 0) for i in range(17)], [], period=56)
        self.simulate(graph, [(0, False, []), (1, True, [0])], fault=1)
        self.simulate(graph, [(1, False, []), (0, True, [])], fault=1)
        self.simulate(graph, [(0, True, [8])], fault=0)
        self.simulate(graph, [(1, True, [0])], bad_pos=(1, 0, 0), fault=0)
        self.simulate(graph, [(1, True, [0, 0])], fault=0)
        self.simulate(graph, [(2, True, list(range(17)))], fault=0)
        self.simulate(graph, [(2, True, list(range(9)))], fault=0)
        self.simulate(graph, [(0, True, []), (1, True, [])], fault=1)
