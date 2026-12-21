"""Readout comparisons for the distance-seven gate sequencer.

An instruction has a contiguous list of detectors per sector. Its parity
operands are measurement ordinals in the same six-tick row as the gate
emitter, or either of the preceding two rows. No shot enters this compiler.
The first and last rows include the virtual MPP ports of open Stim pieces.
"""

from functools import lru_cache
from pathlib import Path

import numpy as np
import stim

from .walk_pair_cover import NAMES
from .walk_pair_parts import _path, part
from .walk_teleport_factory import _cache_dir


def _source(code):
    """Read just the gate schedule and detector positions from the piece cache."""
    if not 1 <= code <= len(NAMES):
        raise ValueError("unknown instruction")
    name = NAMES[code - 1]
    if name in ("CX", "PORT", "FIX0", "FIX1"):
        path = _path(7, name)
    else:
        path = _cache_dir() / f"d7-{name}.npz"
    if not path.exists():
        part(7, name)
    with np.load(path, allow_pickle=False) as data:
        return data["pos"].tolist(), stim.Circuit(data["circuit"].tobytes().decode())


@lru_cache(maxsize=15)
def reference(name):
    """Noiseless gauge for physical measurements of each open circuit."""
    _, circuit = _source(NAMES.index(name) + 1)
    # The CSS-only schedules have an all-positive reference. The Y
    # preparation can set negative check signs, including on an output cut.
    if name in ("FIX0", "FIX1", "T+Y"):
        return circuit.reference_sample()
    return np.zeros(circuit.num_measurements, dtype=bool)


def _comparisons(code):
    """Yield each row's one-based detector base, readout counts and XOR operands."""
    pos, circuit = _source(code)
    ideal = reference(NAMES[code - 1])
    rows = circuit.num_ticks // 6
    if rows not in (112, 224) or rows * 6 != circuit.num_ticks:
        raise ValueError("unexpected schedule length")
    raw = [0] * (rows + 1)
    mpp = [0] * (rows + 1)
    sectors = [[[] for _ in range(4)] for _ in raw]
    base = [0] * len(raw)
    wires = []
    tick = index = through = 0
    for op in circuit:
        if op.name == "TICK":
            tick += 1
        elif op.num_measurements:
            if op.name == "MPP":
                if tick not in (0, circuit.num_ticks):
                    raise ValueError("MPP inside a schedule")
                t = tick // 6
                mpp[t] += op.num_measurements
            elif op.name in ("MX", "M") and tick > 0:
                t = (tick - 1) // 6
            else:
                raise ValueError("unsupported readout")
            start = raw[t]
            raw[t] += op.num_measurements
            wires.extend((t, j) for j in range(start, raw[t]))
        elif op.name == "DETECTOR":
            t, x, _ = pos[index]
            if not through <= t <= rows or not 0 <= x < 56:
                raise ValueError("bad detector position")
            through = t
            index += 1
            if not base[t]:
                base[t] = index
            taps = []
            negative = False
            for v in op.targets_copy():
                if not v.is_measurement_record_target or not -len(wires) <= v.value < 0:
                    raise ValueError("missing measurement")
                measured_at, ordinal = wires[v.value]
                negative ^= bool(ideal[len(wires) + v.value])
                age = t - measured_at
                if not 0 <= age <= 2:
                    raise ValueError("readout outside history")
                taps.append((age << 10) | ordinal)
            if negative:
                taps.append(0xC00)  # constant one in bank 3
            if not 1 <= len(taps) <= 5 or index - base[t] >= 512:
                raise ValueError("comparison too large")
            # 0xfff selects the constant zero bank for unused operands.
            taps = sorted(taps) + [0xFFF] * (5 - len(taps))
            recipe = sum(a << (12 * i) for i, a in enumerate(taps))
            sectors[t][x // 14].append((index - base[t], recipe))
    if index != len(pos) or index >= 65536 or max(raw) >= 1024 or max(mpp) >= 512:
        raise ValueError("readout or detector width")
    return zip(base, raw, mpp, sectors, strict=True)


@lru_cache(maxsize=1)
def _image():
    """Deduplicate row-relative lists and repeated five-input parity rules."""
    lists = {}
    operands = {}
    slots = []
    words = {}
    for code in range(1, len(NAMES) + 1):
        rows = []
        for base, raw, probes, sectors in _comparisons(code):
            descriptor = base | raw << 16 | probes << 26
            for s, entries in enumerate(sectors):
                if not entries:
                    continue
                k = tuple(entries)
                if k not in lists:
                    lists[k] = len(slots)
                    for offset, recipe in k:
                        index = operands.setdefault(recipe, len(operands))
                        slots.append(offset << 15 | index)
                if len(k) >= 256:
                    raise ValueError("too many slots in one sector")
                descriptor |= (lists[k] | len(k) << 18) << (35 + 26 * s)
            rows.append(descriptor)
        words[code] = tuple(rows)
    if len(slots) > 2**18 or len(operands) > 2**15:
        raise ValueError("comparison memory full")
    if words[NAMES.index("FIX0") + 1][:65] != words[NAMES.index("FIX1") + 1][:65]:
        raise ValueError("adaptive S measurement prefix differs")
    return words, tuple(slots), tuple(operands)


def descriptors(code):
    """139-bit comparison field of each station instruction, including the exit."""
    return _image()[0][code]


@lru_cache(maxsize=15)
def counts(code):
    """Raw Stim outcomes at each local time, including input/output MPP probes."""
    return tuple((word >> 16) & 1023 for word in descriptors(code))


def write(folder):
    """Write the two immutable ROMs. The caller packs descriptors with gate words."""
    words, slots, recipes = _image()
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "compare_slots.hex").write_text("".join(f"{x:06x}\n" for x in slots))
    (folder / "compare_parities.hex").write_text("".join(f"{x:015x}\n" for x in recipes))
    return dict(
        rows=sum(map(len, words.values())),
        slots=len(slots),
        recipes=len(recipes),
        bytes=3 * len(slots) + (60 * len(recipes) + 7) // 8,
    )
