"""Compile the fixed d=7 cultivation station and run it in streaming RTL.

Generate synthesis ROMs with `python -m php.walk_lake_cultivator_rtl BUILD`.
Use Cultivator(BUILD) as a context manager to share one Icarus session.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
from numbers import Integral
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .walk_circuit import data_sites
from .walk_lake_cultivation import position
from .walk_lake_cultivation_install import installed
from .walk_lake_cultivation_seed import _DATA
from .walk_lake_station_gates import _SINGLE

_ROOT = Path(__file__).resolve().parents[1]
# S_DAG in the stabilizer surrogate represents a positive pi/4 rotation.
_PHASE_CODES = {"S_DAG": 24, "S": 25}


@dataclass(frozen=True)
class Program:
    gates: tuple[int, ...]  # 5 bits per site, F7 followed by F0
    taps: tuple[tuple[int, int], ...]  # (layer, site) per record bit
    masks: tuple[int, ...]  # detectors, X/Z feedforward and final face


def _slot(q):
    x, y = q
    if not (-16 <= x < 16 and 0 <= y < 16 and x % 2 == y % 2):
        raise ValueError("site outside the cultivation station")
    return 128 * (x >= 0) + 8 * y + (x % 16) // 2


def _mask(terms):
    word = 0
    for i in terms:
        if not 0 <= i < 304:
            raise ValueError("unknown measurement")
        word ^= 1 << i
    return word


def compile_station(source):
    """Validate occupancy and translate the installed circuit to physical commands."""
    live, row = set(), {}
    gates, taps, angles = [], [], []
    for op in source.body:
        name = op.name
        if name in ("QUBIT_COORDS", "DETECTOR"):
            continue
        if name == "TICK":
            if not op.tag:
                for q in live:
                    row.setdefault(q, _SINGLE["I"])
                gates.append(sum(cmd << (5 * _slot(q)) for q, cmd in row.items()))
                row.clear()
                if len(gates) == 35:
                    # This spectator is traced out at the end of the prefix.
                    live.remove((-2, 6))
            continue
        targets = op.targets_copy()
        if (op.gate_args_copy() or name not in {"R", "RX", "M", "MX", "CX", "S", "S_DAG"}
                or any(not t.is_qubit_target or t.is_inverted_result_target for t in targets)):
            raise ValueError(f"unexpected station instruction {op}")
        native = [source.coords[t.value] for t in targets]
        qs = list(map(position, native))
        if len(set(qs)) != len(qs) or not row.keys().isdisjoint(qs):
            raise ValueError("two commands on a station wire")
        if name in ("R", "RX"):
            live.update(qs)
        elif not live.issuperset(qs):
            raise ValueError("uninitialized station wire")
        elif name in ("M", "MX"):
            live.difference_update(qs)
            taps.extend((len(gates), _slot(q)) for q in qs)
        if name == "CX":
            for a, b in zip(qs[::2], qs[1::2], strict=True):
                (x, y), (u, v) = a, b
                if abs(x - u) != 1 or abs(y - v) != 1:
                    raise ValueError("nonlocal station gate")
                direction = 2 * (v > y) + (u > x)
                row[a], row[b] = 6 + direction, 10 + (3 - direction)
        elif name in _PHASE_CODES:
            angles.extend((len(gates), name, q) for q in native)
            row.update((q, _PHASE_CODES[name]) for q in qs)
        else:
            row.update((q, _SINGLE[name]) for q in qs)

    expected = [(8, "S_DAG", (2, 12))]
    expected += [(23, "S_DAG", q) for q in _DATA]
    expected += [(34, "S", q) for q in _DATA]
    if Counter(angles) != Counter(expected):
        raise ValueError("incorrect T/T-dagger schedule")
    if (row or len(gates) != 77 or len(taps) != 304
            or live != set(data_sites(7))
            or len(source.detectors) != 269 or len(source.face) != 48):
        raise ValueError("wrong station cut")
    masks = tuple(map(_mask, (*source.detectors, source.x, source.z)))
    masks += tuple(_mask([bit]) for bit in source.face)
    return Program(tuple(gates), tuple(taps), masks)


def write_roms(build):
    program = compile_station(installed())
    build = Path(build)
    build.mkdir(parents=True, exist_ok=True)
    taps = ((layer << 8) | site for layer, site in program.taps)
    for name, words, width in (("gates", program.gates, 320), ("taps", taps, 4),
                               ("masks", program.masks, 76)):
        (build / f"cultivation_{name}.hex").write_text(
            "".join(f"{word:0{width}x}\n" for word in words))
    return program


def pin_rows(reports, taps):
    """Drive only the measured sites. Poison every other input with X."""
    if isinstance(reports, Integral):
        if not 0 <= reports < 1 << len(taps):
            raise ValueError("expected a 304-bit record")
        reports = [(int(reports) >> k) & 1 for k in range(len(taps))]
    signals = [["x"] * 256 for _ in range(77)]
    for value, (layer, site) in zip(reports, taps, strict=True):
        if value not in (0, 1):
            raise ValueError("non-binary measurement")
        signals[layer][255 - site] = str(int(value))
    return "\n".join("".join(bits) for bits in signals)


class Cultivator:
    """One protected station. Each start(limit) opens a new lap-aligned request."""

    def __init__(self, build=None):
        self._build = build
        self._tmp = None
        self._open = False

    def __enter__(self):
        if self._build is None:
            self._tmp = TemporaryDirectory()
        build = Path(self._tmp.name if self._tmp else self._build).resolve()
        self.program = write_roms(build)
        subprocess.run([
            "iverilog", "-g2012", "-s", "walk_lake_cultivator_tb", "-o", "station.vvp",
            _ROOT / "rtl/walk_lake_control_vote.sv", _ROOT / "rtl/walk_lake_cultivator.sv",
            _ROOT / "tests/walk_lake_cultivator_tb.sv",
        ], cwd=build, check=True)
        self._proc = subprocess.Popen(["vvp", "-N", "station.vvp"], cwd=build,
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      text=True, bufsize=1)
        return self

    def __exit__(self, kind, error, tb):
        try:
            if self._proc.poll() is None:
                self._proc.communicate("3\n")
            if kind is None and self._proc.returncode:
                raise RuntimeError("station simulation failed")
        finally:
            self._proc.stdin.close()
            self._proc.stdout.close()
            if self._tmp:
                self._tmp.cleanup()

    def _read(self, token):
        line = self._proc.stdout.readline().split()
        if not line or line[0] != token:
            raise RuntimeError(f"expected station {token}, got {line}")
        return line[1:]

    def start(self, limit, *, rearm=False):
        """Start a request. Rearm preserves the live rails and isolation state."""
        if self._open:
            raise RuntimeError("active station request")
        if type(limit) is not int or not 1 <= limit <= 255:
            raise ValueError("station attempt limit must be 1..255")
        print(4 if rearm else 1, limit, file=self._proc.stdin, flush=True)
        self._read("READY")
        self._open = True

    def attempt(self, reports, upset=False):
        """Use 304 bits in Stim order, or an integer with record 0 in bit 0.

        upset=True flips one rail's first report. The bench also permits mask 2
        (another rail) and 3 (both), for testing fail-closed loss of quorum.
        The frame and face are diagnostic only unless accepted is true.
        """
        if not self._open:
            raise RuntimeError("no active station request")
        if not isinstance(upset, int) or not 0 <= upset <= 3:
            raise ValueError("invalid upset mask")
        print(2, int(upset), pin_rows(reports, self.program.taps), file=self._proc.stdin, flush=True)
        self.last_gates = tuple(int(self._read("G")[0], 16) for _ in self.program.gates)
        fault, accept, end, frame, face, det, tick, isolated, mask = self._read("RESULT")
        if int(fault) or self.last_gates != self.program.gates:
            self._open = False
            raise RuntimeError("station quorum or gate failure")
        self.last_mask = int(mask, 16)
        self._open = not (int(accept) or int(end))
        return dict(accepted=bool(int(accept)), exhausted=bool(int(end)), frame=int(frame, 16),
                    face=int(face, 16), detectors=int(det, 16), tick=int(tick), isolated=int(isolated))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    write_roms(parser.parse_args().build)
