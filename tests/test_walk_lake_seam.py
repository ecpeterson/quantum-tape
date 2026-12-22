"""Physical seam clocks, bridge addresses, endpoint upset and delayed delivery."""

import subprocess
import unittest
from functools import cache
from importlib.util import find_spec
from itertools import product
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_rect import _plan

ROOT = Path(__file__).resolve().parents[1]
ICARUS = which("iverilog") and which("vvp")
WALK = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))


@cache
def added(d, vertical, odd, split):
    """Exactly the new operations in a physical join/split gate layer."""
    shape = "vertical" if vertical else "horizontal"
    single = _plan(d, shape, odd, None, None, False, False)
    step = _plan(d, shape, odd, None, None, not split, split)
    sites = set()
    for layer, gate, inputs in set(step.locations) - set(single.locations):
        if gate == "I":
            continue
        assert layer == (5 if split else 0)
        assert gate == ("M" if split else "R") + ("" if vertical else "X")
        (q,) = inputs
        sites.add(q)
    assert len(sites) == d
    return sites


def expected(d, h, t, age, joins):
    """Use doubled physical coordinates, including the outgoing gait."""
    p = d + 1
    bank = t // (2 * p) % 7
    opening, split = age == 0, age == h - 1
    odd = (t + split) % 2
    zz = xx = x_sites = z_sites = 0
    for a, b in joins if age < h else ():
        row, col = divmod(a, 7)
        vertical = b - a == 7
        lead = 1 << (7 * row + (col + bank) % 7)
        if vertical:
            xx |= lead
        else:
            zz |= lead
        if opening or split:
            for qx, qy in added(d, vertical, t % 2, split):
                x = (2 * p * col + t + qx) % (14 * p)
                y = 2 * p * row + t % 2 + qy
                assert x % 2 == y % 2 == 1 - odd
                bit = 1 << ((y // (2 * p)) * 7 * p + x // 2)
                if vertical:
                    assert y % (2 * p) == (0 if odd else 2 * d + 1)
                    z_sites |= bit
                else:
                    assert 1 + odd <= y % (2 * p) <= 2 * d - 1 + odd
                    x_sites |= bit
    return (
        bank,
        t % (2 * p),
        age >= 2 * h,
        opening,
        split,
        h <= age < 2 * h,
        age == 2 * h - 1,
        zz,
        xx,
        odd,
        x_sites,
        z_sites,
    )


def trace(d, h):
    # Eight contacts fit on the bus. Include both mixed orientations and
    # the W5/D5 Bell link and have F6/F0 cross every periodic position.
    pairs = [(6, 0), (1, 8), (2, 3), (4, 11), (12, 19), (13, 7), (15, 22), (26, 27)]
    payload = (1 << 102) | (1 << 100) | (len(pairs) << 96)
    for i, (a, b) in enumerate(pairs):
        payload |= (a | b << 5 | (b - a == 7) << 10) << (12 * i)
    t = 0
    if h == 2:
        starts = [t for m in range(4) for t in range(m, 7 * (2 * d + 2), 4)]
    else:
        starts = (0, 2 * d + 1)
    for origin in starts:
        # H=2 scans every possible alignment for both events. The full
        # calendar additionally exercises every in-flight pitch transfer.
        while t % (7 * (2 * d + 2)) != origin:
            t += 1
            yield 1, 0, expected(d, h, t, 2 * h, ())
        yield 0, payload, expected(d, h, t, 0, pairs)
        for age in range(2 * h):
            if age in (0, h - 1, h, 2 * h - 1) or t % (2 * d + 2) == 2 * d + 1:
                # The layer bus disappears at once. Hold the current row
                # through an idle edge at a split, start and wrap.
                yield 0, 0, expected(d, h, t, age, pairs)
            t += 1
            yield 1, 0, expected(d, h, t, age + 1, pairs)


@unittest.skipUnless(ICARUS, "requires Icarus")
class SeamTest(unittest.TestCase):
    def test_live_lifetimes_and_station_holds(self):
        fast = ("-DWALK_LAKE_FLYBY", "-DWALK_LAKE_FAST")
        modes = ((), fast, (*fast, "-DWALK_LAKE_SHORT_SPLIT"))
        for d, mode in product((7, 9, 17), modes):
            with self.subTest(d=d, mode=mode), TemporaryDirectory() as path:
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-Wall",
                        "-s",
                        "walk_lake_motion_tb",
                        *mode,
                        f"-Pwalk_lake_motion_tb.D={d}",
                        "-o",
                        "motion",
                        ROOT / "rtl/walk_lake_control_vote.sv",
                        ROOT / "rtl/walk_lake_seam.sv",
                        ROOT / "rtl/walk_lake_timing.sv",
                        ROOT / "rtl/walk_lake_motion.sv",
                        ROOT / "tests/walk_lake_motion_tb.sv",
                    ],
                    check=True,
                    cwd=path,
                )
                subprocess.run(["vvp", "motion"], check=True, cwd=path)

    def test_physical_sites_and_faults(self):
        for d in (7, 9, 17):
            for h in (2, 328):
                with self.subTest(d=d, h=h), TemporaryDirectory() as path:
                    rows = list(trace(d, h))
                    image = Path(path) / "input"
                    image.write_text(
                        "".join(f"{step} {word:x}\n" for step, word, _ in rows)
                    )
                    subprocess.run(
                        [
                            "iverilog",
                            "-g2012",
                            "-Wall",
                            "-s",
                            "walk_lake_seam_tb",
                            f"-Pwalk_lake_seam_tb.D={d}",
                            f"-Pwalk_lake_seam_tb.SLOT={h}",
                            "-o",
                            "seam",
                            ROOT / "rtl/walk_lake_control_vote.sv",
                            ROOT / "rtl/walk_lake_seam.sv",
                            ROOT / "tests/walk_lake_seam_tb.sv",
                        ],
                        check=True,
                        cwd=path,
                    )
                    result = subprocess.run(
                        ["vvp", "seam", "+input=input"],
                        check=False,
                        capture_output=True,
                        text=True,
                        cwd=path,
                    )
                    self.assertEqual(
                        result.returncode, 0, result.stdout[-500:] + result.stderr
                    )
                    for line, (_, _, reference) in zip(
                        result.stdout.splitlines(), rows, strict=True
                    ):
                        actual = tuple(
                            int(v, 16 if j in (7, 8, 10, 11) else 10)
                            for j, v in enumerate(line.split())
                        )
                        self.assertEqual(actual, reference)


@unittest.skipUnless(ICARUS and WALK, "requires walk extras and Icarus")
class LiveSeams(unittest.TestCase):
    def test_protected_layers_through_reader(self):
        from php.walk_lake_program import compile_parity_t, pack_sequence
        from php.walk_lake_rtl import RTLRun, compile_rtl

        with TemporaryDirectory() as path:
            exe = compile_rtl(build=path, protected=True)
            service = Path(path) / "trace"
            sim = RTLRun(
                seed=29,
                p=2e-6,
                protected=True,
                executable=exe,
                reader_extra=800,
                service_log=service,
            )
            job = compile_parity_t(raw=True, direct=True)
            r = sim.execute_sequence(pack_sequence(i.to_bytes() for i in job))
            self.assertTrue(r["released"])
            self.assertEqual(r["residual"], 0)
            (reader,) = sim.ch.readers
            seen = [line.split() for line in service.read_text().splitlines()]
            seams = [list(map(int, q[1:7])) for q in seen if q[0] == "seam"]
            taps = []
            for join in sim.ch.links:
                for t in (join.start, join.stop - 1, join.stop + sim.ch.h - 1):
                    taps.append(
                        [
                            t,
                            int(t == join.start),
                            int(t == join.stop - 1),
                            int(t >= join.stop),
                            t // 16 % 7,
                            t % 16,
                        ]
                    )
            self.assertEqual(len(taps), 6)
            self.assertEqual(seams, taps)
            # The physical clock has crossed a pitch while the decoder
            # has not been allowed to accept the final reader comparison.
            ahead = [(int(q[1]), int(q[2])) for q in seen if q[0] == "ahead"]
            self.assertIn((reader["t"] + 24, reader["t"]), ahead)
