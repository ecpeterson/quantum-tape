"""Three moving surgery windows on two adjacent data slots A, B.

The lower slots U, V start and finish empty. Each window lasts d rounds,
each round uses the usual six layers, including all resets and measurements.
Use tile(..., basis=None) for open inputs and outputs. The other two modes
close both patches in the X or Z basis for a scored Stim experiment.

All signs are XORs of zero-based absolute measurement indices. A correction
XA, for example, means applying X on output A when that XOR is one.
"""
from dataclasses import dataclass
from functools import lru_cache

import stim

from .walk_circuit import (
    Step,
    _flows,
    append_gate,
    checks,
    data_sites,
    emit_basis,
    emit_round,
    logical_sites,
    step,
)

A, B, U, V = range(4)
_OTHER = {"Z": "X", "X": "Z"}


@dataclass
class Tile:
    circuit: stim.Circuit
    rounds: int
    flows: tuple
    byproducts: dict
    records: dict
    incoming: dict
    outgoing: dict
    measurements: list


def _windows(kind):
    # Each row gives (pairs with parity letters, preparations, readouts
    # with outcome letters). Slot order within a pair is geometric.
    if kind == "SWAP":
        return (
            ([(A, U, 'a')], {U: 'Z'}, {A: ('Z', 'b')}),
            ([(A, B, 'c'), (U, V, 'e')], {A: 'X', V: 'X'}, {B: ('X', 'd'), U: ('X', 'f')}),
            ([(B, V, 'g')], {B: 'Z'}, {V: ('Z', 'h')}),
        )
    if kind not in ("CX", "XC"):
        raise ValueError("choose CX, XC or SWAP")
    t, v = (B, V) if kind == "CX" else (A, U)
    return (
        ([(t, v, 'a')], {v: 'Z'}, {}),
        ([(A, B, 'b')], {}, {t: ('X', 'c')}),
        ([(t, v, 'd')], {t: 'Z'}, {v: ('Z', 'e')}),
    )


def _correction(kind, m):
    """Logical output correction, in the transported frames of the slots."""
    if kind == "SWAP":
        # a,b,c,d,e,f,g,h = XX_AU, Z_A, ZZ_AB, X_B, ZZ_UV, X_U, XX_BV, Z_V
        return {(A, 'X'): m['c'], (A, 'Z'): m['d'],
                (B, 'X'): m['b'] ^ m['e'] ^ m['h'],
                (B, 'Z'): m['a'] ^ m['f'] ^ m['g']}
    # a,b,c,d,e = XX_TD, ZZ_CT, X_T, XX_TD, Z_D with D below the target.
    c, t = (A, B) if kind == "CX" else (B, A)
    return {(c, 'X'): set(), (c, 'Z'): m['c'],
            (t, 'X'): m['b'] ^ m['e'], (t, 'Z'): m['a'] ^ m['d']}


@lru_cache(maxsize=16)
def _lower_x(d, phase):
    """Transport X of the lower half of a vertical XX rectangle."""
    h = 2*d+1
    g = step(h, phase, width=d)
    propagate, parity = _flows('X', g.cx, g.reset, data_sites(h, phase+1, width=d))

    def line(t):
        return {(x, y+2*d+2) for x, y in logical_sites(d, 'X', t)}

    return parity(propagate(line(phase)) ^ line(phase+1))


def _outputs(kind, slot, basis):
    if kind == "SWAP":
        return (1-slot,)
    control = A if kind == "CX" else B
    return (A, B) if (slot == control) == (basis == "X") else (slot,)


def tile(distance, kind="CX", *, phase=0, before=2, after=2, basis=None,
         offset=0, circumference=None):
    """Compile a left-controlled CX, right-controlled XC, or adjacent SWAP.

    phase counts completed walking rounds at entry. Offset and circumference
    use the doubled lattice of walk_circuit. For the open circuit, incoming
    and outgoing give check signs to stitch to the neighboring time slabs.
    Flows describe the open channel even when a scoring basis is supplied.
    measurements[m] gives (round, (x,y)) for absolute record index m.
    Round 0 is the first step regardless of phase. The extra transversal
    readout for a scored tile is indexed by rounds.
    """
    return _compile(distance, labels='AB', windows=_windows(kind),
                    correction=lambda m: _correction(kind, m),
                    outputs=lambda i, b: _outputs(kind, i, b),
                    phase=phase, before=before, after=after, basis=basis,
                    offset=offset, circumference=circumference)


def _check_css_flows(circuit, flows):
    """Verify positive, pure-X or pure-Z channels backwards in parallel.

    Each bit of a Python integer is one flow. CX preserves a pure-axis
    string with positive sign. A matching positive reset removes a factor,
    and a measurement selected by a record parity inserts one. Refuse
    incompatible terms, inversions and any gate outside this CSS subset.
    """
    n = circuit.num_qubits
    x, z = [0] * n, [0] * n
    x_in, z_in = [0] * n, [0] * n
    m = circuit.num_measurements
    taps = [0] * m
    axes = {1: 0, 3: 0}
    for j, flow in enumerate(flows):
        bit = 1 << j
        if flow.included_observables_copy():
            raise ValueError("unexpected observable in open CSS flow")
        kind = None
        for op, fx, fz in ((flow.input_copy(), x_in, z_in),
                           (flow.output_copy(), x, z)):
            if op.sign != 1 or len(op) > n:
                raise ValueError("expected positive port string")
            for q in op.pauli_indices():
                if kind is None:
                    kind = op[q]
                if kind not in axes or op[q] != kind:
                    raise ValueError("mixed Pauli axes")
                (fx if kind == 1 else fz)[q] |= bit
        if kind is None:
            raise ValueError("empty port string")
        axes[kind] |= bit
        for i in flow.measurements_copy():
            if not -m <= i < m:
                raise ValueError("missing measurement in CSS flow")
            taps[i] ^= bit
    for op in reversed(circuit):
        name = op.name
        if name in ("TICK", "DETECTOR"):
            continue
        if name not in ("RX", "R", "CX", "MX", "M") or op.gate_args_copy():
            raise ValueError("unexpected operation in CSS flow")
        targets = op.targets_copy()
        if any(not t.is_qubit_target or t.is_inverted_result_target for t in targets):
            raise ValueError("expected positive qubit targets")
        if name == "CX":
            for k in range(len(targets)-2, -1, -2):
                a, b = targets[k].value, targets[k+1].value
                x[b] ^= x[a]
                z[a] ^= z[b]
        else:
            same, other, axis = (x, z, 1) if name.endswith("X") else (z, x, 3)
            for target in reversed(targets):
                q = target.value
                if other[q]:
                    raise ValueError("incompatible Pauli at CSS measurement or reset")
                if name.startswith("R"):
                    same[q] = 0
                else:
                    m -= 1
                    if taps[m] & ~axes[axis]:
                        raise ValueError("wrong measurement basis in CSS flow")
                    same[q] ^= taps[m]
    if m or x != x_in or z != z_in:
        raise ValueError("failed signed CSS propagation")


def _compile(distance, *, labels, windows, correction, outputs, phase=0,
             before=0, after=0, basis=None, offset=0, circumference=None,
             timed_windows=False, css_check=False):
    """Compile contiguous columns, with the top row live at both ends.

    Slots are numbered across the top, then across the bottom. Windows
    specify joins, preparations and destructive reads as in _windows.
    An optional fourth field sets the duration of a memory gap between
    compiled laps. With timed_windows=True, surgery or isolated prep/read
    windows can also supply this duration. Comparisons remain continuous.
    correction(records) gives the logical Pauli corrections on each output.
    outputs(i, b) gives the columns supporting basis b from input i.
    """
    d, pitch = distance, 2*distance+2
    columns = len(labels)
    top = range(columns)
    if min(before, after, phase) < 0 or offset % 2 or basis not in (None, "X", "Z"):
        raise ValueError("expected nonnegative durations, even offset and None, X or Z basis")
    if circumference is not None and (circumference % 2 or circumference < columns*pitch):
        raise ValueError("need an even circumference holding all columns")

    def point(i, q):
        x = q[0] + offset + (i % columns)*pitch
        return (x if circumference is None else x % circumference, q[1] + (i // columns)*pitch)

    def place(i, support):
        return {point(i, q) for q in support}

    def data(i, r):
        return place(i, data_sites(d, r))

    def patch(i, r, h=d, w=d):
        return {point(i, q): (b, place(i, s)) for q, (b, s) in checks(h, r, width=w).items()}

    def bridge(i, j, r):
        # The first qubit in either orientation belongs to the joint logical.
        if j == i+columns:
            return [point(i, (x+r, 2*d+1+r%2)) for x in range(1, 2*d, 2)]
        return [point(i, (2*d+1+r, y+r%2)) for y in range(1, 2*d, 2)]

    def record(indices):
        # The measurement index is current whenever a detector is emitted.
        # Avoid rescanning a multi-lap circuit for each individual tap.
        return [k-len(measurements) for k in sorted(indices)]

    def detect(q, b, parity):
        append_gate(c, "DETECTOR", record(parity), [*q, r-phase, int(b == 'X')])

    def init(i, b):
        frames[i] = {'X': set(), 'Z': set()}
        for q, (label, _) in patch(i, r).items():
            if label == b:
                previous[q] = set()

    r = phase
    live = set().union(*(data(i, r) for i in top))
    ids = {q: n for n, q in enumerate(sorted(live))}
    c = stim.Circuit()
    measurements = []
    frames, previous, incoming, records = {}, {}, {}, {}
    for i in top:
        init(i, basis)
    if basis is not None:
        emit_basis(c, ids, dict.fromkeys(live, basis), "R")
    start = len(c)

    def window(pairs, prep, read, duration):
        nonlocal r, previous
        for i, b in prep.items():
            init(i, b)
        singles = set(frames) - {u for i, j, _ in pairs for u in (i, j)}
        parts = [*pairs, *((i, None, None) for i in sorted(singles))]
        for k in range(duration):
            first, last = k == 0, k == duration-1
            reset, measure, cx = {}, {}, [[], [], [], []]
            contract, expand, kinds, update = {}, {}, {}, {}

            def assign(mapping, support, b):
                for q in support:
                    if q in mapping:
                        raise ValueError("overlapping physical operations")
                    mapping[q] = b

            for i, j, _ in parts:
                h, w = d, d
                if j is not None:
                    vert = (j == i+columns)
                    h, w = (2*d+1, d) if vert else (d, 2*d+1)
                    if first:
                        assign(reset, bridge(i, j, r), "Z" if vert else "X")
                    if last:
                        assign(measure, bridge(i, j, r+1), "Z" if vert else "X")
                g = step(h, r, width=w)
                for source, dest in ((g.reset, reset), (g.measure, measure)):
                    for q, b in source.items():
                        assign(dest, [point(i, q)], b)
                for layer, gates in zip(cx, g.cx):
                    layer.extend((point(i, a), point(i, b)) for a, b in gates)
                contract.update({point(i, q): place(i, s) for q, s in g.contract.items()})
                expand.update({point(i, q): place(i, s) for q, s in g.expand.items()})
                kinds.update({q: b for q, (b, _) in patch(i, r, h, w).items()})
                # Assign a joint X or Z sign to the left or top slot. The
                # two representatives in the other basis remain separate.
                for b in 'XZ':
                    update[i, b] = place(i, g.observable[b])
                if j is not None:
                    if vert:
                        update[j, 'X'] = place(i, ((x+r-r%2, y) for x, y in _lower_x(d, r%2)))
                    else:
                        update[j, 'Z'] = place(i, g.observable['ZR'])
            if first:
                for i, b in prep.items():
                    assign(reset, data(i, r), b)
            if last:
                for i, (b, _) in read.items():
                    assign(measure, data(i, r+1), b)
            if not live.isdisjoint(reset):
                raise ValueError("reset overlaps live data")
            live.update(reset)
            for q in sorted(reset):
                ids.setdefault(q, len(ids))
            for layer in cx:
                touched = {q for pair in layer for q in pair}
                if len(touched) != 2*len(layer) or not touched <= live:
                    raise ValueError("invalid coupling layer")
            if not measure.keys() <= live:
                raise ValueError("measuring an absent qubit")
            live.difference_update(measure)
            m = emit_round(c, ids, Step(reset, cx, measure, {}, {}, {}))
            measurements.extend((r-phase, q) for q in m)
            current = {q: {m[p] for p in s} for q, s in contract.items()}
            if r == phase:
                for i in top:
                    incoming.update({q: current[q] for q in patch(i, r)})
            for q in sorted(previous):
                detect(q, kinds[q], previous[q] ^ current[q])
            if first:
                for i, j, key in pairs:
                    # Seam product uses the far edge of the first patch.
                    # Multiply its old checks to obtain our chosen edge.
                    b = 'X' if j == i+columns else 'Z'
                    h, w = (2*d+1, d) if b == 'X' else (d, 2*d+1)
                    left = patch(i, r)
                    seam = patch(i, r, h, w).keys() - left.keys() - patch(j, r).keys()
                    sign = frames[i][b] ^ frames[j][b]
                    for q in seam:
                        sign ^= current[q]
                    for q, (label, _) in left.items():
                        if label == b:
                            # At the first time boundary even a scored
                            # input must use the measured contraction so
                            # the sign still holds for an open channel.
                            sign ^= current[q] if r == phase else previous.get(q, current[q])
                    records[key] = sign
            for (i, b), support in update.items():
                frames[i][b] ^= {m[p] for p in support}
            previous = {q: {m[p] for p in s} for q, s in expand.items()}
            if last:
                for i, j, _ in pairs:
                    h, w = (2*d+1, d) if j == i+columns else (d, 2*d+1)
                    joint = patch(i, r+1, h, w)
                    split = patch(i, r+1) | patch(j, r+1)
                    for q in joint.keys() - split.keys():
                        del previous[q]
                    for q, (_, s) in split.items():
                        previous[q] ^= {m[p] for p in joint[q][1] - s}
                    frames[i]['Z' if j == i+columns else 'X'] ^= {m[bridge(i, j, r+1)[0]]}
                for i, (b, key) in read.items():
                    for q, (label, support) in patch(i, r+1).items():
                        old = previous.pop(q)
                        if b == label:
                            # The retiring patch is read on the *output*
                            # side, in the last layer of this same round.
                            detect(q, b, old ^ {m[p] for p in support})
                    records[key] = frames.pop(i)[b] ^ {m[q] for q in place(i, logical_sites(d, b, r+1))}
            r += 1
        if live != set().union(*(data(i, r) for i in frames)):
            raise ValueError("unexpected data after window")

    window([], {}, {}, before)
    for spec in windows:
        if len(spec) == 3:
            window(*spec, d)
        else:
            if len(spec) != 4 or type(spec[3]) is not int or spec[3] <= 0:
                raise ValueError("need a positive window duration")
            if any(spec[:3]) and not timed_windows:
                raise ValueError("only a memory gap can override the window duration")
            window(*spec)
    window([], {}, {}, after)

    if set(frames) != set(top):
        raise ValueError("tile must restore its live top row")
    signs = {(i, b): sign ^ frames[i][_OTHER[b]]
             for (i, b), sign in correction(records).items()}

    def rep(slots, b, t):
        op = stim.PauliString(len(ids))
        for i in slots:
            for q in place(i, logical_sites(d, b, t)):
                op[ids[q]] = b
        return op

    flows = []
    for i in top:
        for b in 'XZ':
            targets = outputs(i, b)
            sign = set()
            for j in targets:
                sign ^= signs[j, _OTHER[b]]
            flows.append(stim.Flow(input=rep([i], b, phase), output=rep(targets, b, r),
                                   measurements=sorted(sign)))
    if css_check:
        _check_css_flows(c[start:], flows)
    elif not c[start:].has_all_flows(flows):
        raise ValueError("failed signed logical propagation")
    if basis is not None:
        append_gate(c, "TICK")
        m = emit_basis(c, ids, dict.fromkeys(live, basis), "M")
        measurements.extend((r-phase, q) for q in m)
        for i in top:
            for q, (b, s) in sorted(patch(i, r).items()):
                if b == basis:
                    detect(q, b, previous[q] ^ {m[p] for p in s})
            sign = signs[i, _OTHER[basis]] ^ {m[q] for q in place(i, logical_sites(d, basis, r))}
            append_gate(c, "OBSERVABLE_INCLUDE", record(sign), [i])

    header = stim.Circuit()
    for q, index in ids.items():
        append_gate(header, "QUBIT_COORDS", [index], q)
    byproducts = {b+labels[i]: sorted(sign) for (i, b), sign in signs.items()}
    return Tile(header+c, r-phase, tuple(flows), byproducts,
                {k: sorted(v) for k, v in sorted(records.items())}, incoming, previous, measurements)
