"""Off-board compiler and reference playback of one five-register Clifford lap.

One local byte drives one d-comparison surgery window. The host chooses *all*
the moves. An installation has seven pitches per ring and two spare columns.
No route search, operand addresses or logical gate names cross the wire.
"""

from binascii import hexlify
from enum import IntEnum
from itertools import combinations, permutations

from .walk_drive import Window

N = 7
REGISTERS = range(5)
SLOTS = 13


class Op(IntEnum):
    WALK = 0
    DOWN = 1
    UP = 2
    RIGHT = 3
    LEFT = 4
    TURN = 5
    SPLIT = 6
    JOIN_RIGHT = 7
    JOIN_LEFT = 8


def crc8(data):
    """MSB first, zero seed and final XOR, polynomial x^8+x^2+x+1."""
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc << 1 & 255) ^ (7 if crc & 128 else 0)
    return crc


def _station(op, i):
    """Only the fixed, local command dictionary is needed during playback."""
    pair = op in (Op.RIGHT, Op.LEFT, Op.TURN, Op.JOIN_RIGHT, Op.JOIN_LEFT)
    if i not in REGISTERS or (pair and i + 1 not in REGISTERS):
        raise ValueError("bad station")
    j, u, v = i + 1, i + N, i + N + 1
    if op == Op.WALK:
        if i:
            raise ValueError("reserved memory field")
        return Window()
    if op == Op.DOWN:
        return Window(((i, u),), {u: "Z"}, {i: "Z"})
    if op == Op.UP:
        return Window(((i, u),), {i: "Z"}, {u: "Z"})
    if op == Op.TURN:
        return Window(((j, v), (i, u)), {j: "Z", u: "Z"}, {v: "Z", i: "Z"})
    if op in (Op.RIGHT, Op.LEFT):
        a, b = ((i, v), (j, u)) if op == Op.RIGHT else ((j, u), (i, v))
        return Window(((i, j), (u, v)), dict.fromkeys(a, "X"), dict.fromkeys(b, "X"))
    if op == Op.SPLIT:
        return Window(((i, u),), {u: "Z"})
    if op in (Op.JOIN_RIGHT, Op.JOIN_LEFT):
        return Window(((i, j),), read={j if op == Op.JOIN_RIGHT else i: "X"})
    raise ValueError("unknown local command")


def decode(packet):
    """CRC and field checks match the replay circuit. Occupancy is a host check."""
    if len(packet) != SLOTS + 1 or packet[-1] != crc8(packet[:-1]) ^ 0xFF:
        raise ValueError("packet length or checksum mismatch")
    return tuple(_station(Op(b >> 3), b & 7) for b in packet[:-1])


def pack(steps):
    """Assemble a host-authored local schedule, including zero padding."""
    data = bytearray()
    live = set(REGISTERS)
    for op, i in steps:
        w = _station(Op(op), i)
        if not live.isdisjoint(w.prep):
            raise ValueError("preparation would overwrite data")
        live.update(w.prep)
        if not all({a, b} <= live for a, b in w.joins) or not w.read.keys() <= live:
            raise ValueError("station needs a missing patch")
        live.difference_update(w.read)
        data.append(op << 3 | i)
    if live != set(REGISTERS) or len(data) > SLOTS:
        raise ValueError("lap must restore the register file within 13 windows")
    data.extend(bytes(SLOTS - len(data)))
    # A silent or stuck-low pin must not be accepted as walking memory.
    data.append(crc8(data) ^ 0xFF)
    return bytes(data)


def _sweep(i, j):
    """Advance the payload below the data while shifting its neighbors back."""
    if i == j:
        return []
    delta = 1 if i < j else -1
    direction = Op.RIGHT if i < j else Op.LEFT
    return [
        (Op.DOWN, i),
        *((direction, min(k, k + delta)) for k in range(i, j, delta)),
        (Op.UP, j),
    ]


def compile_gate(kind, a, b):
    """CX uses (control, target). SWAP exchanges just the endpoints."""
    if any(type(i) is not int or i not in REGISTERS for i in (a, b)) or a == b:
        raise ValueError("need two distinct registers in 0..4")
    i, j = sorted((a, b))
    if kind == "SWAP":
        path = _sweep(i, j)
        if j > i + 1:
            # Raise the first payload as the second descends one column back.
            path[-1] = (Op.TURN, j - 1)
            path += _sweep(j - 1, i)[1:]
        return pack(path)
    if kind != "CX":
        raise ValueError("expected CX or SWAP")
    target = j if b == j else j - 1
    return pack(
        [
            *_sweep(i, j - 1),
            (Op.SPLIT, target),
            (Op.JOIN_RIGHT if target == j else Op.JOIN_LEFT, j - 1),
            (Op.UP, target),
            *_sweep(j - 1, i),
        ]
    )


def gates():
    for a, b in permutations(REGISTERS, 2):
        yield "CX", a, b
    for a, b in combinations(REGISTERS, 2):
        yield "SWAP", a, b


def compile_program(gates):
    """Concatenated 112-bit packets ready for MSB-first playback."""
    return b"".join(compile_gate(*gate) for gate in gates)


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "program", type=Path, help="text file with one CX or SWAP and two columns per line"
    )
    parser.add_argument("-o", "--output", type=Path, help="emit raw bytes instead of hex")
    args = parser.parse_args()
    ops = []
    for line in args.program.read_text().splitlines():
        fields = line.split("#")[0].split()
        if fields:
            name, x, y = fields
            ops.append((name, int(x), int(y)))
    packets = compile_program(ops)
    if args.output:
        args.output.write_bytes(packets)
    else:
        for start in range(0, len(packets), 14):
            print(hexlify(packets[start : start + 14], b" ").decode())
