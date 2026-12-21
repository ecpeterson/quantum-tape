"""Compare event-driven throughput to an actual no-erasure stream."""
from pathlib import Path
from shutil import which
from subprocess import run
from tempfile import TemporaryDirectory
import unittest

from php.walk_stream_pressure import scan_costs, timing


class PressureTests(unittest.TestCase):
    def test_center_sharing(self):
        # Opposite ends of the ring share twelve spatial centers.
        pos = [(0, 0, 1), (0, 55, 1), (1, 0, 1)]
        rows = [(0, 1), (2,)]
        self.assertEqual(scan_costs(pos, rows, 1, 56), [44, 76, 76, 76, 16, 0, 0, 0])

    def test_drain(self):
        # One isolated hit requires four scans followed by three empty
        # intervals. Increasing drain by two adds exactly eight clocks.
        rows = [(0,)]
        levels = [(1, rows, [16]*4+[0]*3)]
        self.assertEqual(timing(rows, levels, latency=3)["last"] -
                         timing(rows, levels)["last"], 8)

    @unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
    def test_pressure(self):
        from php.walk_stream_rtl import Config, build

        # Every ID has a distinct nonzero tag, so all closed components
        # remain odd. Both levels send every hit. The odd length forces
        # a partially filled final group at the second scale.
        masks = [0, 0, 3, 0, 1, 2, 0, 0, 1, 3, 0, 2, 0, 0, 2, 0, 1]
        pos = [(t, x, 1) for t in range(len(masks)) for x in (0, 55)]
        rows = [tuple(2*t+j for j in range(2) if (m >> j) & 1)
                for t, m in enumerate(masks)]
        merged = [sum(rows[k:k+2], ()) for k in range(0, len(rows), 2)]
        scans = [scan_costs(pos, rows, b, 56) for b in (1, 2)]
        levels = [(1, rows, scans[0]), (2, merged, scans[1])]
        with TemporaryDirectory() as name:
            root = Path(name)

            def write(file, values):
                (root/file).write_text("".join(f"{v:x}\n" for v in values))

            write("rows.hex", [(t << 3)+m for t, m in enumerate(masks)])
            write("xy.hex", [(x << 6)+y for t, x, y in pos])
            write("page.hex", range(len(pos)))
            for i in range(2):
                write(f"{i}.hex", [((v+1) << 14) for v in range(len(pos)) for _ in range(64)])
            for depth in (1, 3):
                cfg = Config(slots=(12, 12), bits=6, row=2, depth=depth)
                build(root, cfg, len(rows), len(pos), len(pos))
                for period in (1, 40, 400):
                    with self.subTest(depth=depth, period=period):
                        sim = run(["vvp", "sim", f"+interval={period}"], cwd=root,
                                  check=True, capture_output=True, text=True, timeout=40)
                        accepted, commits, measured = [], [[], []], [[], []]
                        for line in sim.stdout.splitlines():
                            k, *s = line.split()
                            if k == "A":
                                accepted.append(int(s[0]))
                            elif k == "C":
                                commits[int(s[0])].append(int(s[1]))
                            elif k == "Q":
                                measured[int(s[0])].append(int(s[1]))
                            elif k == "Z":
                                last, stalls, overflow = map(int, s)
                        self.assertEqual(overflow, 0)
                        self.assertEqual(scans, measured)
                        expected = dict(accepted=accepted, commits=commits, last=last, stalls=stalls)
                        self.assertEqual(timing(rows, levels, depth=depth, period=period), expected)
