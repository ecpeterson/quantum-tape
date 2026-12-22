"""Compare both RTL lanes with installed layers and signed packet columns."""

import subprocess
import unittest
from importlib.util import find_spec
from itertools import zip_longest
from pathlib import Path
from random import Random
from shutil import which
from tempfile import TemporaryDirectory

HAVE = all(find_spec(k) for k in ("stim", "numpy", "pymatching"))
if HAVE:
    from php.walk_lake_aperture import PAIR
    from php.walk_lake_machine import columns, inputs, outputs, physical_steps, steps
    from php.walk_lake_program import CLIFFORD_ROUTES, Measure, Readout
    from php.walk_lake_rom import FACTORY, write_rom

ROOT = Path(__file__).resolve().parents[1]
SLOTS = [f"{row}{q}" for row in "FWDV" for q in range(7)]


def layers(left, right, *, packed=False):
    """Yield (valid/early/finished, ops, sign bit -> (lane, column))."""
    fused = left == "INIT+NARROW"
    if fused:
        left = "HOLD" if packed else "NARROW"
    factory = steps(left, packed=packed)
    if fused:
        factory = steps("INIT") if packed else steps("INIT") + [[], []] + factory
    maps = [columns(left, packed=packed), columns(right)]
    meters = [iter(m[0]) for m in maps]
    for i, pair in enumerate(zip_longest(factory, physical_steps(right), fillvalue=[])):
        if (right in ("FIX0", "FIX1", "PAR0", "PAR1") and i == 3) or (
            right in ("DIR0", "DIR1") and i == 2
        ):
            yield 2, [], {}
        for kind in ("prep", "join", "read"):
            ops, inputs = [], {}
            for lane, layer in enumerate(pair):
                for op, basis, a, *rest in layer:
                    if op != kind:
                        continue
                    ops.append((op, basis, a, *rest))
                    if kind != "prep":
                        mask = next(meters[lane])
                        channels = (
                            (2,)
                            if kind == "join"
                            else ((0, 1) if basis == "Y" else ("ZX".index(basis),))
                        )
                        for channel in channels:
                            bit = 3 * SLOTS.index(a) + channel
                            inputs[bit] = lane, mask
            if packed and PAIR in ops:
                # Split the port row, retaining the local companions and
                # their meter columns in their original relative order.
                bit = 3 * SLOTS.index(PAIR[2]) + 2
                meter = inputs.pop(bit)
                yield 1, [op for op in ops if op != PAIR], inputs
                yield 1, [PAIR], {bit: meter}
            elif ops:
                yield 1, ops, inputs
    outputs = {}
    for lane, (_, x, z) in enumerate(maps):
        for axis, table in enumerate((x, z)):
            for q, mask in table.items():
                outputs[3 * SLOTS.index(q) + axis] = lane, mask
    yield 4, [], outputs


@unittest.skipUnless(
    HAVE and which("iverilog") and which("vvp"), "walk extras and Icarus"
)
class LakeLayersRTL(unittest.TestCase):
    packed = False

    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.exe = Path(temp.name) / "layers"
        rom = write_rom(cls.exe.with_suffix(".hex"), packed=cls.packed)
        defines = ["-DWALK_LAKE_FLYBY", "-DWALK_LAKE_FAST"] if cls.packed else []
        subprocess.run(
            [
                "iverilog",
                "-g2012",
                *defines,
                "-s",
                "walk_lake_layers_tb",
                f'-Pwalk_lake_layers_tb.ROM_FILE="{rom}"',
                "-o",
                cls.exe,
                ROOT / "rtl/walk_lake_layers.sv",
                ROOT / "tests/walk_lake_layers_tb.sv",
            ],
            check=True,
        )

    def compare(self, cases, *, one_hot=False):
        rng = Random(313)
        rows, expected = [], []
        for block, route, head, checks, prefetched, dock, left, *extra in cases:
            inverse = extra[0] if extra else 0
            if block == 42:
                right = Readout(route)
            elif block == 43:
                right = "TAKE"
            elif block == 44 and route & 7 == 7:
                right = Measure(0, "Y", "ZX"[route >> 4])
            elif block == 44:
                right = Measure(
                    route & 7,
                    "ZX"[route >> 3 & 1],
                    ("YT" if inverse else "ZX")[route >> 4],
                )
            elif block == 45:
                right = "WAIT"
            elif block == 46:
                right = ("DIR" if route else "PAR") + str(dock)
            elif block == 35:
                right = f"FIX{dock}"
            else:
                right = CLIFFORD_ROUTES[route] or "WAIT"
            selected = False
            first = 1
            plan = list(layers(left, right, packed=self.packed))
            folded = set()
            if self.packed and route == 0 and 2 <= block <= 31:
                # Infer eligible *issued* pairs without consulting any
                # ROM markers or the compiler's fold selection helper.
                for i, ((_, a, _), (_, b, _)) in enumerate(zip(plan, plan[1:])):
                    if a and b and a[0][0] == "join" and b[0][0] == "read":
                        folded.update((i, i + 1))
            for i, (state, ops, masks) in enumerate(plan):
                pins = [
                    block,
                    route,
                    head,
                    checks,
                    prefetched,
                    dock if selected else 1 - dock,
                    inverse,
                ]
                signs = [rng.getrandbits(84)]
                if one_hot:
                    signs += [1 << bit for bit in masks]
                for j, value in enumerate(signs):
                    step = int(j + 1 == len(signs) and state != 4)
                    rows.append(" ".join(map(str, [first, step, *pins, f"{value:x}"])))
                    first = 0
                    delta = [0, 0]
                    clear = 0
                    for bit, (lane, mask) in masks.items():
                        clear |= 1 << bit
                        if value >> bit & 1:
                            delta[lane] ^= mask
                    expected.append((left, state, ops, *delta, clear, i in folded))
                if state == 2:
                    selected = True
        path = self.exe.with_suffix(".txt")
        path.write_text("\n".join(rows) + "\n")
        result = subprocess.run(
            ["vvp", self.exe, f"+INPUT={path}"],
            capture_output=True,
            text=True,
            check=True,
        )
        trace = [line for line in result.stdout.splitlines() if line.startswith("L ")]
        self.assertEqual(len(trace), len(rows))
        for line, target, row in zip(trace, expected, rows, strict=True):
            fid, state, kind, n, data, fs, ds, clear = (
                int(x, 16) for x in line.split()[1:]
            )
            folded = bool(n <= 2 and data >> 95)
            if folded:
                data ^= 1 << 95
            ops = []
            for _ in range(n):
                op = ("prep", "join", "read")[kind]
                a, b = SLOTS[data & 31], SLOTS[(data >> 5) & 31]
                basis = "ZXTY"[(data >> 10) & 3]
                if op == "read" and data >> 5 & 31:
                    self.assertEqual(data >> 5 & 31, 1)
                    ops.append((op, basis, a, "Z"))
                else:
                    ops.append((op, basis, a, b) if op == "join" else (op, basis, a))
                data >>= 12
            self.assertEqual(data, 0, row)
            self.assertEqual((FACTORY[fid], state, ops, fs, ds, clear, folded), target, row)

    def test_all_factory_data_pairs(self):
        fixtures = [
            (0, 0, 0, 0, "INIT"),
            (1, 0, 0, 0, "HOLD" if self.packed else "NARROW"),
            (2, 0, 0, 0, "T+Y"),
            (3, 1, 0, 0, "S+NARROW"),
            (3, 0, 0, 0, "DUMP+NARROW"),
            (31, 1, 0, 0, "S"),
            (31, 0, 0, 0, "DUMP"),
            (32, 1, 0, 0, "CHECK"),
            (33, 0, 0, 0, "WAIT_OUT"),
            (34, 0, 0, 0, "PORT"),
            (34, 0, 8, 0, "REJECT"),
            (0, 0, 0, 1, "HOLD"),
            (1, 0, 0, 1, "HOLD"),
            (41, 1, 0, 0, "HOLD"),
        ]
        self.compare(
            (block, route, head, checks, hot, 0, left)
            for block, head, checks, hot, left in fixtures
            for route in range(31)
        )

    def test_terminal_bases_and_meter_columns(self):
        data = tuple(f"D{i}" for i in range(5))
        cases = []
        for mask in range(32):
            name = Readout(mask)
            self.assertEqual(inputs(name), data)
            self.assertEqual(outputs(name), ())
            self.assertEqual(
                steps(name),
                [
                    [
                        ("read", "X" if mask & (1 << i) else "Z", q)
                        for i, q in enumerate(data)
                    ]
                ],
            )
            self.assertEqual(columns(name), ((1, 2, 4, 8, 16), {}, {}))
            for hot in (0, 1):
                # Selector 31 is H4 in the preceding Clifford block. Its
                # meaning changes to five X measurements at block 42.
                if mask == 31:
                    cases.append((41, mask, 0, 0, hot, 0, "HOLD"))
                cases.append((42, mask, 0, 0, hot, 0, "HOLD"))
        self.compare(cases, one_hot=True)

    def test_transferred_magic_state(self):
        data = tuple(f"D{i}" for i in range(5))
        self.assertEqual(inputs("TAKE"), (*data, "D5"))
        self.assertEqual(outputs("TAKE"), data)
        self.assertEqual(
            steps("TAKE"),
            [
                [("read", "Z", "D4")],
                [("prep", "X", "D4")],
                [("join", "Z", "D4", "D5")],
                [("read", "X", "D5")],
            ],
        )
        self.assertEqual(columns("TAKE"), ((1024, 16, 512), *columns("WAIT")[1:]))
        self.compare([(43, 0, 0, 0, 0, 0, "INIT+NARROW")], one_hot=True)

    def test_mid_circuit_measurement_and_reuse(self):
        cases = []
        for i in range(5):
            q = f"D{i}"
            for basis in "ZX":
                for reset in "ZXYT" if i == 4 else "ZX":
                    name = Measure(i, basis, reset)
                    self.assertEqual(inputs(name), inputs("WAIT"))
                    self.assertEqual(outputs(name), outputs("WAIT"))
                    self.assertEqual(
                        steps(name),
                        [
                            [("read", basis, q)],
                            [("prep", reset, q)],
                        ],
                    )
                    # The read consumes a sign on the retiring lifetime.
                    # The final signs are those of the replacement.
                    self.assertEqual(columns(name), ((1024,), *columns("WAIT")[1:]))
                    route = i | (basis == "X") << 3 | (reset in "XT") << 4
                    for hot in (0, 1):
                        cases.append(
                            (44, route, 0, 0, hot, 0, "HOLD", int(reset in "YT"))
                        )
                for enable in (0, 1):
                    # Block 45 updates the frame alone in either branch.
                    route = i | (basis == "Z") << 3 | enable << 4
                    cases.append((45, route, 0, 0, 0, 0, "HOLD"))
        with self.assertRaisesRegex(ValueError, "resolve"):
            columns(Measure(4, "Z", when=0))
        self.compare(cases, one_hot=True)

    def test_both_sign_sectors_on_y_reads_and_adaptive_continuations(self):
        cases = [(44, route, 0, 0, 0, 0, "HOLD") for route in (7, 23)]
        cases += [
            (46, route, 0, 0, 0, dock, "HOLD") for route in (0, 1) for dock in (0, 1)
        ]
        self.compare(cases, one_hot=True)

    def test_single_sign_columns_and_both_dock_continuations(self):
        cases = [
            (i, i % 31, i & 1, 0, 0, 0, "S+NARROW" if i & 1 else "T+Y")
            for i in range(2, 31)
        ]
        cases += [
            (0, 1, 0, 0, 0, 0, "INIT"),
            (1, 0, 0, 0, 0, 0, "HOLD" if self.packed else "NARROW"),
            (3, 0, 0, 0, 0, 0, "DUMP+NARROW"),
            (31, 0, 1, 0, 0, 0, "S"),
            (31, 0, 0, 0, 0, 0, "DUMP"),
            (32, 0, 0, 0, 0, 0, "CHECK"),
            (33, 0, 0, 0, 0, 0, "WAIT_OUT"),
            (34, 0, 0, 0, 0, 0, "PORT"),
            (34, 0, 0, 1, 0, 0, "REJECT"),
            (36, 1, 0, 0, 0, 0, "HOLD"),
            (35, 0, 0, 0, 0, 0, "INIT+NARROW"),
            (35, 0, 0, 0, 0, 1, "INIT+NARROW"),
        ]
        self.compare(cases, one_hot=True)
