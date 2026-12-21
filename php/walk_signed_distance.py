"""Static audit of the open NARROW channel, with both detector ports included.

The graph counts decomposed edges. It need not count faulty physical gates.
"""
import argparse
from collections import deque
import json

from .walk_local_lift import Column, decode
from .walk_atlas_witness import TEMPLATES, path
from .walk_dual import sheet


def signed_distance(g):
    """Exact minimum size of a nonzero silent word in a flat edge graph."""
    if g.silent or g.ambiguous:
        raise ValueError("requires an unambiguous graph with no silent columns")
    potential = {}
    for start in range(len(g.near)):
        if start in potential:
            continue
        component = [start]
        potential[start] = 0
        for u in component:
            for v, m in g.near[u].items():
                new = potential[u] ^ m
                if v not in potential:
                    potential[v] = new
                    component.append(v)
                elif potential[v] != new:
                    raise ValueError("non-flat cycle")
    # First arrival from any boundary. Any collision of different colors
    # exhibits a logical path. A shortest such path must have a collision.
    dist = {v: 1 for v in g.bound}
    colors = {v: m ^ potential[v] for v, m in g.bound.items()}
    queue = deque(g.bound)
    best = None
    while queue:
        u = queue.popleft()
        for v in g.near[u]:
            if v in dist:
                if colors[u] != colors[v]:
                    n = dist[u]+1+dist[v]
                    best = n if best is None else min(best, n)
            else:
                dist[v] = dist[u] + 1
                colors[v] = colors[u]
                queue.append(v)
    return best


def columns(g):
    # One generator per undirected edge. Interior columns precede boundary
    # columns, independently of any label. Preserve both endpoint checks
    # even when one lies just outside the local solve region.
    for u, edges in enumerate(g.near):
        for v in sorted(edges):
            if u < v:
                yield Column(g.pos[u], frozenset((u,v)), edges[v])
    for u, m in g.bound.items():
        yield Column(g.pos[u], frozenset([u]), m)


def audit(d, name):
    g = sheet(d, (name, False, ""))
    n = signed_distance(g)
    a, _, _, b = path(d, g)
    # Try the optional conservative pre-pass before the main theorem's
    # stages. The witness has no earlier filter pairs.
    word, left, steps = decode([a,b], g.pos, columns(g), [2], tight=True)
    if left or word or len(steps)!=1:
        raise ValueError("pair did not resolve to the physical sign")
    return dict(d=d, template=name, vertices=len(g.pos), edges=len(g.arcs),
                open_signed_distance=n, repair=steps[0])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distances", type=int, nargs="+", default=[5,7,9])
    args = parser.parse_args()
    print(json.dumps([audit(d,name) for d in args.distances for name in TEMPLATES],indent=2))
