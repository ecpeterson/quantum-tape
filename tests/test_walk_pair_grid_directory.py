"""Differential checks on the resident two-strip geometry directory."""

from bisect import bisect_left, bisect_right
from importlib.util import find_spec
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
SIM = which("iverilog-vpi") and which("iverilog") and which("vvp")
WALK = find_spec("stim") and find_spec("numpy")


def address(block, local):
    return block << 20 | local + 1


def run(d, period, commands):
    from php.walk_pair_grid_image import image, plugin

    rom = plugin()
    top = "walk_pair_grid_directory_tb"
    with TemporaryDirectory() as tmp:
        exe = Path(tmp) / "directory.vvp"
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                "-L",
                rom.parent,
                "-m",
                rom.stem,
                "-s",
                top,
                f"-P{top}.D={d}",
                f"-P{top}.PERIOD={period}",
                "-o",
                exe,
                ROOT / "rtl/walk_pair_grid.sv",
                ROOT / f"tests/{top}.sv",
            ],
            check=True,
        )
        result = subprocess.run(
            ["vvp", exe, f"+GRID_ROM={image(d)}"],
            input="\n".join(commands) + "\n",
            capture_output=True,
            text=True,
        )
    if result.returncode or result.stderr:
        raise ValueError(result.stdout[-400:] + result.stderr)
    return iter(result.stdout.splitlines())


def sequence(d, attempts, install):
    from php.walk_teleport_factory import _schedule

    lap = 14 * (d + 1)
    for a in range(attempts):
        for k, name in enumerate(_schedule(0x5555 if a % 2 == 0 else 0x2AAA)):
            t = (35 * a + k) * lap
            if k == 34:
                name = "PORT" if a + 1 == attempts else "REJECT"
            yield name, t, False
            yield ("CX" if k == 34 and not a else "WAIT"), t, True
    t = attempts * 35 * lap
    yield "INIT", t, False
    yield "NARROW", t + lap, False
    yield f"FIX{install}", t, True


@unittest.skipUnless(WALK and SIM, "requires Icarus VPI and walking dependencies")
class DirectoryTests(unittest.TestCase):
    def compare(self, d, attempts, install):
        from php.walk_pair_graph import Tape
        from php.walk_pair_grid_image import NAMES
        from php.walk_pair_filter import incident, _possible
        from php.walk_pair_parts import part

        tape = Tape(d)
        commands = []
        for name, t, compute in sequence(d, attempts, install):
            tape.add(part(d, name), t, ((), 0), compute)
            choice = int(name in ("S", "S+NARROW", "PORT", "FIX1"))
            commands.append(f"6 {choice} 0 0")

        # Check every input and output ID. Include coordinates on the first
        # lap where an incoming site remains in its own address space.
        coords = []
        ranges = []
        pages = []
        seen = set()
        for b, block in enumerate(tape.blocks):
            p = block.piece
            n = len(p.pos)
            for first, count in [
                (0, len(p.inputs)),
                (n - len(p.outputs), len(p.outputs)),
                (n // 2, 1),
            ]:
                if not count:
                    continue
                commands.append(f"0 {address(b, first):x} {count} 0")
                coords.extend((b, i) for i in range(first, first + count))

            # Sample both halves of every template, each shared page in
            # the final transfer, and a strict time prefix of each inverse.
            if p.name in seen and b < len(tape.blocks) - 6:
                continue
            seen.add(p.name)
            for lo, hi in [
                (-1, 0),
                (0, 0),
                (0, 1),
                (1, 4),
                (p.rows, p.rows + 1),
                (p.rows + 1, p.rows + 2),
            ]:
                low = max(block.start + lo, 0)
                high = block.start + hi
                ranges.append((b, low, high))
            for i in {0, n // 2, n - 1, len(p.inputs), max(0, len(p.inputs) - 1)}:
                v = tape.address(b, i)
                cutoff = tape.raw(v)[0]
                for op in range(1, 5):
                    pages.append((op, v, 65535))
                    if op == 2:
                        pages.append((op, v, cutoff))
        for b, low, high in ranges:
            commands.append(f"5 {(b << 20) | low:x} {high} 0")
        for op, v, cutoff in pages:
            commands.append(f"{op} {address(*v):x} 0 {cutoff}")
        records = run(d, tape.period, commands)

        def read(tag):
            line = next(records).split()
            self.assertEqual(line[0], tag, line)
            return tuple(int(x, 16) for x in line[1:])

        for b, block in enumerate(tape.blocks):
            self.assertEqual(read("I"), (b, NAMES.index(block.piece.name) + 1))

        for b, i in coords:
            v = tape.address(b, i)
            t, x, y = tape.position(v)
            self.assertEqual(
                read("C"), (address(*v), t << 32 | x << 16 | y, tape.raw(v)[1]), (b, i)
            )
        for b, low, high in ranges:
            block = tape.blocks[b]
            p = block.piece
            times = [block.start + z for z, _, _ in p.pos]
            lo = max(len(p.inputs) if block.start else 0, bisect_left(times, low))
            stop = bisect_right(times, high)
            expected = address(b, lo) | address(b, stop - 1) << 28 if lo < stop else 0
            self.assertEqual(read("T"), (expected,), (b, low, high))

        for op, v, cutoff in pages:
            rows = []
            for line in records:
                if line == "E":
                    break
                tag, value = line.split()
                self.assertEqual(tag, "P")
                word = int(value, 16)
                owner = word >> 126
                label = (word >> 112) & 16383
                if op <= 2:
                    ids = [(word >> (28 * k)) & 0xFFFFFFF for k in range(4)]
                    rows.append((tuple(a for a in ids if a), label << (14 * owner)))
                elif op == 3:
                    rows.append(word)
                else:
                    rows.append((word & 0xFFFFFFF, owner, label))
            if op == 1:
                rows.sort(key=lambda row: (-len(row[0]), row[0]))
                expected = [
                    (tuple(address(*u) for u in support), m) for support, m in tape.pages(v)
                ]
            elif op == 2:
                rows = [(frozenset(g), m) for g, m in rows]
                expected = [
                    (frozenset(address(*u) for u in support), m)
                    for support, m in incident(tape, v, cutoff)
                ]
            elif op == 3:
                rows = set(rows)
                expected = {address(*u) for u in _possible(tape, v)}
            else:
                expected = [
                    (address(*u) if u is not None else 0, b, tape.blocks[b].piece.edges[e].label)
                    for u, (b, e) in tape.neighbors(v, None)
                ]
            self.assertEqual(rows, expected, (op, v, cutoff))
        self.assertEqual(read("D"), (len(tape.blocks),))

    def test_d7_direct_discard(self):
        self.compare(7, 1, 0)

    def test_d7_retry_install(self):
        self.compare(7, 2, 1)

    def test_d3_two_rejections(self):
        self.compare(3, 3, 1)
