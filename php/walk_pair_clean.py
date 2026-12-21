"""Shift all signed lines of the two-ring receiver against actual detector rows.

The symbolic calculation uses the small window schedule, independently of
distance or the physical frame compiler. The record check reads the emitted
measurement indices, including open probes and the stationary Y transition.
"""

from collections import defaultdict
from dataclasses import dataclass
from itertools import product
import json
from pathlib import Path

import stim

from .walk_address import compile_gate, decode
from .walk_address_noise import Job
from .walk_circuit import step
from .walk_clean_flow import bit, detector_basis, reduce_records, require, strips
from .walk_drive import Window
from .walk_pair import cx
from .walk_pair_audit import _sign
from .walk_pair_consumer import build, schedule
from .walk_pair_port import build as port
from .walk_ring_port import path, schedule as bell
from .walk_source import source


@dataclass
class Block:
    window: Window
    end: dict
    sheets: dict
    reads: dict
    y: int


def interfaces(d, name):
    """Return windows and the required X/Z line coefficients on each square."""
    p = 2 * d + 2
    output = {(i, b): bit(i, b) for i in range(5) for b in "XZ"}
    if name == "PORT":
        stations = [Window(rounds=6 * p), *bell(d)]
        return stations, {(0, "X"): 2, (0, "Z"): 1}, {(path()[-1], "X"): 2, (path()[-1], "Z"): 1}
    if name == "CX":
        stations = list(decode(compile_gate("CX", 0, 4)))
        stations.append(Window(rounds=7 * p - d * len(stations)))
        return stations, {k: cx(m) for k, m in output.items()}, output
    require(name in ("FIX0", "FIX1"), name)
    j = int(name[-1])
    incoming = {k: _sign(1, m, j) for k, m in output.items()}
    incoming[5, "Z"], incoming[5, "X"] = _sign(0, 1, j), _sign(0, 2, j)
    return list(schedule(d, j)), incoming, output


def transpose(d, name):
    """Solve for every sheet and destructive read coefficient simultaneously.

    Low 11 bits are assigned packet masks. Each higher bit represents an
    unknown mask. Equations express compatibility at every cut.
    """
    windows, incoming, outgoing = interfaces(d, name)
    pivots = {}
    next_bit = 11

    def variable():
        nonlocal next_bit
        next_bit += 1
        return 1 << (next_bit - 1)

    def reduce(m):
        while (v := m.bit_length() - 1) in pivots:
            m ^= pivots[v]
        return m

    def zero(m):
        r = reduce(m)
        if r:
            require(r >= 1 << 11, name, "incompatible lines", r)
            pivots[r.bit_length() - 1] = r

    current = outgoing.copy()
    blocks = []
    for win in reversed(windows):
        reads = {}
        for i, axis in win.read.items():
            require((i, "X") not in current, name, i)
            reads[i] = variable()
            for b in "XZ":
                current[i, b] = reads[i] if axis == b else 0
        end = current.copy()
        sheets = {}
        for i, k in win.joins:
            same, other = ("X", "Z") if k - i == 7 else ("Z", "X")
            zero(current[i, other] ^ current[k, other])
            sheets[i, k] = m = variable()
            current[i, same] ^= m
            current[k, same] ^= m
        for i, b in win.prep.items():
            zero(current[i, "Z" if b == "X" else "X"])
            del current[i, "X"], current[i, "Z"]
        y = 0
        for i in win.load:
            require(i == 5 and len(win.load) == 1, name, i)
            y = current.pop((i, "X"))
            zero(y ^ current.pop((i, "Z")))
        blocks.append(Block(win, end, sheets, reads, y))
    require(current.keys() == incoming.keys(), name, current.keys())
    for k, m in current.items():
        zero(m ^ incoming[k])
    require(len(pivots) == next_bit - 11, name, "underdetermined", next_bit - 11 - len(pivots))
    for block in blocks:
        block.y = reduce(block.y)
        for table in (block.end, block.sheets, block.reads):
            for k in table:
                table[k] = reduce(table[k])
    return incoming, outgoing, blocks[::-1]


def logical(d=7):
    out = {}
    for name in ("PORT", "CX", "FIX0", "FIX1"):
        incoming, _, blocks = transpose(d, name)
        if name.startswith("FIX"):
            require(blocks[0].sheets[4, 5] == 1024 and blocks[0].reads[5] == 544, name)
            require(blocks[2].y == int(name[-1]) * 544, name, "Y")
            for b, mask in [("Z", 1), ("X", 2)]:
                require(incoming[5, b] == _sign(0, mask, int(name[-1])), name, b)
        out[name] = dict(
            input={b + str(i): m for (i, b), m in sorted(incoming.items())},
            windows=[
                dict(joins={f"{i}-{k}": m for (i, k), m in w.sheets.items()}, reads=w.reads, y=w.y)
                for w in blocks
            ],
        )
    return out


def _annotated(d, name):
    if name == "PORT":
        q = port(d)
        ids = {v: k for k, v in q.drive.ids.items()}
    elif name == "CX":
        q = Job(d, [("CX", 0, 4)])
        ids = {
            i: tuple(map(int, s))
            for i, s in q.code.tile.circuit.get_final_qubit_coordinates().items()
        }
        patch = sorted(q.code.tile.incoming)
        return q.annotated(0).without_noise(), ids, patch, patch
    else:
        q = build(d, int(name[-1]))
        ids = {v: k for k, v in q.channel.ids.items()}
    return q.annotated(0).without_noise(), ids, q.inputs, q.outputs


def records(d, name):
    """Extract reported signs and physical meter coordinates from Stim."""
    circuit, coords, inputs, outputs = _annotated(d, name)
    p = 2 * d + 2
    raw, y, terms = {}, [], defaultdict(int)
    n = tick = 0
    for op in circuit:
        if op.name == "TICK":
            tick += 1
        elif op.name in ("M", "MX"):
            t = (tick - 1) // 6
            for k, u in enumerate(op.targets_copy()):
                x, z = coords[u.value]
                if name.startswith("FIX") and 6 * p <= t < 7 * p and z < p and 5 * p <= x < 6 * p:
                    y.append(n + k)
                else:
                    require((t, x, z) not in raw, name, t, x, z)
                    raw[t, x, z] = n + k
        elif op.name == "OBSERVABLE_INCLUDE":
            m = 1 << int(op.gate_args_copy()[0])
            for u in op.targets_copy():
                if u.is_measurement_record_target:
                    terms[n + u.value] ^= m
        n += op.num_measurements
    require(n == len(raw) + len(y) + len(inputs) + len(outputs), name, n)
    if name.startswith("FIX"):
        require(len(y) == source(d).num_measurements, name, len(y))
    ports = (dict(zip(inputs, range(len(inputs)))), dict(zip(outputs, range(n - len(outputs), n))))
    return raw, y, terms, ports, detector_basis(circuit), n


def deform(d, name, cache, choice, *, omit_y=False):
    """Build a shifted representative and eliminate its record difference."""
    raw, yids, old, ports, basis, n = cache
    row, col, when = choice
    require(0 <= row < d and 0 <= col < d and when >= 0, choice)
    pitch = 2 * d + 2
    width = 7 * pitch
    incoming, outgoing, blocks = transpose(d, name)
    terms = old.copy()
    offsets = {"X": row, "Z": col}
    for table, masks in zip(ports, (incoming, outgoing), strict=True):
        for (i, b), m in masks.items():
            for q in strips(d, i, b, offsets[b], width):
                terms[table[q]] ^= m
    t = 0
    for block in blocks:
        spec = block.window
        if block.y:
            s = source(d)
            for k in s.sign:
                if not omit_y or k != s.sign[0]:
                    terms[yids[k]] ^= block.y
            for b in "XZ":
                for center in strips(d, 0, b, offsets[b], width):
                    for k in s.checks[center]:
                        terms[yids[k]] ^= block.y

        duration = spec.rounds or d
        k = when % duration
        paired = {i for ij in spec.joins for i in ij}
        parts = list(spec.joins) + [(i, None) for i, b in block.end if b == "X" and i not in paired]
        for u in range(duration):
            for i, j in parts:
                a = t
                vertical = j == i + 7
                h = 2 * d + 1 if vertical else d
                w = 2 * d + 1 if j is not None and not vertical else d
                g = step(h, t % 2, width=w)
                dx, dy = a - a % 2 + (i % 7) * pitch, (i // 7) * pitch

                def add(q, value):
                    if value:
                        pos = (q[0] + dx) % width, q[1] + dy
                        terms[raw[t, *pos]] ^= value

                def carry(basis, line, mask):
                    for q in g.measure:
                        if g.measure[q] == basis and q[0] % 2 != a % 2:
                            if (q[1] - a % 2 if basis == "X" else q[0] - a % 2) == 2 * line + 1:
                                add(q, mask)

                def jump(basis, lo, hi, mask):
                    for q, sites in g.contract.items():
                        x, y = (q[0] - a % 2) // 2, (q[1] - a % 2) // 2
                        if (x + y) % 2 == (basis == "X") and lo < (y if basis == "X" else x) <= hi:
                            for site in sites:
                                add(site, mask)

                if j is not None:
                    b, mask = ("X" if vertical else "Z"), block.sheets[i, j]
                    other = "Z" if vertical else "X"
                    index = offsets[b]
                    if u == k:
                        jump(b, index, index + d + 1, mask)
                    for z, slot in enumerate((i, j)):
                        carry(b, index + z * (d + 1), block.end[slot, b] ^ (mask if u < k else 0))
                    carry(other, offsets[other], block.end[i, other])
                    if u == duration - 1:
                        # Output sites use the motion from local phase t%2.
                        x, y = (col, d) if vertical else (d, row)
                        add((2 * x + 1 + t % 2 + 1, 2 * y + 1 + (t + 1) % 2), block.end[i, other])
                else:
                    for b in "XZ":
                        carry(b, offsets[b], block.end[i, b])
            if u == duration - 1:
                for i, b in spec.read.items():
                    mask = block.reads[i]
                    for site in range(d):
                        x, y = (site, row) if b == "X" else (col, site)
                        q = (
                            (pitch * (i % 7) + 2 * x + 1 + t + 1) % width,
                            pitch * (i // 7) + 2 * y + 1 + (t + 1) % 2,
                        )
                        terms[raw[t, *q]] ^= mask
            t += 1
    require(t == width * (1 + name.startswith("FIX")), t)
    return reduce_records(terms, basis, n)


def audit(d, name):
    cache = records(d, name)
    choices = (
        list(product(range(d), repeat=3))
        if d == 3
        else [
            (0, 0, 0),
            (d - 1, d - 1, d - 1),
            (0, d - 1, 1),
            (d - 1, 0, d // 2),
            *((r, c, d - 1) for r, c in product((d // 4, 3 * d // 4), repeat=2)),
        ]
    )
    counts = [deform(d, name, cache, choice) for choice in choices]
    return dict(
        d=d,
        name=name,
        rank=len(cache[-2]),
        reports=cache[-1],
        shifts=len(counts),
        pivots=[min(counts), max(counts)],
    )


if __name__ == "__main__":
    summary = logical()
    cases = []
    for d in (3, 5, 7, 9):
        require(logical(d) == summary, d)
        for name in summary:
            cases.append(audit(d, name))
            print(cases[-1], flush=True)
    path = Path(__file__).resolve().parents[1] / "docs/walk-pair-clean.json"
    path.write_text(
        json.dumps(dict(stim=stim.__version__, logical=summary, checks=cases), indent=2) + "\n"
    )
