"""Decode the entire physical command array against the circuit-noise gate list."""

import subprocess
import unittest
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

from php.walk_lake_rect import _plan

ROOT = Path(__file__).resolve().parents[1]


def frames(d):
    # The lower halves, upper halves, eastward wrap and both sector
    # orientations must all fit at once. Leave holes around actual idles.
    for phase in range(2 * d + 2):
        for opening, split in ((1, 0), (0, 0), (0, 1)):
            yield (
                phase,
                (1 << 28) - 1 - (1 << 4) - (1 << 24),
                (1 << 6) | (1 << 9) | (1 << 22),
                (1 << 1) | (1 << 12) | (1 << 20),
                (1 << 2),
                (1 << 15),
                (1 << 18),
                (1 << 7),
                opening,
                split,
            )
        yield (phase, (1 << 28) - 1, 0, 0, 0, 0, 0, 0, 0, 0)


def encode(d, frame):
    """Place all rectangles independently, then encode both ends of every CX."""
    phase, live, zz, xx, px, pz, mx, mz, opening, split = frame
    p = d + 1
    n = 2 * p * p
    commands = bytearray(6 * 28 * n)
    occupied = 0
    for a in range(28):
        if zz >> a & 1:
            occupied |= 1 << (7 * (a // 7) + (a + 1) % 7)
        if xx >> a & 1:
            occupied |= 1 << (a + 7)
    for a in range(28):
        if not ((live & ~occupied) >> a & 1):
            continue
        shape = "horizontal" if zz >> a & 1 else "vertical" if xx >> a & 1 else "single"
        prep = "X" if px >> a & 1 else "Z" if pz >> a & 1 else None
        read = "X" if mx >> a & 1 else "Z" if mz >> a & 1 else None
        plan = _plan(
            d,
            shape,
            phase % 2,
            prep,
            read,
            bool(opening and shape != "single"),
            bool(split and shape != "single"),
        )
        for layer, gate, sites in plan.locations:
            for i, (u, v) in enumerate(sites):
                x = (2 * p * (a % 7) + phase + u) % (14 * p)
                y = 2 * p * (a // 7) + phase % 2 + v
                panel = 7 * (y // (2 * p)) + x // (2 * p)
                idx = (layer * 28 + panel) * n + y % (2 * p) * p + x // 2 % p
                assert commands[idx] == 0
                if gate == "CX":
                    target_x, target_y = sites[1 - i]
                    assert abs(target_x - u) == abs(target_y - v) == 1
                    op = 6 + 4 * i + (target_x > u) + 2 * (target_y > v)
                else:
                    op = {"I": 1, "R": 2, "RX": 3, "M": 4, "MX": 5}[gate]
                commands[idx] = op
    # Pack groups of eight at a time to keep cost linear in site count.
    packed = bytearray()
    for j in range(0, len(commands), 8):
        chunk = sum(code << (5 * k) for k, code in enumerate(commands[j : j + 8]))
        packed.extend(chunk.to_bytes(5, "little"))
    return int.from_bytes(packed, "little")


@unittest.skipUnless(which("iverilog") and which("vvp"), "requires Icarus")
class PhysicalGateTests(unittest.TestCase):
    def test_walked_templates(self):
        for d in (7, 9, 17):
            with self.subTest(d=d), TemporaryDirectory() as tmp:
                table = list(frames(d))
                (Path(tmp) / "frames").write_text(
                    "".join(
                        f"{f[0]} " + " ".join(f"{v:x}" for v in f[1:]) + "\n"
                        for f in table
                    )
                )
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-Wall",
                        "-s",
                        "walk_lake_gate_grid_tb",
                        f"-Pwalk_lake_gate_grid_tb.D={d}",
                        "-o",
                        "grid",
                        ROOT / "rtl/walk_lake_gate_grid.sv",
                        ROOT / "tests/walk_lake_gate_grid_tb.sv",
                    ],
                    check=True,
                    cwd=tmp,
                )
                stream = subprocess.run(
                    ["vvp", "grid"],
                    check=False,
                    capture_output=True,
                    text=True,
                    cwd=tmp,
                )
                self.assertEqual(
                    stream.returncode, 0, stream.stdout[-200:] + stream.stderr
                )
                for f, line in zip(table, stream.stdout.splitlines(), strict=True):
                    result = int(line, 16)
                    target = encode(d, f)
                    if result != target:
                        bit = ((result ^ target) & -(result ^ target)).bit_length() - 1
                        slot = bit // 5
                        panel, site = divmod(slot, 2 * (d + 1) ** 2)
                        y, x = divmod(site, d + 1)
                        self.fail(
                            f"d={d}, frame={f}, layer={panel // 28}, panel={panel % 28}, "
                            f"x={2 * x + y % 2}, y={y}, got={(result >> (5 * slot)) & 31}, "
                            f"expected={(target >> (5 * slot)) & 31}"
                        )
