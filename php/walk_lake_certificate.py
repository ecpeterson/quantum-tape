"""Check the boundary formula of docs/walking-lake-threshold.md at every cut.

Compare two binary maps on the actual physical circuit. One propagates the
compiled ten signs and all entry taps backwards through the CX layers. The
other uses just the exposed data lines and the missing comparisons. Bits
10 and 11 simultaneously check total Z and X detection parity. There is no
sampling or decoder motion in this audit.
"""

import json
from collections import Counter
from itertools import chain

from .walk_circuit import _template, checks
from .walk_faults import _wire
from .walk_lake_compact import geometry
from .walk_lake_spaced import _layout, windows
from .walk_program import SLOTS


def _toggle(table, key, value):
    mask = table.get(key, 0) ^ value
    if mask:
        table[key] = mask
    else:
        table.pop(key, None)


def _compiled(geo, layout):
    """Collect the input/output Paulis and weights of physical records."""
    initial, raw, final, _, ports, rows = layout
    p = len(ports)
    n = sum(len(line.split()) - 1 for line in raw if line.startswith(("M ", "MX ")))
    rec = [0] * (n + 2 * p)
    incoming, outgoing = {}, {}
    taps = []
    width = SLOTS * (geo.d + 1)
    for t, row in enumerate([*rows, ports]):
        for x, y in row:
            # The transversal read is one half-step ahead of contraction.
            k = t + ((x - t) & 1)
            v = geo.vertex(t, (x - k) // 2 % width, (y - k % 2) // 2)
            taps.append(geo.phi[v] | (1 << (10 + geo.site[v][1])))
    j = end = 0
    for lines, target in ((initial, incoming), (final, outgoing)):
        if target is outgoing:
            end += n
        for line in lines:
            op, *terms = line.split()
            if op == "MPP":
                if len(terms) != p:
                    raise ValueError("wrong probe width")
                end += p
                continue
            if op == "DETECTOR":
                weight = taps[j]
                j += 1
            elif op.startswith("OBSERVABLE_INCLUDE("):
                weight = 1 << int(op.partition("(")[2].removesuffix(")"))
            else:
                raise ValueError(op)
            for term in terms:
                if term.startswith("rec["):
                    i = end + int(term[4:-1])
                    if not 0 <= i < end:
                        raise ValueError("bad readout index")
                    rec[i] ^= weight
                else:
                    _toggle(target, (term[0], int(term[1:])), weight)
    if j != len(taps) or end != len(rec):
        raise ValueError("missing taps")
    for target, line, weights in (
        (incoming, initial[0], rec[:p]),
        (outgoing, next(x for x in final if x.startswith("MPP ")), rec[-p:]),
    ):
        for term, weight in zip(line.split()[1:], weights, strict=True):
            for factor in term.split("*"):
                _toggle(target, (factor[0], int(factor[1:])), weight)
    return incoming, outgoing, rec[p:-p], len(taps)


def _prediction(geo, t, totals):
    """Predicted support after the four CNOTs, before any measurements."""
    d = geo.d
    pitch = 2 * (d + 1)
    out = {}
    active = set(geo._rows[t].values())
    parts = []
    for c in geo.contacts:
        if c.start <= t < c.stop:
            active.remove(c.a)
            active.remove(c.b)
            parts.append((c.a, c))
    parts.extend((i, None) for i in sorted(active))
    for i, contact in parts:
        life = geo.life[i]
        h, w = d, d
        if contact:
            if contact.axis:
                h = 2 * d + 1
            else:
                w = 2 * d + 1
        dy = 1 - 2 * (t % 2)
        step = _template(h, w, dy)
        sx = pitch * (life.slot % SLOTS) + t
        sy = pitch * (life.slot // SLOTS) + t % 2

        def put(b, point, mask, sx=sx, sy=sy):
            x, y = point
            wire = _wire(d, ((sx + x) % (pitch * SLOTS), sy + y))
            _toggle(out, (b, wire), mask)

        for s, b in enumerate("ZX"):
            parity = 1 << (10 + s)
            axial = contact and contact.axis == s
            end = contact.b if axial else i
            labels = (geo.lip(i, s, -1, t), geo.lip(end, s, 1, t))
            # Outer lines give post-step data and their transport records.
            for u, label in zip((1, 2 * (h if s else w) - 1), labels):
                for v in range(1, 2 * (w if s else h), 2):
                    x, y = (v, u) if s else (u, v)
                    put(b, (x + 1, y + dy), label | parity)
                    if step.measure.get((x, y)) == b:
                        put(b, (x, y), label | parity)

            first = last = None
            if axial:
                if t == contact.start:
                    first = geo.lip(i, s, 1, t)
                if t + 1 == contact.stop:
                    last = geo.lip(i, s, 1, t + 1)
            if t == life.birth and life.prep and life.prep != b:
                first = geo.faces["birth", i, s]
            if t + 1 == life.end and life.read and life.read != b:
                last = geo.faces["end", i, s]
            if first is None and last is None:
                continue
            for q, (kind, support) in checks(h, width=w).items():
                if kind != b or (axial and q[s] not in (2 * d, 2 * d + 2)):
                    continue
                if first is not None:
                    totals["join" if axial else "prep"] += 1
                    for m in step.contract[q]:
                        put(b, m, first | parity)
                if last is not None:
                    totals["split" if axial else "read"] += 1
                    for m in step.expand[q[0] + 1, q[1] + dy]:
                        put(b, m, last | parity)
                    for x, y in support:
                        put(b, (x + 1, y + dy), last | parity)
    return out


def audit(d, hold=4, gap=12, pad=4, *, layout=None):
    """Use short representatives of every transition of the padded NARROW."""
    if not (0 < 2 * pad < gap and hold >= 2):
        raise ValueError("expected separate preparations, joins, splits and reads")
    geo = geometry(d, windows(d, hold, gap, pad))
    if layout is None:
        layout = _layout(d, hold, gap, pad, css_check=True)
    incoming, state, rec, taps = _compiled(geo, layout)
    totals = Counter()
    t = geo.times - 2
    layer = 5
    for line in reversed(layout[1]):
        op, *args = line.split()
        wires = list(map(int, args))
        if op == "TICK":
            if layer == 5:
                expected = _prediction(geo, t, totals)
                if state != expected:
                    key = next(
                        k
                        for k in chain(state, expected)
                        if state.get(k) != expected.get(k)
                    )
                    raise ValueError(
                        ("boundary mismatch", t, key, state.get(key), expected.get(key))
                    )
                totals["rounds"] += 1
                totals["nonzero_terms"] += len(state)
            if layer == 0:
                t -= 1
            layer = (layer - 1) % 6
        elif op in ("MX", "M"):
            for q in reversed(wires):
                _toggle(state, ("X" if op == "MX" else "Z", q), rec.pop())
                totals["records"] += 1
        elif op == "CX":
            for a, b in zip(wires[::2], wires[1::2], strict=True):
                _toggle(state, ("X", b), state.get(("X", a), 0))
                _toggle(state, ("Z", a), state.get(("Z", b), 0))
                totals["cx"] += 1
        elif op in ("RX", "R"):
            basis = "X" if op == "RX" else "Z"
            for q in wires:
                state.pop((basis, q), None)
                if ("Z" if basis == "X" else "X", q) in state:
                    raise ValueError("incompatible reset")
        else:
            raise ValueError(op)
    if t != -1 or rec or state != incoming:
        raise ValueError("wrong port sensitivity")
    return {"d": d, "hold": hold, "gap": gap, "pad": pad, "detectors": taps, **totals}


if __name__ == "__main__":
    print(
        json.dumps([audit(5, 5, 11, 3), *(audit(d) for d in (3, 7, 11, 17))], indent=2)
    )
