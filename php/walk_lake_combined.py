"""Compare a simultaneous preparation/join or split/read to a padded control.

Choose one projected fault incident on the first or last random-sector
comparison of the new or retiring patch. Choose the second incident on
the corresponding seam comparison. The padded control translates the
first fault with its patch boundary while leaving the seam fault in place.
Both graphs supply their own signs. This is an unweighted two-edge test.
"""

from collections import Counter
from itertools import product

from .walk_lake_overlap import batch


def _incident(g, geom, t, tile, axis, seam):
    """Index edges by the comoving coordinates relative to their own event."""
    result = {}
    for v in range(geom.cuts[t], geom.cuts[t + 1]):
        i, s, u, _ = geom.site[v]
        if (i, s, u == geom.d) != (tile, axis, seam):
            continue
        for w, mask in [(None, g.bound[v]), *g.near[v].items()]:
            hits = (v,) if w is None else tuple(sorted((v, w)))
            key = tuple(sorted((g.pos[h][0] - t, *g.pos[h][1:]) for h in hits))
            if result.setdefault(key, (hits, mask)) != (hits, mask):
                raise ValueError("ambiguous projected edge at a temporal face")
    return result


def _edges(model, contact, tile, birth):
    g, s = model
    geom = s.geom
    axis = contact.axis
    p = geom.life[tile]
    offset = 1 if birth else -1
    boundary = p.birth if birth else p.end
    switch = contact.start if birth else contact.stop
    kind = "birth" if birth else "end"
    # The old seam meets the birth wall. The new seam meets the read wall.
    tap = geom.faces[kind, tile, axis]
    if tap != geom.lip(contact.a, axis, 1, switch) or tap != geom.lip(
        contact.b, axis, -1, switch
    ):
        raise ValueError("temporal face and seam disagree on their frame tap")
    face = _incident(g, geom, boundary + offset, tile, axis, False)
    seam = _incident(g, geom, switch + offset, contact.a, axis, True)
    if not face or not seam:
        raise ValueError("missing comparison at a combined operation")
    return face, seam


def _pairs(a, b):
    """Each unordered pair of distinct edges appears once per corner.

    An edge from the temporal face to the seam can play either role in
    the simultaneous circuit. In the padded control the two neighborhoods
    are disjoint. Check that no paired assignment has a second match.
    """
    keys = list(
        product(*(sorted(x.keys() & y.keys()) for x, y in zip(a, b, strict=True)))
    )
    for face, seam in (a, b):
        all_pairs = {
            tuple(sorted((x, y)))
            for x in face.values()
            for y in seam.values()
            if x != y
        }
        paired = [tuple(sorted((face[k], seam[l]))) for k, l in keys]
        remaining = sorted(all_pairs.difference(paired))
        if len(remaining) + len(paired) != len(all_pairs):
            raise ValueError("nonunique match, increase padding")
        yield paired, remaining


def _cases(pairs):
    return [(tuple(sorted(set(a) ^ set(b))), x ^ y) for (a, x), (b, y) in pairs]


def _example(model, edges, phase):
    g, s = model
    cases = _cases([edges])
    _, ca = batch(s, cases, phase)
    return {
        "edges": edges,
        "positions": [[g.pos[v] for v in h] for h, _ in edges],
        "truth": cases[0][1],
        "output": sum(v << j for j, v in enumerate(ca.output)),
        "rejected": bool(ca.rejected),
        "pending": any(ca.residual()),
    }


def combined(simultaneous, padded):
    """Run every corner and drift phase on two aligned (graph, schedule) pairs.

    A phase aligns to the fixed join or split. The earlier preparation or
    later read in the padded control sees its own physical drift phase.
    """
    from .walk_lake_overlap_trials import measure

    _, s = simultaneous
    _, r = padded
    if s.period != r.period or s.geom.contacts != r.geom.contacts:
        raise ValueError("need aligned contacts and drift periods")
    labels = ("simultaneous", "padded")
    shared = {name: Counter() for name in labels}
    unmatched = {name: Counter() for name in labels}
    differences = Counter(changed_truth=0, changed_status=0)
    corners, examples = [], {}
    for c in s.geom.contacts:
        for i, birth in product((c.a, c.b), (True, False)):
            p, q = s.geom.life[i], r.geom.life[i]
            if not (
                p.prep and p.birth == c.start if birth else p.read and p.end == c.stop
            ):
                continue
            switch = c.start if birth else c.stop
            moved = q.birth if birth else q.end
            if (p.slot, p.prep, p.read) != (q.slot, q.prep, q.read) or not (
                moved < switch if birth else moved > switch
            ):
                raise ValueError("need matching padded patch lifetimes")
            (left, only_l), (right, only_r) = _pairs(
                _edges(simultaneous, c, i, birth), _edges(padded, c, i, birth)
            )
            a, b = _cases(left), _cases(right)
            extras = _cases(only_l), _cases(only_r)
            changed = [
                j for j, (x, y) in enumerate(zip(a, b, strict=True)) if x[1] != y[1]
            ]
            corners.append(
                {
                    "slot": p.slot,
                    "operation": "prep" if birth else "read",
                    "switch": switch,
                    "padded": moved,
                    "paired": len(a),
                    "changed_truth": len(changed),
                    "simultaneous_only": len(only_l),
                    "padded_only": len(only_r),
                }
            )
            differences["changed_truth"] += len(changed) * s.period

            selected = {}
            if changed:
                # Prefer two one-ended edges for an easily replayed example.
                j = min(changed, key=lambda j: len(a[j][0]) + len(b[j][0]))
                selected["changed_truth"] = j, 0
            for phase in range(s.period):
                results = []
                for key, schedule, cases, extra in zip(
                    labels, (s, r), (a, b), extras, strict=True
                ):
                    stats, wrong, rejected, pending = measure(schedule, cases, phase)
                    shared[key].update(stats)
                    unmatched[key].update(measure(schedule, extra, phase)[0])
                    results.append((wrong, rejected, pending))
                (w, z, m), (ww, zz, mm) = results
                diff = (w ^ ww) | (z ^ zz) | (m ^ mm)
                differences["changed_status"] += diff.bit_count()
                if diff:
                    selected.setdefault(
                        "changed_status", ((diff & -diff).bit_length() - 1, phase)
                    )
            for name, (j, phase) in selected.items():
                if name not in examples:
                    examples[name] = {
                        "slot": p.slot,
                        "switch": switch,
                        "phase": phase,
                        "simultaneous": _example(simultaneous, left[j], phase),
                        "padded": _example(padded, right[j], phase),
                    }
    if not corners:
        raise ValueError("first schedule has no combined operations")
    return {
        "phases": s.period,
        "corners": corners,
        "paired": shared,
        "differences": differences,
        "unmatched": unmatched,
        "examples": examples,
    }
