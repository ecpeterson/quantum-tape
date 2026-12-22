"""Independent gate-by-gate checks of installed bridges and moving spectators."""

import subprocess
import unittest
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_strip_grid import encode, verify

ROOT = Path(__file__).resolve().parents[1]
ALL = (1 << 28) - 1
HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
LENGTH = (8, 7, 9, 10)
BANKS = (2, 40, 7)


def bits(*indices):
    return sum(1 << i for i in indices)


def frame(
    pos=(0, 0, 0, 0), walk=0, live=ALL, zz=0, xx=0,
    px=0, pz=0, mx=0, mz=0, opening=0, split=0, station=None,
):
    st = (1, *station) if station else (0, 0, 0, 0, 0)
    return pos, walk, live, zz, xx, px, pz, mx, mz, opening, split, *st


def frames(d, length):
    p = 2 * d + 2
    # Independent phases, including the unequal-length wrap. Horizontal
    # joins are available while moving and while parked.
    for t in range(2 * p):
        walk = t & 15
        pos = []
        for i, n in enumerate(length):
            x = (-t - 3 * i) % (n * p)
            pos.append(x if walk >> i & 1 else x - x % 2)
        yield frame(
            pos, walk, zz=bits(3, 13, 17, 25), px=1, pz=bits(9),
            mx=bits(20), mz=bits(24), opening=t % 3 == 0, split=t % 3 == 1,
        )
    for opening, split in ((1, 0), (0, 0), (0, 1)):
        yield frame(
            zz=bits(3, 13, 17, 25), xx=bits(1, 12, 14, 15, 16),
            px=1, pz=bits(9), mx=bits(20), mz=bits(24), opening=opening, split=split,
        )
    # Any of the seven tape addresses can reach each installed bank.
    for r, mask in enumerate(BANKS):
        for bank in range(7):
            if not mask >> bank & 1:
                continue
            for j in range(7):
                pos = [p * n - 1 for n in length]
                for s in (r, r + 1):
                    column = 7 if s == 1 and j == 0 else j
                    pos[s] = (bank - column) % length[s] * p
                yield frame(tuple(pos), 15 ^ (3 << r), xx=1 << (7 * r + j), opening=1)
    # The stationary library may start in an extra physical panel and
    # wrap into panel zero while adjacent strips are in motion.
    for kind, row in ((0, 0), (1, 3), (2, 2)):
        for tick in range(p // 2 if kind == 0 else p):
            yield frame(
                (3, 1, 0, 2), 15, ALL ^ (127 << (7 * row)),
                station=(kind, row, p * length[row] - 2, tick),
            )
    if length[0] == 7:
        yield frame((1, 2, 3, 4), 15, zz=bits(6, 13, 20, 27))


def invalid_frames(d, length):
    p = 2 * d + 2
    yield frame((1, 0, 0, 0))  # parked at odd x
    yield frame((0, 0, p * length[2], 0), 15)
    yield frame(xx=1)  # no FW bank at 0
    yield frame((p, 0, 0, 0), xx=1)  # lower strip not aligned
    yield frame((p + 2, p + 2, 0, 0), xx=1)  # both shifted off the bank
    yield frame(walk=1, xx=2)
    yield frame(walk=2, xx=2)
    yield frame(xx=1 << 21)
    yield frame(xx=2, zz=1)
    yield frame(xx=2, mx=1 << 8)
    yield frame(xx=2, live=ALL ^ (1 << 8))
    yield frame(xx=2, px=1, pz=1)
    yield frame(zz=3)
    yield frame(split=1)
    yield frame(station=(0, 0, 0, 0))  # overlap
    yield frame(live=0, station=(0, 0, 1, 0))
    yield frame(live=0, station=(1, 2, p * length[2], 0))
    yield frame(live=0, station=(3, 0, 0, 0))
    yield frame(live=0, station=(0, 0, 0, p // 2))
    if length[0] != 7:
        yield frame(zz=1 << 6)
    if length[1] != 7:
        yield frame(zz=1 << 7)  # unused panels between W0 and W1
        yield frame((p, p, 0, 0), xx=1)  # W0 is at offset 7, not 0


def format_frame(f):
    positions = sum(x << (16 * i) for i, x in enumerate(f[0]))
    return " ".join(f"{int(v):x}" for v in (positions, *f[1:])) + "\n"


class GateTests(unittest.TestCase):
    def test_capture_clock_disagrees_with_strip_clock(self):
        # Four parked rounds leave the virtual and physical panel indices
        # out of phase. At t=8 the decoder rotates while the aperture stays
        # on panel 1 at doubled offset 4.
        run = {
            "strips": {
                "lengths": LENGTH, "banks": ((1,), (5, 3), (0, 1, 2)),
                "segments": [(0, 4, [0]*4, 0), (4, 10, [0]*4, 15)],
            },
            "life": [
                dict(slot=s, birth=0, prep="", end=None, read="") for s in ("F1", "W1")
            ],
            "contacts": [dict(start=0, stop=4, a=0, b=1, axis=1)],
        }
        log = """0 1 102 0 2 0 0 0 0 1 0 0 0 0 0 0 0 0 0
1 2 102 0 2 0 0 0 0 0 0 0 0 0 0 0 0 0 0
3 1 102 0 2 0 0 0 0 0 1 0 0 0 0 0 0 0 0
4 4 102 0 0 0 0 0 0 0 0 0 0 0 0 0 f 0 0
8 2 204 0 0 0 0 0 0 0 0 0 0 0 0 0004000400040004 f 0 0
"""
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "gate.log"
            path.write_text(log)
            result = verify(path, run, 3)
            self.assertEqual((result["rows"], result["xx"]), (10, 1))
            for old, new in (
                ("1 2 102", "1 3 102"),  # hide the split inside a span
                ("204", "102"),          # miss the virtual hop
                ("00040004", "00080008"),
                (" f ", " 7 "),
            ):
                with self.subTest(old=old), self.assertRaises(ValueError):
                    path.write_text(log.replace(old, new))
                    verify(path, run, 3)

    def test_rejection(self):
        for f in invalid_frames(7, LENGTH):
            if f[11] and not HAVE:
                continue
            with self.subTest(f=f), self.assertRaises(ValueError):
                encode(7, LENGTH, BANKS, *f)

    def test_only_installed_links_cross_a_cut(self):
        # Decode southbound CX endpoints in the last lattice row of
        # each strip. Check the corresponding endpoint on its neighbor.
        for d in (3, 7, 17):
            p = 2 * (d + 1)
            n = p * (d + 1)
            both = frame(xx=bits(1, 10, 12, 14, 15, 16), opening=1)
            word = encode(d, LENGTH, BANKS, *both)
            for r in range(3):
                for col in range(LENGTH[r]):
                    installed = BANKS[r] >> col & 1
                    crossing = []
                    for k in range(1, 5):
                        base = (k * sum(LENGTH) + sum(LENGTH[:r]) + col) * n
                        for i in range(d + 1):
                            bit = 5 * (base + n - d - 1 + i)
                            code = (word >> bit) & 31
                            if code not in (8, 9, 12, 13):
                                continue
                            x = 2 * i + 1
                            y = x + (1 if code % 2 else -1)
                            crossing.append((x, y))
                            partner = 5 * (base + LENGTH[r] * n + y // 2)
                            self.assertEqual((word >> partner) & 31, 19 - code)
                    # The 2d-1 undirected edges form a single zigzag
                    # through successive x columns, odd x on the north.
                    expected = [(x | 1, (x + 1) & ~1) for x in range(1, 2 * d)]
                    self.assertCountEqual(crossing, expected if installed else [])

    @unittest.skipUnless(HAVE, "walking dependencies")
    @unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
    def test_complete_words(self):
        from php.walk_lake_station_gates import write_rom

        for d, length in [(3, (7,) * 4), (5, LENGTH), (7, LENGTH), (7, (8, 11, 9, 10))]:
            with self.subTest(d=d), TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                write_rom(tmp / "station.hex", d)
                good = list(frames(d, length))
                bad = list(invalid_frames(d, length))
                (tmp / "frames").write_text("".join(map(format_frame, good + bad)))
                top = "walk_lake_strip_grid_tb"
                params = dict(zip(("D", "NF", "NW", "ND", "NV"), (d, *length)))
                subprocess.run(
                    [
                        "iverilog", "-g2012", "-Wall", "-s", top,
                        *(f"-P{top}.{k}={v}" for k, v in params.items()),
                        "-o", "grid",
                        ROOT / "rtl/walk_lake_station_gates.sv",
                        ROOT / "rtl/walk_lake_strip_grid.sv",
                        ROOT / "tests/walk_lake_strip_grid_tb.sv",
                    ], check=True, cwd=tmp,
                )
                result = subprocess.run(
                    ["vvp", "grid"], capture_output=True, text=True, cwd=tmp,
                )
                self.assertEqual(result.returncode, 0, result.stdout[-200:] + result.stderr)
                for j, (f, line) in enumerate(zip(good + bad, result.stdout.splitlines(), strict=True)):
                    flag, data = line.split()
                    self.assertEqual(int(flag), int(j >= len(good)), f)
                    got = int(data, 16)
                    expected = encode(d, length, BANKS, *f) if j < len(good) else 0
                    if expected != got:
                        diff = got ^ expected
                        q = ((diff & -diff).bit_length() - 1) // 5
                        panel, site = divmod(q, 2 * (d + 1) ** 2)
                        y, x = divmod(site, d + 1)
                        self.fail(
                            f"d={d}, frame {j}={f}, layer={panel // sum(length)}, "
                            f"panel={panel % sum(length)}, x={2*x+y%2}, y={y}, "
                            f"got={(got >> (5*q)) & 31}, expected={(expected >> (5*q)) & 31}"
                        )
