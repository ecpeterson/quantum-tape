"""Independent CX label reference for the walking register tests."""

from .walk_address import compile_gate, decode
from .walk_drive import Window
from .walk_program import dock_window, parallel


def labels(values):
    return {
        i: "⊕".join(ch for k, ch in enumerate("ABCDEJ") if n >> k & 1) for i, n in values.items()
    }


def frame(t, w, patches):
    return {
        "t": t,
        "patches": patches,
        "joins": w.joins,
        "prep": w.prep,
        "read": w.read,
        "park": w.park,
    }


def computer(d, name):
    """The CX labels follow the ideal basis path. J is the split variable."""
    lap = 14 * (d + 1)
    bits = {i: 1 << i for i in range(5)}
    if name != "memory" and name != "first":
        bits[4] ^= 1
    if name == "inject":
        w = Window(((4, 5),), read={5: "X"})
        return [
            frame(0, w, {**labels(bits), 5: "T"}),
            frame(d, Window(), labels(bits)),
        ]
    if name in ("memory", "hold"):
        return [frame(0, Window(), labels(bits))]

    frames = []
    commands = list(decode(compile_gate("CX", 0, 4)))
    for j, w in enumerate(commands):
        old = labels(bits)
        if not j and name in ("S", "DUMP"):
            old[5] = "Y"
            visible = parallel(w, dock_window(name))
        else:
            visible = w
        for i, b in w.prep.items():
            old[i] = "|+⟩" if b == "X" else "|0⟩"
        frames.append(frame(j * d, visible, old))
        for u, v in w.joins:
            if u in w.read or v in w.read:
                src, dst = (u, v) if u in w.read else (v, u)
                val = bits.pop(src)
                if dst in w.prep:
                    bits[dst] = val
                else:
                    assert val & 32
                    bits[7 + src] = val ^ 32 ^ bits[dst]
            else:
                bits[u] ^= 32
                bits[v] = 32
    expected = {i: 1 << i for i in range(5)}
    if name == "first":
        expected[4] ^= 1
    assert bits == expected and len(commands) * d < lap
    frames.append(frame(len(commands) * d, Window(), labels(bits)))
    return frames
