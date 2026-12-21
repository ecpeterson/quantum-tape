"""Fixed overlapping box decoder with tentative local spanning forests.

The three coordinate axes are t, x, y. Optional wrap on x. All decisions
use only the actual hit flags, incidence and fixed geometry order. Support
sets in trace mode are for verifying the binary lift, not live state.
"""
from collections import defaultdict
from dataclasses import dataclass
from itertools import product
import argparse
import json


@dataclass(frozen=True)
class Summary:
    roots: frozenset = frozenset()
    label: int = 0
    proof: frozenset = frozenset()

    def __xor__(self, other):
        return Summary(self.roots ^ other.roots, self.label ^ other.label,
                       self.proof ^ other.proof)


def combine(items):
    result = Summary()
    for item in items:
        result ^= item
    return result


class Boxes:
    """An indexed signed multigraph. A one-ended edge is an absorption."""
    def __init__(self, pos, columns, *, period=None, trace=False):
        self.period = period
        self.pos = pos
        self.columns = tuple(columns)
        self.adj = defaultdict(list)
        self.trace = trace
        for i, e in enumerate(self.columns):
            if len(e.detectors) > 2:
                raise ValueError("expected elementary incidence columns")
            for u in e.detectors:
                v = next((w for w in e.detectors if w != u), None)
                self.adj[u].append((v, i))

    def _box(self, lo, size):
        period = self.period
        def inside(u):
            t, x, y = self.pos[u]
            x -= lo[1]
            return (0 <= t-lo[0] < size and 0 <= y-lo[2] < size and
                    0 <= (x % period if period else x) < size)
        return inside

    def _route(self, source, lo, size, halo, finish):
        """Compute only the parts of a precomputable forest needed here."""
        if not source.roots:
            return source
        inside = self._box(lo, size)
        allowed = self._box(tuple(x-halo for x in lo), size+2*halo)
        remaining = set(source.roots)
        result = Summary(frozenset(), source.label, source.proof)
        while remaining:
            seed = min(remaining)
            queue, seen, ends = [seed], {seed}, []
            for u in queue:
                for v, i in self.adj[u]:
                    if v is None:
                        ends.append((u, i))
                    elif v not in seen and allowed(v):
                        seen.add(v)
                        queue.append(v)
            root = min(u for u in seen if inside(u))
            active = seen & remaining
            remaining -= active
            # This second BFS uses a fixed geometry root, even when inactive.
            order, parent = [root], {root: None}
            for u in order:
                for v, i in self.adj[u]:
                    if v in seen and v not in parent:
                        order.append(v)
                        parent[v] = (u, i)
            chosen = []
            if finish and len(active) % 2:
                if not ends:
                    return None
                v, i = min(ends)
                active.symmetric_difference_update((v,))
                chosen.append(i)
            for v in reversed(order[1:]):
                if v in active:
                    u, i = parent[v]
                    active.symmetric_difference_update((u,))
                    chosen.append(i)
            label = 0
            for i in chosen:
                label ^= self.columns[i].label
            result ^= Summary(frozenset((root,)) if root in active else frozenset(),
                              label, frozenset(chosen) if self.trace else frozenset())
        return result

    def decode(self, hits, scales, *, prefer_count=False, on_commit=None):
        """Return (committed packet word, active cell addresses, stage log).

        Cell existence encodes the nonempty OR, even with zero residual
        parity and zero label. A parent only sees its surviving children.
        Optional prefer_count breaks incomparable overlaps by original
        surviving hit count, then center. Every competitor gets a vote.
        Optional on_commit(radius, center, lift) observes each winner
        before it is folded into the packet, without influencing any tie.
        """
        hits = frozenset(hits)
        expected = hits
        pending = defaultdict(list)
        for u in hits:
            pending[self.pos[u]].append(Summary(frozenset((u,))))
        cells = {p: combine(v) for p, v in pending.items()}
        weights = {p:len(v) for p,v in pending.items()} if prefer_count else None
        total, logs, previous = Summary(), [], 1
        for t in scales:
            b = t//2
            if t < 2 or t % 2 or b % previous or (self.period and
                    (self.period % b or self.period < 4*t)):
                raise ValueError("need aligned nested cell widths and enough circumference")
            previous = b
            halo = b//4
            parents = defaultdict(list)
            counts = defaultdict(int)
            for p, summary in cells.items():
                parent = tuple(x//b*b for x in p)
                parents[parent].append(summary)
                if prefer_count:
                    counts[parent] += weights[p]
            weights = counts
            cells = {p: self._route(combine(v), p, b, halo, False) for p,v in parents.items()}
            coverage = defaultdict(set)
            for p in cells:
                for shift in product(range(-1,3), repeat=3):
                    z, x, y = (a+i*b for a,i in zip(p, shift, strict=True))
                    coverage[z, x % self.period if self.period else x, y].add(p)
            valid = {}
            for c, group in coverage.items():
                source = combine(cells[p] for p in group)
                ans = self._route(source, tuple(u-t for u in c), 2*t, halo, True)
                if ans is not None:
                    valid[c] = ans
            groups = {c: coverage[c] for c in valid}
            selected = sorted(count_winners(groups,weights) if prefer_count else winners(groups))
            for c in selected:
                if on_commit is not None:
                    on_commit(t, c, valid[c])
                total ^= valid[c]
                for p in coverage[c]:
                    del cells[p]
            logs.append(dict(t=t, input_cells=len(parents), candidates=len(coverage),
                             valid=len(valid), winners=selected, remaining=len(cells),
                             cumulative=total.label))
            if self.trace:
                # A parent may include a bit erased at a finer scale.
                # Apply the winning cores only to the prior survivors.
                removed = {p for c in selected for p in coverage[c]}

                def cell(u):
                    return tuple(x//b*b for x in self.pos[u])

                expected = {u for u in expected if cell(u) not in removed}
                residual = set(hits)
                check = 0
                for i in total.proof:
                    residual.symmetric_difference_update(self.columns[i].detectors)
                    check ^= self.columns[i].label
                if (check != total.label or residual != expected or
                        {cell(u) for u in expected} != set(cells)):
                    raise ValueError("wrong committed lift")
            if not cells:
                break
        return total.label, sorted(cells), logs


def count_winners(groups, weights):
    """Select only unanimous winners. A losing proposal can still block."""
    best = {}
    for c,group in groups.items():
        rank = -sum(weights[v] for v in group), c
        for v in group:
            if v not in best or rank < best[v]:
                best[v] = rank
    for c,group in groups.items():
        if all(best[v][1]==c for v in group):
            yield c


def winners(groups):
    """One max-by-inclusion proposal per unambiguous set, using only OR flags."""
    by_cell = defaultdict(list)
    for c, group in groups.items():
        for v in group:
            by_cell[v].append(c)
    for c, group in groups.items():
        if all(groups[q] < group or (groups[q] == group and q >= c)
               for v in group for q in by_cell[v]):
            yield c


def route_demo(d, name):
    from .walk_atlas_witness import path
    from .walk_dual import sheet
    from .walk_incidence import incidence
    pos, edges, _ = incidence(d, name)
    vertices = path(d, sheet(d, (name, False, "")))
    decoder = Boxes(pos, edges, period=7*(d+1), trace=True)
    label, remaining, steps = decoder.decode((vertices[0],vertices[-1]), [2,4])
    return dict(d=d, template=name, chain=list(vertices), hits=[pos[vertices[i]] for i in (0,-1)],
                packet=label, remaining=remaining, steps=steps)


if __name__ == "__main__":
    from .walk_atlas_witness import TEMPLATES
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--distances", nargs="+", type=int, default=[7,9])
    print(json.dumps([route_demo(d, name) for d in p.parse_args().distances
                      for name in TEMPLATES], indent=2))
