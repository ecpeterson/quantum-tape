"""Explain a recorded hit using the physical readouts on the two gate lanes.

This is an archive export after simulation. It has no connection to the RTL
drive path. The gate and comparison compilers independently provide the
site of an operand and its position in the acquired records.
"""

from functools import lru_cache

from .walk_pair_cover import NAMES
from .walk_pair_gates import _ticks
from .walk_pair_parities import _comparisons, _source
from .walk_pair_parts import part


@lru_cache(maxsize=15)
def _instructions(name):
    code = NAMES.index(name) + 1
    _, circuit = _source(code)
    rows = list(_comparisons(code))
    probes = [r[2] for r in rows]
    locations = [[] for _ in rows]
    for tick, group in enumerate(_ticks(name, circuit.without_noise())):
        for op, bundle in group:
            if op in ("M", "MX"):
                for (q,) in bundle:
                    locations[tick // 6].append((tick % 6 + 1, op == "MX", q))
    recipes = [None] * (circuit.num_detectors + 1)
    for t, (base, raw, prefix, sectors) in enumerate(rows):
        if len(locations[t]) + prefix != raw:
            raise ValueError(("readout length", name, t))
        for sector in sectors:
            for offset, taps in sector:
                recipes[base + offset] = (t, taps)
    return locations, probes, recipes


def terms(row, stimulus, trace):
    """Return [time, layer, kind, lab x, lab y, bit] per term of each hit."""
    frames = [[int(x, 16) for x in line.split()] for line in stimulus.splitlines()[1:]]
    check_packets(row, frames, trace)
    names = row["rtl"]["machine"]["templates"]
    end = row["laps"] * 112
    ports, successor, blocks = {}, {}, []
    for i, name in enumerate(names):
        piece = part(7, name)
        tail = i >= len(names) - 3
        lane = i % 2 if not tail else int(i == len(names) - 1)
        start = 112 * (i // 2) if not tail else end - 224 + 112 * int(i == len(names) - 2)
        blocks.append((start, lane, name))
        if start:
            for j, (x, y) in enumerate(piece.inputs, 1):
                successor[ports.pop((start, x, y + 32 * lane))] = (i, j)
        for j, (x, y) in enumerate(piece.outputs, 1 + len(piece.pos) - len(piece.outputs)):
            ports[start + piece.rows, x, y + 32 * lane] = (i, j)

    def operands(i, local):
        start, lane, name = blocks[i]
        sites, probes, recipes = _instructions(name)
        dt, word = recipes[local]
        for k in range(5):
            tap = (word >> (12 * k)) & 4095
            age, index = divmod(tap, 1024)
            if age == 3:
                if index == 0:
                    yield [start + dt, 0, "sign", 0, 0, 1]
                continue
            r = dt - age
            t = start + r
            column = lane + (0 if t == end else 2)
            result = (frames[t][column] >> index) & 1
            if index < probes[r]:
                if t == end:
                    yield [t, 0, "probe", 0, 0, result]
                elif result:
                    raise ValueError("unexpected internal probe")
                continue
            layer, is_x, q = sites[r][index - probes[r]]
            y, x = divmod(q, 56)
            yield [t, layer, "X" if is_x else "Z", 2 * x + y % 2, y + 32 * lane, result]

    hits = []
    for line in trace:
        if line.startswith("H "):
            _, _, _, key, packed = line.split()
            hits.append((int(packed, 16), int(key, 16)))
    result = []
    for point, key in sorted(hits):
        owner = divmod(key, 1 << 20)
        reads = list(operands(*owner))
        if owner in successor:
            reads.extend(operands(*successor[owner]))
        if not sum(r[-1] for r in reads) % 2 or max(r[0] for r in reads) > point >> 32:
            raise ValueError(("invalid XOR for recorded detector", owner, reads))
        result.append(sorted(reads))
    if len(result) != len(row["hits"]):
        raise ValueError("missing readout equation")
    return result


@lru_cache(maxsize=15)
def _converter(name):
    """Independent check of all record terms using Stim, including zero offsets."""
    import numpy as np

    c = _source(NAMES.index(name) + 1)[1].without_noise()
    converter = c.compile_m2d_converter()
    zero = np.zeros((1, c.num_measurements), dtype=bool)
    _, offset = converter.convert(measurements=zero, separate_observables=True)
    return converter, offset, c.num_measurements


def check_packets(row, frames, trace):
    """Check both accumulators at each lap end, including the selected FIX prefix."""
    import numpy as np
    from .walk_pair_parities import counts

    names = row["rtl"]["machine"]["templates"]
    packets = [tuple(map(int, line.split()[1:])) for line in trace if line.startswith("A ")]
    if len(packets) != row["laps"]:
        raise ValueError("missing logical flow records")
    for i, name in enumerate(names):
        tail = i >= len(names) - 3
        computer = i % 2 if not tail else int(i == len(names) - 1)
        lap = i // 2 if not tail else row["laps"] - 2 + int(i == len(names) - 2)
        converter, offset, n = _converter(name)
        record = np.zeros((1, n), dtype=bool)
        at = 0
        for dt, count in enumerate(counts(NAMES.index(name) + 1)[:-1]):
            raw = frames[lap * 112 + dt][2 + computer]
            if raw >> count:
                raise ValueError("nonzero measurement padding")
            record[0, at : at + count] = np.unpackbits(
                np.frombuffer(raw.to_bytes(128, "little"), dtype=np.uint8), bitorder="little"
            )[:count]
            at += count
            if dt % 112 == 111:
                t, factory, data = packets[lap + dt // 112]
                _, obs = converter.convert(measurements=record, separate_observables=True)
                ref = int.from_bytes(np.packbits(obs ^ offset, bitorder="little"), "little")
                if t != lap * 112 + dt or ref != (data if computer else factory):
                    raise ValueError(("wrong logical record", name, t, ref, factory, data))
