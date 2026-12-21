"""Decode every stationary command independently of the ROM packer."""

import subprocess
import unittest
from collections import defaultdict
from importlib.util import find_spec
from itertools import product
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
HAVE = all(find_spec(m) for m in ("numpy", "stim", "pymatching"))
if HAVE:
    from php.walk_circuit import data_sites
    from php.walk_lake_sources import _circuit, _stationary
    from php.walk_lake_station_gates import _pack, station, write_rom
    from php.walk_lake_y_read import readout

KINDS = ("T", "Y", "MY")


def _reference(d, kind):
    """Inspect the actual simulation circuit with probes and noise removed."""
    reader = readout(d)
    if kind == "MY":
        circuit = reader.noisy(0.001).without_noise()
        coords = {v: q for q, v in reader.ids.items()}
    else:
        c, _ = _circuit(d, kind, 0.001, 0.0001, 0)
        circuit = c.without_noise()
        coords = {y * 7 * (d + 1) + x // 2: (x, y) for x, y in reader.ids}
    layers = []
    live = data_sites(d) if kind == "MY" else set()
    reports = []

    def close():
        if layers:
            for q in live:
                layers[-1].setdefault(q, "I")

    for op in circuit:
        if op.name in ("MPP", "DETECTOR", "OBSERVABLE_INCLUDE"):
            continue
        if op.name == "TICK":
            close()
            layers.append({})
            continue
        points = [coords[t.value] for t in op.targets_copy()]
        current = layers[-1]
        if op.name in ("CX", "CZ"):
            for a, b in zip(points[::2], points[1::2], strict=True):
                current[a] = (op.name, b)
                current[b] = ("target" if op.name == "CX" else "CZ", a)
            continue
        for q in points:
            # Stim simulates the open T seed using RX as a carrier.
            if kind == "T" and len(layers) == 1 and q == (1, 1):
                if op.name != "RX":
                    raise ValueError("missing carrier")
                current[q] = "RT"
            else:
                current[q] = op.name
            if op.name in ("M", "MX"):
                live.remove(q)
                x, y = q
                reports.append((*divmod(len(layers) - 1, 6), y * (d + 1) + x // 2))
            if op.name in ("R", "RX"):
                live.add(q)
    close()
    return layers, tuple(reports)


def _decode(d, anchor, offset, word):
    """Read absolute bus coordinates and translate to the station origin."""
    p = 2 * (d + 1)
    row, col = divmod(anchor, 7)
    layers = [{} for _ in range(6)]
    if word & 31 != 4:
        raise ValueError("missing spectator")
    word ^= 4
    # Scan eight commands at a time to avoid a giant shift per site.
    raw = word.to_bytes((word.bit_length() + 7) // 8, "little")
    names = {
        1: "I",
        2: "R",
        3: "RX",
        4: "M",
        5: "MX",
        14: "RT",
        15: "H",
        16: "C_XYZ",
        17: "C_ZYX",
        18: "SQRT_X",
        19: "SQRT_X_DAG",
    }
    for i in range(0, len(raw), 5):
        chunk = int.from_bytes(raw[i : i + 5], "little")
        for j in range(8):
            op = (chunk >> (5 * j)) & 31
            if not op:
                continue
            address, lane = divmod(8 * (i // 5) + j, p * (d + 1))
            layer, panel = divmod(address, 28)
            bank, column = divmod(panel, 7)
            if bank != row:
                raise ValueError("crossed tape")
            y, half = divmod(lane, d + 1)
            x = (p * (column - col) + 2 * half + y % 2 - offset) % (7 * p)
            if op in names:
                gate = names[op]
            else:
                base = 6 if op < 10 else 10 if op < 14 else 20
                if not 0 <= op - base < 4:
                    raise ValueError("unknown opcode")
                dx, dy = ((-1, -1), (1, -1), (-1, 1), (1, 1))[op - base]
                gate = ({6: "CX", 10: "target", 20: "CZ"}[base], (x + dx, y + dy))
            layers[layer][x, y] = gate
    return layers


@unittest.skipUnless(HAVE, "walking dependencies")
class StationGateTests(unittest.TestCase):
    def test_compiler_rejects_silent_seed_substitution_and_double_use(self):
        d = 7
        ids = readout(d).ids
        lines = _stationary(d, ids)[0]
        carrier = [line.replace("RT ", "RX ") for line in lines]
        with self.assertRaisesRegex(ValueError, "injection count"):
            _pack(d, "T", carrier, ids)
        with self.assertRaisesRegex(ValueError, "simultaneous"):
            _pack(d, "T", [*lines[:2], lines[1], *lines[2:]], ids)

    @unittest.skipUnless(which("iverilog") and which("vvp"), "Icarus Verilog")
    def test_all_station_gates_at_lab_coordinates(self):
        name = "walk_lake_station_gates_tb"
        for d in (3, 7, 9):
            with self.subTest(d=d), TemporaryDirectory() as folder:
                path = write_rom(Path(folder) / "station.hex", d)
                exe = Path(folder) / "simulation.vvp"
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-s",
                        name,
                        f"-P{name}.D={d}",
                        f'-P{name}.ROM="{path}"',
                        "-o",
                        exe,
                        ROOT / "rtl/walk_lake_station_gates.sv",
                        ROOT / f"tests/{name}.sv",
                    ],
                    check=True,
                )
                result = subprocess.run(
                    ["vvp", exe], capture_output=True, text=True, check=True
                )
                actual = defaultdict(list)
                tested = set()
                for line in result.stdout.splitlines():
                    if not line.startswith("G "):
                        continue
                    _, k, t, a, b, stream = line.split()
                    kind = KINDS[int(k)]
                    self.assertEqual(len(actual[kind]), int(t) * 6)
                    actual[kind].extend(_decode(d, int(a), int(b), int(stream, 16)))
                    tested.add((kind, int(b)))
                self.assertEqual(tested, set(product(KINDS, range(0, 2 * d + 2, 2))))
                for kind in KINDS:
                    expected, reports = _reference(d, kind)
                    self.assertEqual(station(d, kind).reports, reports)
                    self.assertEqual(len(actual[kind]), len(expected))
                    for t, (commands, reference) in enumerate(
                        zip(actual[kind], expected, strict=True)
                    ):
                        self.assertEqual(commands, reference, (d, kind, t))
