"""Audit the resident factory's adaptive dock control.

python -m php.walk_broadcast

This is a link experiment. Source, storage, timing, logic and local gate
selection are reliable. A fault is one flipped bit on one directed hop
at one clock tick. No changes to the six-bit command RTL are implied.
"""
import json
from collections import Counter
from math import ceil, comb

from .walk_drive import Drive
from .walk_program import DATA, SLOTS, early_y_program, windows, wiring


def _gates(d, op):
    drive = Drive(d, SLOTS, live=DATA)
    for window in windows(d, op):
        for frame in drive.run(window):
            a = frame.step
            yield (
                {(0, b, (q,)) for q, b in a.reset.items()}
                | {(5, b, (q,)) for q, b in a.measure.items()}
                | {(i, "CX", pair) for i, pairs in enumerate(a.cx, 1) for pair in pairs}
            )


def changed_sites(d, suffix="+NARROW"):
    """Include both ends of any changed CNOT. Coordinates are lab sites."""
    result = {}
    for t, (a, b) in enumerate(zip(_gates(d, "S" + suffix), _gates(d, "DUMP" + suffix),
                                   strict=True)):
        if a != b:
            result[t] = {q for _, _, targets in a ^ b for q in targets}
    return result


def subtree(d, taps):
    """Prune the existing diagonal tree. Return parents before children."""
    parent, depth = wiring(d)
    nodes = set()
    for q in taps:
        while q is not None and q not in nodes:
            nodes.add(q)
            q = parent[q]
    return {q: (parent[q], depth[q]) for q in sorted(nodes, key=lambda q: (depth[q], q))}


def transmit(tree, bit, faults=()):
    """Five groups of five symbols. Time zero is the first launch edge.

    Fault locations are (receiving node, send tick). One tick per hop,
    one per majority gate. Pipeline groups six ticks apart. Receivers
    can collect one group while transmitting the preceding one.
    """
    faults = set(faults)
    used = set()
    received = {}
    result = {}
    for node, (parent, depth) in tree.items():
        if not depth:
            result[node] = (0, bit)
            continue
        groups = []
        for group in range(5):
            if depth == 1:
                start, word = 6 * group, (bit,) * 5
            else:
                start, word = received[parent, group]
            locations = [(node, start + i) for i in range(5)]
            if not used.isdisjoint(locations):
                raise ValueError("two sends on the same link at the same tick")
            used.update(locations)
            word = tuple(b ^ (loc in faults) for b, loc in zip(word, locations))
            vote = int(sum(word) >= 3)
            # Last arrival at start+5. Local inner majority ready one tick later.
            groups.append(vote)
            if depth % 5 == 0:
                received[node, group] = start + 6, (vote,) * 5
            else:
                received[node, group] = start + 1, word
        result[node] = start + 7, int(sum(groups) >= 3)
    if faults - used:
        raise ValueError("fault outside the transmission")
    return result


def link_bound(hops, q, decisions, taps):
    """Union bound under local stochastic bit flips on link uses."""
    # Each wrong group requires at least one bad segment, with three
    # distinct symbol paths hit. Different groups use disjoint locations.
    inner = ceil(hops / 5) * comb(5, 3) * (5 * q) ** 3
    return min(1.0, decisions * taps * comb(5, 3) * inner ** 3)


def audit():
    from .walk_hierarchy import deadline, levels
    from .walk_hierarchy_decision import horizon
    from .walk_hierarchy_factory import T_CAPTURE
    from .walk_source import source

    d, width = 7, 112
    changes = changed_sites(d)
    if changes != changed_sites(d, ""):
        raise ValueError("standalone and shared dock footprints differ")
    taps = set.union(*changes.values())
    tree = subtree(d, taps)
    hops = max(h for _, h in tree.values())
    output = transmit(tree, 1)
    latency = max(output[q][0] for q in taps)
    fanout = Counter()
    for q in taps:
        if tree[q][1]:
            while tree[q][1] > 1:
                q = tree[q][0]
            fanout[q] += 1
    profile = horizon(d, "T", launch=True)
    last = []
    for i, lap in enumerate(early_y_program()):
        if lap.name == "T":
            base = i * width
            last.append(max(profile["direct"], deadline(levels(d), base + profile["ambiguity"]) - base))
    if max(last) >= T_CAPTURE:
        raise ValueError("early T capture can miss the final correction")
    launch = T_CAPTURE + 2
    phase = next(i for i, layer in enumerate(source(d).layers) if layer)
    return dict(
        d=d, lap=width, y_window=96, y_first_layer=divmod(96 * 6 + phase, 6),
        t_support=profile, last_updates=last, dispatch=launch,
        sites=len(wiring(d)[0]), changed={t: len(qs) for t, qs in changes.items()},
        taps=len(taps), nodes=len(tree), hops=hops, first_branches=sorted(fanout.values()),
        link_uses=25 * (len(tree) - 1), protected_ticks=latency,
        ready_unprotected=launch + hops,
        ready_protected_four_ticks_per_round=launch + ceil(latency / 4),
        bound_at_q_001=link_bound(hops, 0.001, len(last), len(taps)),
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
