"""Bounded-work station-local T-joins on the checked T and Y graphs.

Use as the always-available decoder, or run in parallel with a preferred
solver. No optimization library or unbounded step count on this path.
See docs/walking-lake-buffer-bound.md for the componentwise proof.
"""

from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache

import numpy as np


@dataclass(frozen=True)
class Sweep:
    """Debug certificate, omitted on the decoding path."""

    component: tuple[int, ...]
    active: frozenset[int]


def _contract(labels, candidates, forest):
    """Merge a simultaneous batch of tight edges by parallel hooking.

    Keep the lowest ranked outgoing edge at each current representative.
    The ordering is strict, so only length-two directed cycles can occur.
    Suppress the lower-indexed endpoint's pointer on a mutual choice.
    Each disappearing representative records exactly one tree edge.
    """
    n = len(labels)
    for _ in range((n - 1).bit_length()):
        choice = {}
        for rank, edge in candidates:
            u, v = edge
            a, b = labels[u], labels[v]
            if a == b:
                continue
            for left, right in ((a, b), (b, a)):
                if left not in choice or rank < choice[left][0]:
                    choice[left] = rank, right, edge
        if not choice:
            return labels
        link = list(range(n))
        for a, (rank, b, edge) in choice.items():
            if a < b and choice[b][0] == rank:
                continue
            link[a] = b
            forest.append(edge)
        for _ in range((n - 1).bit_length()):
            link = [link[v] for v in link]
        labels = tuple(link[v] for v in labels)
    if any(labels[u] != labels[v] for _, (u, v) in candidates):
        raise AssertionError("insufficient contraction stages")
    return labels


def _peel(forest, terminals):
    """Solve parity on all trees at once by a cyclic Euler tour per tree.

    Each vertex marks one incoming arc with its desired parity. Exactly
    one side of an edge is visited between its opposite arcs, so the
    difference of the two inclusive suffix parities determines that edge.
    List-ranking time is logarithmic even on an arbitrarily long chain.
    """
    n = len(forest) * 2
    if not n:
        return set()
    arriving = defaultdict(list)
    for i, (u, v) in enumerate(forest):
        arriving[v].append(2 * i)
        arriving[u].append(2 * i + 1)
    nxt = [0] * n
    mark = [False] * n
    for v, arcs in arriving.items():
        mark[arcs[0]] = v in terminals
        for i, a in enumerate(arcs):
            nxt[a] = arcs[(i + 1) % len(arcs)] ^ 1

    # Find one break per circuit by doubling. Then accumulate inclusive
    # suffix marks in each resulting list, with a separate null pointer.
    minima = list(range(n))
    jump = nxt
    for _ in range((n - 1).bit_length()):
        minima = [min(minima[i], minima[j]) for i, j in enumerate(jump)]
        jump = [jump[j] for j in jump]
    jump = [n if i == minima[i] else nxt[i] for i in range(n)] + [n]
    parity = mark + [False]
    for _ in range((n - 1).bit_length()):
        parity = [parity[i] ^ parity[j] for i, j in enumerate(jump)]
        jump = [jump[j] for j in jump]
    return {edge for j, edge in enumerate(forest) if parity[2 * j] ^ parity[2 * j + 1]}


class StationGraph:
    """Immutable undirected graph with one optimization-only boundary.

    Vertices 0..n-1 are internal detectors. n is the boundary. No metric
    closure or dynamically selected port labels. Edges are in priority
    order within an activation class. The proof works for any such order.
    """

    def __init__(self, n, edges):
        self.n = n
        self.edges = tuple(edges)
        adj = [[] for _ in range(n + 1)]
        for u, v in self.edges:
            if not 0 <= u < v <= n:
                raise ValueError("invalid station edge")
            adj[u].append(v)
            adj[v].append(u)
        if len(set(self.edges)) != len(self.edges):
            raise ValueError("ambiguous edge identity")
        # Compile time only. An ungrounded component has an even syndrome
        # on physical shots. Bound its active radius by its vertex count.
        dist = {n: 0}
        fifo = [n]
        for v in fifo:
            for u in adj[v]:
                if u not in dist:
                    dist[u] = dist[v] + 1
                    fifo.append(u)
        self.radius = max(max(dist.values()), n + 1 - len(dist))

    def solve(self, hits, *, trace=None):
        """Return selected edges. A trace additionally records certificates."""
        if not all(0 <= i < self.n for i in hits):
            raise ValueError("invalid detector index")
        if not hits:
            return set()
        labels = tuple(range(self.n + 1))
        forest = []
        for _ in range(self.radius):
            active = set()
            for v in hits:
                active.symmetric_difference_update((labels[v],))
            active.discard(labels[self.n])
            if not active:
                break
            if trace is not None:
                trace.append(Sweep(labels, frozenset(active)))
            candidates = []
            for i, edge in enumerate(self.edges):
                u, v = edge
                a, b = labels[u], labels[v]
                if a != b and (a in active or b in active):
                    # Prefer direct odd-odd connections for isolated pairs.
                    rank = (not (a in active and b in active), i)
                    candidates.append((rank, edge))
            labels = _contract(labels, candidates, forest)
        target = hits ^ ({self.n} if len(hits) % 2 else set())
        chosen = _peel(forest, target)
        actual = set()
        for e in chosen:
            actual.symmetric_difference_update(e)
        if actual != target:
            raise ValueError("infeasible station syndrome")
        if trace is not None:
            trace.append(tuple(forest))
        return chosen


@lru_cache(maxsize=16)
def station(graph):
    n = graph.num_detectors
    # Graph construction/check_graph is identical to the reference
    # matcher. Only rank by weights at compile time, with stable ties.
    indexed = []
    for u, v, data in graph.edges():
        edge = tuple(sorted((int(u), n if v is None else int(v))))
        indexed.append((data["weight"], edge, tuple(data["fault_ids"])))
    indexed.sort()
    labels = {edge: mask for _, edge, mask in indexed}
    return StationGraph(n, [e for _, e, _ in indexed]), labels


def decode_bounded(graph, syndromes):
    """Drop-in station solver returning the XOR of actual selected labels."""
    installed, labels = station(graph)
    out = np.zeros((len(syndromes), graph.num_fault_ids), dtype=np.uint8)
    for row, bits in zip(out, syndromes, strict=True):
        if len(bits) != installed.n:
            raise ValueError("wrong detector bus width")
        for e in installed.solve(set(map(int, np.flatnonzero(bits)))):
            for label in labels[e]:
                row[label] ^= 1
    return out


bounded_enabled = ContextVar("bounded_station_solver", default=False)


@contextmanager
def bounded_matching():
    """Run both source and reader through the bounded co-simulation path."""
    token = bounded_enabled.set(True)
    try:
        yield
    finally:
        bounded_enabled.reset(token)


def witness_groups(installed, actual):
    """Audit the proof on a comparison T-join C, never used in decoding.

    In a physical sum, C is the XOR of the per-fault comparison edges.
    Here we test *all* possible such C on small examples. Joining more
    of the groups via intact physical faults preserves the size bound.
    Return (comparison, selected, augmented forest) per group.
    """
    if not actual.issubset(installed.edges):
        raise ValueError("unknown comparison edge")
    ground = installed.n
    hits = set()
    for edge in actual:
        hits.symmetric_difference_update(edge)
    hits.discard(ground)
    trace = []
    chosen = installed.solve(hits, trace=trace)
    forest = trace.pop() if trace else ()
    augmented = set(chosen)

    # At each cut connect all the crossing ends *inside* every nonground
    # cluster, using its unique tree. Never connect through the ground.
    for sweep in reversed(trace):
        label = sweep.component
        touched = defaultdict(set)
        inside = defaultdict(list)
        for u, v in augmented:
            if label[u] != label[v]:
                touched[label[u]].add(u)
                touched[label[v]].add(v)
        for u, v in forest:
            if label[u] == label[v]:
                inside[u].append(v)
                inside[v].append(u)
        for c, marks in touched.items():
            if c == label[ground] or len(marks) < 2:
                continue
            root = next(iter(marks))
            fifo = [root]
            parent = {root: root}
            for v in fifo:
                for u in inside[v]:
                    if u not in parent:
                        parent[u] = v
                        fifo.append(u)
            if not marks.issubset(parent):
                raise AssertionError("crossing ends disconnected")
            for v in reversed(fifo[1:]):
                if v in marks:
                    u = parent[v]
                    augmented.add((min(u, v), max(u, v)))
                    marks.add(u)

    # Split the virtual boundary, as required for a physical witness.
    adj = defaultdict(set)
    for e in augmented | actual:
        for v in e:
            if v != ground:
                adj[v].add(e)
    while adj:
        stack = [next(iter(adj))]
        edges = set()
        while stack:
            for edge in adj.pop(stack.pop(), ()):
                edges.add(edge)
                stack.extend(v for v in edge if v != ground)
        comparison = actual & edges
        selected = chosen & edges
        connected = augmented & edges
        if len(connected) > 4 * len(comparison):
            raise AssertionError("unfunded auxiliary forest")
        yield comparison, selected, connected
