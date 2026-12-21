"""Audit intact single errors and equal-syndrome pairs at the parked T input.

    python -m php.walk_tip_audit

This is an offline change of the preparation basis and its first comparisons.
All later measurements, flows, the optional Y source and other detector rows
are taken from the original physical lap. No changes to the production code.
"""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations, islice, product
import json

import stim

from .walk_circuit import checks, data_sites, logical_sites, step
from .walk_faults import _wire, slab
from .walk_program import DOCK, SLOTS
from .walk_syndrome import _plan

MODES = ("row", "strict", "inclusive")
Z4 = 1 << 9


def basis(mode, x, y):
    """Data coordinates relative to the resource's NW corner (seed at 1,1)."""
    if (x, y) == (1, 1):
        return None
    return "X" if {"row": y == 1, "strict": x > y, "inclusive": x >= y}[mode] else "Z"


def origin(d):
    return (2*DOCK+1)*(d+1)


def cleaned_lines(d):
    """Multiply logical lines by every basis-compatible initial check.

    Only checks determined by the inclusive preparation are used. Return
    coordinates in the data grid 0..d-1 with the seed at (0,0).
    """
    lines = {b: set(logical_sites(d, b)) for b in "XZ"}
    for b, sites in checks(d).values():
        if all(basis("inclusive", x, y) == b for x, y in sites):
            lines[b].symmetric_difference_update(sites)
    return {b: {(x//2, y//2) for x, y in qs} for b, qs in lines.items()}


@lru_cache(maxsize=1)
def _original(d, source):
    key = ("T", source, "")
    return slab(d, key, 0.001, 0.0001), _plan(d, *key)


def physical(d, source, mode):
    """Substitute parked reset choices and rebuild deterministic first checks.

    The initial X row and Z column still restrict to the seed X and Z.
    The stationary checks contract to their own measurement site.
    """
    c, plan = _original(d, source)
    x0 = origin(d)
    data = data_sites(d, offset=x0)

    def prep(choice):
        return {q: basis(choice, q[0] - x0, q[1]) for q in data}

    old, new = prep("row"), prep(mode)
    change = {_wire(d, q) for q in data if old[q] != new[q]}
    assert all(old[q] == "Z" and new[q] == "X" for q in data if old[q] != new[q])

    indices = {}
    ticks = (i for i, op in enumerate(c) if op.name == "TICK")
    next(ticks)
    reset_end = next(ticks)
    out = stim.Circuit()
    for op in c[:reset_end]:
        if op.name not in ("R", "X_ERROR"):
            out.append(op)
            continue
        wires = [v.value for v in op.targets_copy()]
        for flip, target in ((False, op.name), (True, {"R": "RX", "X_ERROR": "Z_ERROR"}[op.name])):
            targets = [j for j in wires if (j in change) == flip]
            if targets:
                out.append(target, targets, op.gate_args_copy())
                if flip:
                    indices[op.name] = set(targets)
    if change and indices != {"R": change, "X_ERROR": change}:
        raise ValueError("did not find all new preparation sites")

    # Label the first physical measurement at each site. The incoming
    # stabilizer probes have already advanced the measurement counter.
    first = next(i for i, op in enumerate(c) if op.name == "DETECTOR")
    first_end = next(islice(ticks, 4, None))  # Seventh TICK starts comparison 1.
    measured = {}
    for op in c[reset_end:first_end]:
        if op.name in ("M", "MX"):
            for j, wire in enumerate(op.targets_copy(), out.num_measurements):
                measured.setdefault(wire.value, j)
        out.append(op)
    out += c[first_end:first]
    n = len(plan.incoming)
    out += c[first:first+n]
    contraction = step(d, stationary=True, offset=x0).contract
    patch = checks(d, offset=x0)

    def detectors(initial):
        result = stim.Circuit()
        for v, (b, support) in sorted(patch.items()):
            if all(initial[q] == b for q in support):
                result.append("DETECTOR", [stim.target_rec(measured[_wire(d, q)]-out.num_measurements)
                                           for q in sorted(contraction[v])])
        return result

    end = first + len(plan.rounds[0].labels)
    if detectors(old) != c[first+n:end]:
        raise ValueError("first stationary contractions do not reproduce the source circuit")
    out += detectors(new)
    out += c[end:]
    if mode == "row" and out != c:
        raise ValueError("round trip changed original lap")
    return out


def _groups(c):
    # Preserve all simultaneous detector flips and logical labels produced
    # by the SAME physical fault, including the two-qubit depolarizing terms.
    dem = c.detector_error_model(decompose_errors=False)
    options = {}
    for line in str(dem).splitlines():
        if not line.startswith("error("):
            continue
        terms = line.split()[1:]
        hits = tuple(int(x[1:]) for x in terms if x.startswith("D"))
        mask = sum(1 << int(x[1:]) for x in terms if x.startswith("L"))
        if "^" in terms:
            raise ValueError("unexpected decomposed error")
        options.setdefault(hits, set()).add(mask)
    return len(options), {h: ms for h, ms in options.items() if not h or len(ms) > 1}


def _coordinate(d, target):
    y, col = divmod(target.gate_target.value, SLOTS*(d+1))
    return 2*col + (y & 1), y


def _radius(d, xy):
    dx = abs(xy[0] - origin(d) - 1)
    return max(min(dx, SLOTS*(2*d+2)-dx), abs(xy[1]-1))


def audit(d, source, mode):
    c = physical(d, source, mode)
    unique, interesting = _groups(c)
    selected = stim.DetectorErrorModel()
    for hits, labels in interesting.items():
        for label in labels:
            selected.append("error", 1, [stim.target_relative_detector_id(i) for i in hits] +
                            [stim.target_logical_observable_id(i)
                             for i in range(14) if label >> i & 1])
    silent = Counter()
    ambiguous = Counter()
    ambiguous_xors = Counter()
    locations = defaultdict(list)
    extent = {"silent": [0, 0], "ambiguous": [0, 0]}
    top = []
    for err in c.explain_detector_error_model_errors(dem_filter=selected):
        terms = [x.dem_target for x in err.dem_error_terms]
        hits = tuple(sorted(x.val for x in terms if x.is_relative_detector_id()))
        mask = sum(1 << x.val for x in terms if x.is_logical_observable_id())
        kind = "ambiguous" if hits else "silent"
        if not err.circuit_error_locations:
            raise ValueError("unexplained intact signature")
        for loc in err.circuit_error_locations:
            ins = loc.instruction_targets
            key = (loc.stack_frames[0].instruction_offset, ins.target_range_start)
            wires = [_coordinate(d, w) for w in ins.targets_in_range]
            radius = max(_radius(d, q) for q in wires)
            extent[kind][0] = max(extent[kind][0], radius)
            extent[kind][1] = max(extent[kind][1], loc.tick_offset)
            locations[hits, mask].append(key)
            if not hits:
                silent[mask] += 1
                if (mask == Z4 and loc.tick_offset == 1 and ins.gate == "Z_ERROR"
                        and wires[0][1] == 1 and wires[0][0] > origin(d)+1):
                    top.append(wires[0][0] - origin(d))

    for hits, labels in interesting.items():
        if not hits:
            continue
        ambiguous[len(hits)] += 1
        for a, b in combinations(labels, 2):
            ambiguous_xors[a ^ b] += sum(
                x != y for x, y in product(locations[hits, a], locations[hits, b]))
    return dict(d=d, template="T+Y" if source else "T", preparation=mode,
                detectors=c.num_detectors, intact_syndromes=unique,
                silent_pauli_counts=dict(sorted(silent.items())),
                silent_paulis=silent.total(),
                silent_phase_top_resets=sorted(top),
                ambiguous_by_hit_count=dict(sorted(ambiguous.items())),
                ambiguous_syndromes=ambiguous.total(),
                distinct_location_pairs_by_xor=dict(sorted(ambiguous_xors.items())),
                max_radius_tick=extent)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", type=int, nargs="+", default=[5, 7, 9])
    parser.add_argument("--mode", choices=MODES, nargs="+", default=MODES)
    parser.add_argument("--template", choices=("T", "T+Y"), nargs="+")
    opt = parser.parse_args()
    results = []
    for d in opt.d:
        for name in opt.template or (["T+Y", "T"] if d <= 7 else ["T"]):
            for mode in opt.mode:
                report = audit(d, name == "T+Y", mode)
                results.append(report)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
