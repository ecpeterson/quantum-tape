"""Compile the sparse incidence problem for the revised walking factory.

Physical faults can be represented by *correlated groups* of elementary
readout flips and X/Z components at extraction cuts. Generate a spanning
set by injecting these directly into the ideal circuit, with all Y cuts at
the source clock. No decomposition of the original noisy circuit's DEM.
"""
import argparse
from collections import Counter
from itertools import groupby
import json

import stim

from .walk_faults import _patches, _wire, slab
from .walk_frame_trace import _key_for
from .walk_local_lift import Column
from .walk_port_rank import JOINS, layout
from .walk_program import SLOTS, DOCK
from .walk_tip_audit import physical


def elementary(d, name):
    """Place independent probe channels only to enumerate binary generators."""
    key = _key_for(name)
    _, source, _ = key
    original = physical(d, True, "inclusive") if name == "T+Y" else slab(d, key)
    c = original.without_noise()
    p = 2*d+2
    width = SLOTS*p
    incoming, _, _ = layout(d, name)
    start = _patches(d)
    live = {_wire(d, q) for v in incoming for q in start[v][1]}
    end = 6*(d if name == "PARK" else width)
    return probe_components(c, live, d, end, source=source)


def probe_components(c, live, d, end, *, source=False):
    """Place readout and data-component probes in an ideal annotated circuit."""
    live = set(live)
    p = 2*d+2
    width = SLOTS*p
    out = stim.Circuit()
    count = Counter()
    tick = 0
    # The last 13 layers belong to the transition. Each pre-transition
    # extraction ends in the 10th layer. Only these data cuts may be used.
    cuts = {end - 13 - 10*i for i in range(d//2+1)} if source else set()

    def close_layer():
        if not tick:
            return
        launch = source and tick > 6*(width-p)
        if tick % 6 and tick not in cuts:
            return
        data = []
        for q in live:
            y, x = divmod(q, width//2)
            local = launch and DOCK*p <= 2*x + y%2 < (DOCK+1)*p
            at_cut = (tick in cuts or tick == end) if local else tick % 6 == 0
            if at_cut:
                data.append(q)
        if data:
            for axis in "XZ":
                out.append(axis+"_ERROR", sorted(data), 0.001)
            count["data_components"] += 2*len(data)

    done = False
    for op in c:
        if op.name == "TICK":
            close_layer()
            tick += 1
        elif tick == end and not done and op.name in ("MPP", "DETECTOR", "OBSERVABLE_INCLUDE"):
            close_layer()
            done = True
        if op.name in ("R", "RX"):
            live.update(u.value for u in op.targets_copy())
        if op.name in ("M", "MX"):
            targets = op.targets_copy()
            live.difference_update(u.value for u in targets)
            count["readout_flips"] += len(targets)
            out.append(op.name, targets, 0.001)
        else:
            out.append(op)
    if not done:
        close_layer()
    if tick != end or c != out.without_noise():
        raise ValueError("cut insertion changed the ideal circuit")
    return out, count


def _location_key(location):
    gate = location.instruction_targets
    return (location.tick_offset, gate.gate,
            tuple(q.gate_target.value for q in gate.targets_in_range))


def ordered_signatures(c):
    """Keep each signed edge, choosing the first parallel edge geometrically.

    Stim can coalesce several elementary probes and order their signatures
    by the logical mask. Trace only the ambiguous families back to the
    probe circuit. The minimum of the class minima is the first physical
    alternative even when changing the signs splits or merges classes.
    """
    dem = c.detector_error_model(decompose_errors=False)
    signatures = []
    for line in str(dem).splitlines():
        if not line.startswith("error("):
            continue
        items = line.split()[1:]
        hits = tuple(sorted(int(u[1:]) for u in items if u.startswith("D")))
        label = sum(1 << int(u[1:]) for u in items if u.startswith("L"))
        if len(hits) > 2 or "^" in items:
            raise ValueError(line)
        signatures.append((hits, label))
    signatures.sort(key=lambda s: s[0])
    # The solver ignores silent columns. Their masks are still audited.
    ambiguous = {}
    subset = stim.DetectorErrorModel()
    for hits, group in groupby(signatures, key=lambda s: s[0]):
        family = list(group)
        if hits and len(family) > 1:
            ambiguous[hits] = family
            for _, label in family:
                subset.append("error", 0.001, [
                    *(stim.target_relative_detector_id(u) for u in hits),
                    *(stim.target_logical_observable_id(i) for i in range(label.bit_length())
                      if label >> i & 1)])
    if ambiguous:
        keys = {}
        for explanation in c.explain_detector_error_model_errors(
                dem_filter=subset, reduce_to_one_representative_error=False):
            terms = [t.dem_target for t in explanation.dem_error_terms]
            hits = tuple(sorted(t.val for t in terms if t.is_relative_detector_id()))
            mask = sum(1 << t.val for t in terms if t.is_logical_observable_id())
            keys[hits, mask] = min(map(_location_key, explanation.circuit_error_locations))
        for family in ambiguous.values():
            if len({keys[s] for s in family}) != len(family):
                raise ValueError("ambiguous physical probe identity")
        signatures.sort(key=lambda s: (s[0], keys.get(s, ())))
    return signatures


def incidence(d, name):
    """Return complete signed edge alternatives, including parallel edges."""
    c, counts = elementary(d, name)
    incoming, last, rows = layout(d, name)
    if name == "PARK":
        last = incoming
    width = SLOTS*(d+1)
    pos = [(t, (x//2) % width, y//2) for t, row in enumerate([*rows, last]) for x,y in row]
    if len(pos) != c.num_detectors:
        raise ValueError("wrong geometry")
    edges, silent = [], []
    max_jump = [0]*3
    degree = Counter()
    for hits, label in ordered_signatures(c):
        if not hits:
            silent.append(label)
            continue
        if len(hits) == 2:
            delta = [abs(x-y) for x,y in zip(pos[hits[0]], pos[hits[1]], strict=True)]
            delta[1] = min(delta[1], width-delta[1])
            max_jump = list(map(max, max_jump, delta))
        # Give a nonempty column the address of its first detector.
        edges.append(Column(pos[min(hits)], frozenset(hits), label))
        degree.update(hits)
        counts["pairs" if len(hits) == 2 else "ends"] += 1
    summary = dict(d=d, name=name, **counts, silent=sorted(silent), max_jump=max_jump,
                   detectors=len(pos), max_degree=max(degree.values(), default=0))
    return pos, edges, summary


def audit(ds):
    for d in ds:
        for name in JOINS:
            yield incidence(d,name)[2]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--distances", nargs="+", type=int, default=[5,7])
    print(json.dumps(list(audit(p.parse_args().distances)), indent=2))
