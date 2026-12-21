"""Successive moving ZZ surgeries on the same live patches.

Indices in pairs name the left slot of an adjacent pair. The default
sequence measures AB, BC, then AB a second time. Consecutive operations
can share a patch. No data readout or fresh patch lies between them.

All spatial coordinates are on the periodic physical grid. Subtract
(t, t % 2), wrap x modulo layout.width, and divide by two to recover
co-moving check columns and rows.
"""

from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache

import stim

from .walk_circuit import (
    Step,
    append_gate,
    checks,
    data_sites,
    emit_basis,
    emit_round,
    logical_sites,
    step,
)


@dataclass(frozen=True)
class Layout:
    distance: int
    pairs: tuple
    gap: int | tuple
    before: int
    after: int
    slots: int
    prefix: int | None

    @property
    def pitch(self):
        return 2 * (self.distance + 1)

    @property
    def width(self):
        return (self.slots + 1) * self.pitch

    @property
    def starts(self):
        gaps = self.gap if isinstance(self.gap, tuple) else (self.gap,) * (len(self.pairs) - 1)
        starts = [self.before]
        for gap in gaps:
            starts.append(starts[-1] + self.distance + gap)
        return tuple(starts)

    @property
    def bridge_x(self):
        """Physical bridge column on the first reset of each surgery."""
        return tuple(
            (i * self.pitch + 2 * self.distance + 1 + t) % self.width
            for i, t in zip(self.pairs, self.starts, strict=True)
        )

    @property
    def steps(self):
        return self.starts[-1] + self.distance + self.after


def layout(d, pairs=(0, 1, 0), *, gap=None, before=None, after=None, slots=3, prefix=None):
    """Default to a pitch between starts and one unoccupied physical slot.

    gap counts separate walking rounds between surgeries. Supply either
    one spacing or a tuple with a spacing for each switch. A prefix ends
    at the last merged measurement layer of operation number prefix,
    counting from one. Its step count excludes any subsequent walking.
    """
    if d < 3 or not d % 2:
        raise ValueError("expected odd distance of at least three")
    pairs = tuple(pairs)
    if slots < 2 or not pairs or any(not 0 <= i < slots - 1 for i in pairs):
        raise ValueError("expected one or more adjacent pairs in the active slots")
    pitch = 2 * (d + 1)
    before = pitch if before is None else before
    after = pitch if after is None else after
    gap = pitch - d if gap is None else gap
    gaps = gap if isinstance(gap, tuple) else (gap,)
    if isinstance(gap, tuple) and len(gap) != len(pairs) - 1:
        raise ValueError("expected one gap per switch")
    if min(before, after, *gaps) < 0:
        raise ValueError("expected nonnegative round counts")
    if prefix is not None:
        if not 1 <= prefix <= len(pairs):
            raise ValueError("prefix must end at a merge in this sequence")
        pairs, after = pairs[:prefix], 0
        if isinstance(gap, tuple):
            gap = gap[: prefix - 1]
    return Layout(d, pairs, gap, before, after, slots, prefix)


def single_station(d, pairs=(0, 1, 0), slots=3):
    """Shortest gaps putting all merges through the same physical bay.

    A forward shift of one logical slot in the operand requires waiting
    all but one pitch of the ring. Repeating a pair takes one full lap.
    """
    p = layout(d, pairs, slots=slots)
    return tuple(((i - j) * p.pitch % p.width or p.width) - d for i, j in zip(p.pairs, p.pairs[1:]))


def _parallel(parts):
    """Combine disjoint moving rectangles in the same six physical layers."""

    def merge(name):
        out = {}
        for part in parts:
            patch = getattr(part, name)
            if not out.keys().isdisjoint(patch):
                raise ValueError(f"overlapping {name} sites")
            out.update(patch)
        return out

    cx = tuple(
        tuple(pair for layer in group for pair in layer)
        for group in zip(*(p.cx for p in parts), strict=True)
    )
    return Step(merge("reset"), cx, merge("measure"), merge("contract"), merge("expand"), {})


@lru_cache(maxsize=3)
def _compile(plan, basis, readout):
    if readout is None:
        readout = basis
    if (basis, readout) not in (("Z", "Z"), ("X", "X"), ("X", "Z")):
        raise ValueError("supported trials are Z to Z, X to X and X to Z")
    if plan.prefix is not None and basis != "Z":
        raise ValueError("a prefix tests incoming ZZ with Z inputs")

    d = plan.distance
    slots = [{"offset": i * plan.pitch, "circumference": plan.width} for i in range(plan.slots)]
    joint = [dict(s, width=2 * d + 1) for s in slots[:-1]]
    active = {start + k: (i, k) for i, start in zip(plan.pairs, plan.starts) for k in range(d)}

    def bridge(i, t):
        x = (i * plan.pitch + 2 * d + 1 + t) % plan.width
        return [(x, y + t % 2) for y in range(1, 2 * d, 2)]

    initial = {q: basis for s in slots for q in data_sites(d, **s)}
    ids = {q: i for i, q in enumerate(sorted(initial))}
    c = stim.Circuit()
    emit_basis(c, ids, initial, "R")
    previous = {q: set() for s in slots for q, (b, _) in checks(d, **s).items() if b == basis}
    zframe = [set() for _ in slots]
    xframe = set()
    zz, seams, bridges, cuts = [], [], [], []

    def detect(q, b, terms):
        n = c.num_measurements
        append_gate(c, "DETECTOR", [m - n for m in sorted(terms)], [*q, t, int(b == "X")])

    for t in range(plan.steps):
        i, k = active.get(t, (None, None))
        areas = {
            j: (joint[j] if j == i else s) for j, s in enumerate(slots) if i is None or j != i + 1
        }
        parts = {j: step(d, t, **s) for j, s in areas.items()}
        layers = _parallel(parts.values())
        if k == 0:
            layers.reset.update(dict.fromkeys(bridge(i, t), "X"))
        if k == d - 1:
            layers.measure.update(dict.fromkeys(bridge(i, t + 1), "X"))

        for q in sorted(layers.reset):
            ids.setdefault(q, len(ids))
        m = emit_round(c, ids, layers)
        current = {q: {m[p] for p in support} for q, support in layers.contract.items()}
        patch = {q: b for s in areas.values() for q, (b, _) in checks(d, t, **s).items()}
        for q in sorted(previous):
            detect(q, patch[q], previous[q] ^ current[q])

        if k == 0:
            left, right = (checks(d, t, **slots[j]) for j in (i, i + 1))
            new = checks(d, t, **joint[i]).keys() - left.keys() - right.keys()
            seam = set()
            for q in new:
                seam ^= current[q]
            # The seam uses the facing column of i. Multiply by the old
            # left patch's Z checks to reach its usual logical column.
            sign = seam ^ zframe[i] ^ zframe[i + 1]
            for q, (b, _) in left.items():
                if b == "Z":
                    sign ^= previous.get(q, current[q])
            seams.append(sorted(seam))
            zz.append(sign)

        previous = {q: {m[p] for p in support} for q, support in layers.expand.items()}
        for j, part in parts.items():
            # Only the product of the two X strings commutes with ZZ.
            # The two Z representatives continue independently.
            xframe ^= {m[p] for p in part.observable["X"]}
            zframe[j] ^= {m[p] for p in part.observable["Z"]}
            if j == i:
                zframe[j + 1] ^= {m[p] for p in part.observable["ZR"]}

        if k == d - 1:
            strip = [m[p] for p in bridge(i, t + 1)]
            bridges.append(strip)
            cuts.append(c.num_measurements)
            xframe.add(strip[0])
            # Factor enlarged checks into the post-split check and its
            # bridge X reports, leaving every spectator's state untouched.
            enlarged = checks(d, t + 1, **joint[i])
            restored = checks(d, t + 1, **slots[i]) | checks(d, t + 1, **slots[i + 1])
            for q in enlarged.keys() - restored.keys():
                del previous[q]
            for q, (_, support) in restored.items():
                previous[q] ^= {m[p] for p in enlarged[q][1] - support}

    observable = zz.copy()
    out = []
    if plan.prefix is None:
        t = plan.steps
        append_gate(c, "TICK")
        final = {q: readout for s in slots for q in data_sites(d, t, **s)}
        m = emit_basis(c, ids, final, "M")
        for j, s in enumerate(slots):
            for q, (b, support) in sorted(checks(d, t, **s).items()):
                if b == readout:
                    detect(q, b, previous[q] ^ {m[p] for p in support})
            line = {m[p] for p in logical_sites(d, readout, t, **s)}
            if readout == "X":
                xframe ^= line
            else:
                out.append(zframe[j] ^ line)
        if readout == "X":
            observable = [xframe]
        elif basis == "X":
            observable = [sign ^ out[i] ^ out[i + 1] for sign, i in zip(zz, plan.pairs)]
        else:
            observable += out

    n = c.num_measurements
    for j, sign in enumerate(observable):
        append_gate(c, "OBSERVABLE_INCLUDE", [p - n for p in sorted(sign)], [j])
    header = stim.Circuit()
    for q, index in ids.items():
        append_gate(header, "QUBIT_COORDS", [index], q)
    return header + c, {
        "zz": list(map(sorted, zz)),
        "seam": seams,
        "bridge": bridges,
        "cuts": cuts,
        "out": list(map(sorted, out)),
        "observables": list(map(sorted, observable)),
    }


def circuit(
    d,
    pairs=(0, 1, 0),
    *,
    basis="Z",
    readout=None,
    gap=None,
    before=None,
    after=None,
    slots=3,
    prefix=None,
):
    """Walk one stretch of tape, measuring d-round ZZs on adjacent pairs.

    Z to Z returns each measured parity in chronological order followed
    by final Z outputs in slot order. A prefix returns just the parity
    history through its cut. X to X tests the surviving global X product.
    X to Z compares each random parity against the final two Z signs.
    A repeated ZZ also has a deterministic long-range consistency relation,
    implicit in the X-to-Z comparisons and omitted from the local detectors.
    """
    plan = layout(d, pairs, gap=gap, before=before, after=after, slots=slots, prefix=prefix)
    return _compile(plan, basis, readout)[0].copy()


def records(d, pairs=(0, 1, 0), *, basis="Z", readout=None, **options):
    """Absolute measurement IDs per ZZ, seam, bridge and final observable.

    cuts lists the number of physical reports received through each
    merge including the bridge readouts. out contains individual final
    Z parities when available. observables matches the circuit's order.
    """
    return deepcopy(_compile(layout(d, pairs, **options), basis, readout)[1])


def _signed_flows(plan, c, z, x):
    """Check logical channels on the body alone, independent of input preparation."""
    ticks = [i for i, op in enumerate(c) if op.name == "TICK"]
    body = c[ticks[0] : ticks[-1]]
    ids = {tuple(xy): i for i, xy in c.get_final_qubit_coordinates().items()}

    def logical(b, t, *js):
        op = stim.PauliString(c.num_qubits)
        for j in js:
            line = logical_sites(
                plan.distance, b, t, offset=j * plan.pitch, circumference=plan.width
            )
            for q in line:
                op[ids[q]] = b
        return op

    def frame(terms):
        return [m for m in terms if m < body.num_measurements]

    flows = [
        stim.Flow(input=logical("Z", 0, i, i + 1), measurements=ms)
        for i, ms in zip(plan.pairs, z["zz"], strict=True)
    ]
    flows += [
        stim.Flow(
            input=logical("Z", 0, i), output=logical("Z", plan.steps, i), measurements=frame(ms)
        )
        for i, ms in enumerate(z["out"])
    ]
    all_slots = range(plan.slots)
    flows.append(
        stim.Flow(
            input=logical("X", 0, *all_slots),
            output=logical("X", plan.steps, *all_slots),
            measurements=frame(x["observables"][0]),
        )
    )
    if not body.has_all_flows(flows):
        raise ValueError("lost a signed logical flow")
    return len(flows)


def distance_report(d, gap=None):
    """Exact distances, one co-moving sequence per spacing."""
    from .walk_surgery_distance import audit

    p = layout(d, gap=gap)
    c = circuit(d, gap=gap)
    z = records(d, gap=gap)
    x = records(d, gap=gap, basis="X")

    def distances(trial, b):
        return [r["distance"] for r in audit(trial, b)["signs"]]

    return {
        "d": d,
        "gap": p.gap,
        "pitch": p.pitch,
        "circumference": p.width,
        "starts": p.starts,
        "bridge_x": p.bridge_x,
        "steps": p.steps,
        "reports_at_cuts": z["cuts"],
        "reports_total": c.num_measurements,
        "signed_flows_checked": _signed_flows(p, c, z, x),
        "prefix_ZZ": [
            distances(circuit(d, gap=gap, prefix=i + 1), "Z") for i in range(len(p.pairs))
        ],
        "Z_to_Z": distances(c, "Z"),
        "X_to_X": distances(circuit(d, gap=gap, basis="X"), "X"),
        "X_to_Z": distances(circuit(d, gap=gap, basis="X", readout="Z"), "Z"),
    }


if __name__ == "__main__":
    import json

    print(
        json.dumps(
            {
                "experiment": "Moving AB, BC, AB with three resident patches and an empty slot. d rounds per merge. One pitch before and after. No data readout between merges.",
                "distance": "Minimum distinct physical fault locations for an undetected flip of the indicated sign. Other signs unrestricted. Each minimizing witness replayed in Stim.",
                "prefix_ZZ": "Each cut returns the whole incoming parity history through that merge. No later walking or data readout.",
                "Z_to_Z": ["AB1", "BC", "AB2", "A", "B", "C"],
                "X_to_X": ["X_A X_B X_C"],
                "X_to_Z": ["AB1 xor A xor B", "BC xor B xor C", "AB2 xor A xor B"],
                "signed_flows_checked": "Three ZZ measurements, three transported Z representatives and the transported X product. Tested on the circuit body after stripping preparation and terminal readout.",
                "runs": [distance_report(d, gap) for d in (3, 5, 7, 9) for gap in (None, 0)],
                "single_station": [distance_report(d, single_station(d)) for d in (3, 5, 7, 9)],
            },
            indent=2,
        )
    )
