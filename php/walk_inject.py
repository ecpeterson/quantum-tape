"""Open-input moving gate for consuming a raw T or an encoded Y on the right.

The circuit is Clifford. For raw injection leave one physical site open for
the source instead of asking Stim to prepare a non-stabilizer state. The
three signed flows specify the instrument for *any* state supplied there.
Faults of that single input qubit are unprotected.
"""

import stim

from .walk_circuit import Step, checks, data_sites, emit_basis, emit_round, logical_sites, step
from .walk_head import head_records, parity_head


def injection(distance, raw=True, *, offset=0, circumference=None):
    """Return a circuit and absolute measurement IDs for the surviving left patch.

    A is open. With raw=True, B starts from one open NW physical input
    and grows over d ordinary rounds. With raw=False, B is open encoded
    and the pair joins immediately. Both cases merge for d rounds and
    retire B in X in the same measurement layer as the bridge.

    For incoming logical amplitudes c[i,j], conditional output equals
    X^x Z^b sum_i c[i, i XOR a] |i> up to normalization and global phase.
    XOR the records in a, b and x to get those sign bits. 'incoming' and
    'outgoing' give check signs at the two cuts for neighboring tiles.
    The controller must also respect any incoming frames and decode
    physical record errors.
    """
    d = distance
    before = d if raw else 0
    end = before+d
    left = dict(offset=offset, circumference=circumference)
    right = dict(left, offset=offset+2*d+2)
    joint = dict(left, width=2*d+1)
    args = dict(left, before=before, after=0, moving=True)
    pair = parity_head(d, "X", **args)
    xx = head_records(d, "X", **args)
    zz = head_records(d, "Z", **args)
    coords = {q: tuple(map(int, xy)) for q, xy in pair.get_final_qubit_coordinates().items()}
    ids = {xy: q for q, xy in coords.items()}
    seed, = logical_sites(d, "X", **right) & logical_sites(d, "Z", **right)
    prepare = {}
    if raw:
        # With these initializations the top X row and left Z column
        # restrict to X and Z of the single seed qubit respectively.
        prepare = {q: "X" if q[1] == 1 else "Z"
                   for q in data_sites(d, **right) if q != seed}

    c = stim.Circuit()
    tick = 0
    measured = {}
    measurements = []
    incoming = {}

    def detector(q, t, basis, indices):
        rec = [stim.target_rec(i-c.num_measurements) for i in sorted(indices)]
        c.append("DETECTOR", rec, [*q, t, int(basis == "X")])

    # Retain measurement IDs through the split. Replace the reference
    # boundary conditions with those of this open-input channel.
    for op in pair:
        if op.name == "QUBIT_COORDS":
            c.append(op)
        elif op.name == "TICK":
            if tick == 6:
                if raw:
                    first = step(d, **left)
                    resource = step(d, **right)
                    for q, (basis, support) in checks(d, **right).items():
                        if all(prepare.get(site) == basis for site in support):
                            detector(q, 0, basis, [measured[s] for s in resource.contract[q]])
                else:
                    first = step(d, **joint)
                # At an immediate join, the extra X factors on the
                # facing edges are supplied by the fresh bridge.
                for shape in ((left,) if raw else (left, right)):
                    for q in checks(d, **shape):
                        incoming[q] = {measured[s] for s in first.contract[q]}
            tick += 1
            if tick > 6*end:
                break
            c.append(op)
            measured = {}
            if tick == 1:
                emit_basis(c, ids, prepare, "R")
        elif tick == 0:
            continue
        elif op.name == "DETECTOR":
            if op.gate_args_copy()[2] != 0:
                c.append(op)
        else:
            if op.name in ("M", "MX"):
                for i, target in enumerate(op.targets_copy()):
                    q = coords[target.value]
                    measured[q] = c.num_measurements+i
                    measurements.append((tick//6-1, q))
            c.append(op)

    cut = c.num_measurements
    read = emit_basis(c, ids, dict.fromkeys(data_sites(d, end, **right), "X"), "M")
    measurements.extend((end-1, q) for q in sorted(read, key=read.get))
    b = {i for i in xx["xx"] if i < cut} ^ {read[q] for q in logical_sites(d, "X", end, **right)}
    x = {i for i in zz["left"] if i < cut}

    # After the bridge is read, the two facing X edges recover their old
    # checks by including the bridge readouts in their sign conventions.
    last = step(d, end-1, **joint)
    merged = checks(d, end, **joint)

    def sign(q, support):
        sites = last.expand[q] ^ (merged[q][1] - support)
        return {measured[s] for s in sites}

    for q, (basis, support) in checks(d, end, **right).items():
        if basis == "X":
            detector(q, end, "X", sign(q, support) ^ {read[s] for s in support})
    output = {q: sorted(sign(q, support)) for q, (_, support) in checks(d, end, **left).items()}
    outgoing = {q: set(sign) for q, sign in output.items()}
    return c, dict(seed=ids[seed] if raw else None, a=xx["zz"], b=sorted(b), x=sorted(x),
                   checks=output, incoming=incoming, outgoing=outgoing, measurements=measurements)


def parked(d, *, offset=0, circumference=None):
    """Grow a stationary NW seed while the data approach for d+1 rounds.

    Then launch both patches into a d-round moving merge, reading B at
    split. Return the same open instrument as injection(raw=True). The
    stationary site is offset + one pitch + d+1, at vertical origin 0.
    """
    pitch, before = 2*d+2, d+1
    if circumference is not None and circumference < 2*pitch+before:
        raise ValueError("insufficient clearance for a stationary resource")
    left = dict(offset=offset, circumference=circumference)
    right = dict(left, offset=offset+pitch+before)
    tail, r = injection(d, False, offset=offset+before, circumference=circumference)
    ids = {tuple(map(int, xy)): i for i, xy in tail.get_final_qubit_coordinates().items()}
    seed, = logical_sites(d, "X", **right) & logical_sites(d, "Z", **right)
    prep = {q: "X" if q[1] == 1 else "Z" for q in data_sites(d, **right) if q != seed}
    parked_step = step(d, stationary=True, **right)
    parked_checks = checks(d, **right)
    previous = {q: set() for q, (b, sites) in parked_checks.items()
                if all(prep.get(site) == b for site in sites)}
    c = stim.Circuit()
    measurements, incoming = [], {}
    frame = dict(a=set(), b=set(), x=set())

    def compare(current, kinds, t):
        for q, sign in sorted(previous.items()):
            indices = sorted(sign ^ current[q])
            c.append("DETECTOR", [stim.target_rec(i-c.num_measurements) for i in indices],
                     [*q, t, int(kinds[q][0] == "X")])

    for t in range(before):
        a, b = step(d, t, **left), parked_step
        if t == 0:
            for q in sorted(data_sites(d, **left)):
                ids.setdefault(q, len(ids))
        reset = a.reset | b.reset | (prep if t == 0 else {})
        for q in sorted(reset):
            ids.setdefault(q, len(ids))
        pair = Step(reset, tuple(i+j for i, j in zip(a.cx, b.cx)),
                    a.measure | b.measure, a.contract | b.contract, a.expand | b.expand, {})
        m = emit_round(c, ids, pair)
        measurements.extend((t, q) for q in m)
        current = {q: {m[s] for s in sites} for q, sites in pair.contract.items()}
        if t == 0:
            incoming = {q: current[q] for q in a.contract}
        compare(current, checks(d, t, **left) | parked_checks, t)
        previous = {q: {m[s] for s in sites} for q, sites in pair.expand.items()}
        for label, sites in (("a", a.observable["Z"] ^ b.observable["Z"]),
                             ("b", a.observable["X"] ^ b.observable["X"]),
                             ("x", a.observable["Z"])):
            frame[label] ^= {m[q] for q in sites}

    # The approach length is even, so the stored B and walking A both
    # start the moving merge on the unshifted vertical phase.
    n = c.num_measurements
    tick = 0
    for op in tail:
        if op.name == "QUBIT_COORDS":
            continue
        if op.name == "TICK":
            tick += 1
            # The first six layers have now produced the contractions
            # needed to compare against both incoming sets of signs.
            if tick == 7:
                current = {q: {n+i for i in s} for q, s in r["incoming"].items()}
                compare(current, checks(d, before, **left) | parked_checks, before)
        if op.name == "DETECTOR":
            x, y, t, basis = op.gate_args_copy()
            c.append("DETECTOR", op.targets_copy(), [x, y, before+t, basis])
        else:
            c.append(op)
    header = stim.Circuit()
    for q, i in ids.items():
        header.append("QUBIT_COORDS", [i], q)
    signs = {k: sorted(s ^ {n+i for i in r[k]}) for k, s in frame.items()}
    outgoing = {q: {n+i for i in s} for q, s in r["outgoing"].items()}
    measurements.extend((before+t, q) for t, q in r["measurements"])
    return header+c, dict(signs, seed=ids[seed], incoming=incoming, outgoing=outgoing,
                          checks={q: sorted(s) for q, s in outgoing.items()},
                          measurements=measurements)
