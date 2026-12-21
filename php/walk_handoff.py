"""How many report flips can change a sign without changing any detector?

Run python -m php.walk_handoff > docs/factory-distances.json. Each case
assumes correct incoming signs and one fixed circuit. This is a readout
distance for a single decoding window, not a fault distance for the
adaptive computation. Witness indices are zero based, starting at the
current lap's first readout and continuing into any receiver prefix.
"""
from collections import deque
import json

import numpy as np

from .walk_readout import window


def shortest_undetected(h, label):
    """Find a minimum-weight binary e with H e = 0 and label e = 1.

    Each column has up to two endpoints. Attach missing endpoints to
    one extra vertex. The extra parity equation is redundant, so the
    undetected sets are precisely unions of cycles, including loops and
    parallel edges. A minimum odd set is a single odd cycle.

    In a graph with two copies of each vertex, traversing a labelled
    edge switches copies. Search for a path between copies of the same
    vertex. It suffices to try one endpoint of each labelled edge since
    an odd cycle must contain at least one. Return the column indices
    of a witness, or None if the label is determined by the detectors.
    """
    h = h.tocsc()
    boundary, n = h.shape
    label = np.asarray(label)
    if label.shape != (n,) or not np.all((label == 0) | (label == 1)):
        raise ValueError("expected one binary label per report")
    if np.any(np.diff(h.indptr) > 2) or np.any(h.data != 1):
        raise ValueError("each report must flip at most two detectors")
    edges = [[] for _ in range(boundary+1)]
    starts = set()
    for j in range(n):
        support = h.indices[h.indptr[j]:h.indptr[j+1]]
        a = int(support[0]) if len(support) else boundary
        b = int(support[1]) if len(support) == 2 else boundary
        bit = int(label[j])
        if bit:
            starts.add(b)
        edges[a].append((2*b+bit, j))
        edges[b].append((2*a+bit, j))

    best = None
    for root in sorted(starts, reverse=True):
        start = 2*root
        queue = deque([(start, 0)])
        prev = {start: None}
        while queue and start+1 not in prev:
            v, depth = queue.popleft()
            if best is not None and depth+1 >= len(best):
                break
            for dest, j in edges[v//2]:
                u = dest ^ (v & 1)
                if u in prev:
                    continue
                prev[u] = (v, j)
                queue.append((u, depth+1))
        u = start+1
        if u in prev:
            path = []
            while u != start:
                u, j = prev[u]
                path.append(j)
            best = tuple(sorted(path))
            if len(best) == 1:
                break
    return best


def measure(w, key):
    """Compute and check a witness against the original parity matrices."""
    label = w.f.getrow(w.keys.index(key)).toarray()[0]
    witness = shortest_undetected(w.h, label)
    if witness is None:
        return dict(distance=None, reports=None)
    error = np.zeros(w.h.shape[1], dtype=np.uint8)
    error[list(witness)] = 1
    if np.any((w.h @ error) & 1) or (label @ error) % 2 != 1:
        raise ValueError("invalid readout witness")
    return dict(distance=len(witness), reports=list(witness))


def distances(d):
    """Check the T decision with normal slack, then three output cuts."""
    def case(current, following, *keys):
        w = window(d, (current, False, ""), following, d)
        return dict(lap_reports=w.n, prefix_reports=w.more,
                    **{key: measure(w, key) for key in keys})

    return dict(d=d, lookahead=d,
                T=case("T", ("WAIT", True, ""), "a"),
                open=case("ACCEPT", None, "x0", "z0"),
                moving=case("ACCEPT", ("WAIT", False, "CHECK"), "x0", "z0"),
                parked=case("ACCEPT", ("PARK", False, ""), "x0", "z0"))


if __name__ == "__main__":
    print(json.dumps([distances(d) for d in (3, 5, 7)], indent=2))
