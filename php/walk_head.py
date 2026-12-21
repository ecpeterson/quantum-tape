"""A ZZ measurement between adjacent walking surface-code patches.

One empty column separates the slots. At a selected station prepare that
column in |+>, extract the rectangular code for d rounds and measure the
column in X. The rectangle itself can walk during the measurement. The same
six clock layers suffice throughout, including at the merge and split.
"""

from copy import deepcopy
from dataclasses import replace
from functools import lru_cache

import stim

from .walk_circuit import (append_gate, checks, data_sites, emit_basis, emit_round,
                           logical_sites, step)


@lru_cache(maxsize=4)
def _experiment(d, basis, before, after, offset, circumference, merge_rounds, readout, moving):
    pitch = 2*d + 2
    if before < 0 or after < 0:
        raise ValueError("Use nonnegative numbers of walking rounds")
    hold = d if merge_rounds is None else merge_rounds
    if hold < 1:
        raise ValueError("At least one merged cycle is required")
    if readout is None:
        readout = basis
    if (basis, readout) not in (("Z", "Z"), ("X", "X"), ("X", "Z")):
        raise ValueError("Supported experiments are Z to Z, X to X and X to Z")

    slots = [dict(offset=offset + i*pitch, circumference=circumference) for i in range(2)]
    joint = dict(slots[0], width=2*d + 1)
    merged = checks(d, before, **joint)
    seam = sorted(merged.keys() - checks(d, before, **slots[0]).keys()
                  - checks(d, before, **slots[1]).keys())

    def bridge(r):
        data = data_sites(d, r, **joint)
        for slot in slots:
            data -= data_sites(d, r, **slot)
        return sorted(data, key=lambda q: q[1])

    c = stim.Circuit()
    initial = {q: basis for s in slots for q in data_sites(d, **s)}
    ids = {q: i for i, q in enumerate(sorted(initial))}
    emit_basis(c, ids, initial, "R")
    previous = {q: set() for s in slots for q, (b, _) in checks(d, **s).items() if b == basis}
    frames = [dict(X=set(), Z=set()) for _ in slots]

    def terms(ms, n):
        return [i - n for i in sorted(ms)]

    def detect(q, t, b, ms, n):
        append_gate(c, "DETECTOR", terms(ms, n), [*q, t, int(b == "X")])

    def advance(t, layers, patch):
        nonlocal previous
        for q in sorted(layers.reset):
            ids.setdefault(q, len(ids))
        m = emit_round(c, ids, layers)
        n = c.num_measurements
        current = {q: {m[p] for p in support} for q, support in layers.contract.items()}
        for q in sorted(previous):
            detect(q, t, patch[q][0], previous[q] ^ current[q], n)
        previous = {q: {m[p] for p in support} for q, support in layers.expand.items()}
        return m, current

    def walk(r, t):
        a, b = (step(d, r, **s) for s in slots)
        pair = replace(a, reset=a.reset | b.reset, measure=a.measure | b.measure,
                       cx=tuple(x + y for x, y in zip(a.cx, b.cx)),
                       contract=a.contract | b.contract, expand=a.expand | b.expand)
        patch = checks(d, r, **slots[0]) | checks(d, r, **slots[1])
        m, _ = advance(t, pair, patch)
        for part, frame in zip((a, b), frames):
            for label, support in part.observable.items():
                frame[label] ^= {m[p] for p in support}

    for r in range(before):
        walk(r, r)

    # The first seam product uses the *right* column of the left patch.
    # Convert to our left-column Z representative by multiplying all Z
    # checks in the left patch. Every interior column cancels twice.
    frame = frames[0]["Z"] ^ frames[1]["Z"]
    left_z = {q for q, (b, _) in checks(d, before, **slots[0]).items() if b == "Z"}
    incoming = previous
    split = before + (hold if moving else 0)
    strip = bridge(split)
    timelike = []
    for k in range(hold):
        r = before + (k if moving else 0)
        part = step(d, r, **joint, stationary=not moving)
        if k == 0:
            part = replace(part, reset=part.reset | dict.fromkeys(bridge(before), "X"))
        if k == hold - 1:
            part = replace(part, measure=part.measure | dict.fromkeys(strip, "X"))
        m, current = advance(before + k, part, checks(d, r, **joint))
        # An X after the same co-moving seam reset in every round
        # falsifies the parity without triggering a comparison. This
        # witness uses only legitimate single-qubit preparation faults.
        x = offset + r + 2*d
        q = (x if circumference is None else x % circumference, 2 + r % 2)
        timelike.append([6*(before + k) + 1, ids[q], "X"])
        if k == 0:
            # When starting directly in the head on X inputs, the original
            # Z signs first become available in this same joint round.
            for q in left_z:
                frame ^= incoming.get(q, current[q])
            seam_checks = [dict(x=x, y=y, records=sorted(current[x, y])) for x, y in seam]
            seam_ids = set()
            for q in seam:
                seam_ids ^= current[q]
        # The joint X logical includes the bridge. Assign its correction
        # to the left output. Individual vertical Z strings stay inside
        # their respective halves of the translating rectangle.
        for s, label in ((0, "X"), (0, "Z"), (1, "ZR")):
            frames[s][label[0]] ^= {m[p] for p in part.observable[label]}

    # On split, each enlarged X check factors into its original
    # weight-two check and two adjacent X readouts on the bridge.
    joint_out = checks(d, split, **joint)
    individual = checks(d, split, **slots[0]) | checks(d, split, **slots[1])
    previous = {q: previous[q] ^ {m[p] for p in joint_out[q][1] - support}
                for q, (_, support) in individual.items()}
    bridge_ids = [m[q] for q in strip]
    frames[0]["X"].add(bridge_ids[0])
    zz = seam_ids ^ frame
    for k in range(after):
        walk(split + k, before + hold + k)

    end = split + after
    append_gate(c, "TICK")
    final = {q: readout for s in slots for q in data_sites(d, end, **s)}
    m = emit_basis(c, ids, final, "M")
    n = c.num_measurements
    for s in slots:
        for q, (b, support) in sorted(checks(d, end, **s).items()):
            if b == readout:
                detect(q, before + hold + after, b, previous[q] ^ {m[p] for p in support}, n)
    left, right = [
        f[readout] ^ {m[p] for p in logical_sites(d, readout, end, **s)}
        for s, f in zip(slots, frames)
    ]
    xx = left ^ right if readout == "X" else set()
    if basis == "Z":
        observable = [zz, left, right]
    elif readout == "X":
        observable = [xx]
    else:
        observable = [zz ^ left ^ right]
    for i, ms in enumerate(observable):
        append_gate(c, "OBSERVABLE_INCLUDE", terms(ms, n), [i])

    header = stim.Circuit()
    for q, i in ids.items():
        append_gate(header, "QUBIT_COORDS", [i], q)
    geometry = [dict(x=x, y=y, basis=b, data=sorted(support))
                for (x, y), (b, support) in sorted(merged.items())]
    records = dict(seam=sorted(seam_ids), seam_checks=seam_checks, frame=sorted(frame),
                   zz=sorted(zz), bridge=bridge_ids, left=sorted(left), right=sorted(right),
                   xx=sorted(xx), checks=geometry, data=sorted(data_sites(d, before, **joint)),
                   timelike=timelike)
    return header + c, records


def parity_head(distance, basis="Z", *, before=2, after=2, offset=0, circumference=None,
                merge_rounds=None, readout=None, moving=False):
    """Walk, perform lattice surgery for ZZ, split, and resume walking.

    With moving=True the rectangle advances every merged round. Otherwise
    the patches pause during surgery. In both cases before and after count
    only the walking rounds in which the patches are separate.

    Z to Z tests the incoming ZZ measurement (L0) and individual outputs
    (L1, L2). X to X tests joint XX (L0). X to Z compares the random ZZ
    result with the final product of the two Z readouts (L0).
    """
    return _experiment(distance, basis, before, after, offset, circumference,
                       merge_rounds, readout, moving)[0].copy()


def head_records(distance, basis="Z", *, before=2, after=2, offset=0, circumference=None,
                 merge_rounds=None, readout=None, moving=False):
    """Geometry and zero-based absolute record IDs for a parity_head run.

    XOR the first seam records with the incoming frame to get zz. For X
    input the outcome is genuinely random even in an ideal run.
    """
    return deepcopy(_experiment(distance, basis, before, after, offset, circumference,
                                merge_rounds, readout, moving)[1])
