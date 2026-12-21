"""Verify the *chosen* source correction before using its port labels.

The common case costs a pass over the chosen edges. For long corrections
we use an integer T-join and a checked packing of cuts. See
docs/walking-lake-matching-review.md for the two componentwise bounds.
"""

from collections import defaultdict
from itertools import pairwise

import numpy as np

from .walk_lake_bounded_join import bounded_enabled, decode_bounded

# These constants only need to be fixed independently of d.
EDGES_PER_HIT = 8
OUTSIDE_COST = 5
BOUNDARY = -1


def edge(u, v):
    return (u, v) if u < v else (v, u)


def _boundary(chain):
    odd = set()
    for u, v in chain:
        odd.symmetric_difference_update((u, v))
    odd.discard(BOUNDARY)
    return odd


def short_components(chain, hits):
    """Verify the size bound without joining unrelated boundary stubs."""
    if _boundary(chain) != hits:
        return False
    adj = defaultdict(list)
    for e in chain:
        for u in e:
            if u != BOUNDARY:
                adj[u].append(e)
    while adj:
        todo = [next(iter(adj))]
        used = set()
        count = 0
        while todo:
            v = todo.pop()
            if v in adj:
                count += v in hits
                for e in adj.pop(v):
                    used.add(e)
                    todo.extend(e)
        if len(used) > EDGES_PER_HIT * count:
            return False
    return True


def verify_cuts(costs, chain, hits, levels):
    """Check a packing in the graph with each edge split into 2*cost steps.

    A segment rising from t to t+1 cuts the sublevel component at its low
    end. The two slopes from u,v meet at levels[u]+levels[v]+cost. Only
    chosen edges need individual segment visits. No optimizer is used.
    """
    if _boundary(chain) != hits or not chain.issubset(costs):
        return False
    joins = defaultdict(list)
    exits = defaultdict(list)
    for (u, v), w in costs.items():
        a, b = levels.get(u), levels.get(v)
        if type(w) is not int or not 1 <= w <= OUTSIDE_COST:
            return False
        if type(a) is not int or type(b) is not int or abs(a - b) > w:
            return False
        peak = a + b + w
        joins[peak].append((u, v))
        if (u, v) in chain:
            for t in range(2 * a, peak):
                exits[t].append(u)
            for t in range(2 * b, peak):
                exits[t].append(v)

    # At a given height two ends are connected precisely if there is a
    # path along original edges whose peaks have all entered the sublevel.
    parent = {v: v for v in levels}

    def root(v):
        while parent[v] != v:
            parent[v] = parent[parent[v]]
            v = parent[v]
        return v

    for t in sorted(joins.keys() | exits.keys()):
        for u, v in joins[t]:
            parent[root(u)] = root(v)
        if t in exits and len({root(u) for u in exits[t]}) != len(exits[t]):
            return False
    return True


def _component_certificate(graph, terminals):
    """Construct a minimum join and distance labels in integer arithmetic."""
    import networkx as nx

    # Distances on the original graph. Only a hit needs to be a source.
    distances = {}
    for v in terminals:
        distances[v] = nx.single_source_dijkstra_path_length(graph, v)

    def matching(nodes):
        metric = nx.Graph()
        for j, v in enumerate(nodes):
            for u in nodes[:j]:
                metric.add_edge(u, v, weight=distances[u][v])
        pairs = nx.min_weight_matching(metric) if nodes else set()
        if 2 * len(pairs) != len(nodes):
            raise ValueError("incomplete pairing of source detectors")
        return pairs, sum(distances[u][v] for u, v in pairs)

    pairs, optimum = matching(terminals)
    chain = set()
    for u, v in pairs:
        path = nx.dijkstra_path(graph, u, v)
        for a, b in pairwise(path):
            chain.symmetric_difference_update((edge(a, b),))

    # Fix root r in T. Toggle r and x. Pair x with one of T - r, allowing
    # a zero-length pair if it occurs twice. This takes |T|-1 extra solves.
    rest = terminals[1:]
    bases = {}
    for j, v in enumerate(rest):
        _, value = matching(rest[:j] + rest[j + 1 :])
        bases[v] = value - optimum
    levels = {x: min(bases[v] + distances[v][x] for v in rest) for x in graph}
    return chain, levels


def certify_long(edges, proposed, hits):
    """Keep the proposed join when it is optimal for the relaxed costs."""
    import networkx as nx

    costs = {e: (1 if e in proposed else OUTSIDE_COST) for e in edges}
    graph = nx.Graph()
    graph.add_weighted_edges_from((u, v, w) for (u, v), w in costs.items())
    if not hits.issubset(graph):
        raise ValueError("unknown source detector")
    answer = set()
    levels = {}
    for nodes in nx.connected_components(graph):
        terminals = nodes & hits
        if len(terminals) & 1:
            if BOUNDARY not in nodes:
                raise ValueError("odd closed source component")
            terminals.add(BOUNDARY)
        if not terminals:
            levels.update(dict.fromkeys(nodes, 0))
            continue
        solution, labels = _component_certificate(
            graph.subgraph(nodes), sorted(terminals)
        )
        answer.update(solution)
        levels.update(labels)
    if verify_cuts(costs, proposed, hits, levels):
        return proposed, levels
    if not verify_cuts(costs, answer, hits, levels):
        raise ValueError("invalid source cut certificate")
    return answer, levels


def _labels(graph, e):
    u, v = e
    if u == BOUNDARY:
        return graph.get_boundary_edge_data(v)["fault_ids"]
    return graph.get_edge_data(u, v)["fault_ids"]


def checked_chain(graph, syndrome):
    """Get a verified correction and the type of its certificate."""
    hits = set(map(int, np.flatnonzero(syndrome)))
    if not hits:
        return set(), "empty"
    proposed = set()
    try:
        for i, j in graph.decode_to_edges_array(syndrome):
            u, v = edge(int(i), int(j))
            present = (
                graph.has_boundary_edge(v) if u == BOUNDARY else graph.has_edge(u, v)
            )
            if not present or u == v:
                raise ValueError("invalid proposed source edge")
            proposed.symmetric_difference_update(((u, v),))
    except (ValueError, RuntimeError, OverflowError):
        # No hint from the fast path. Solve the unit-cost problem.
        proposed.clear()
    if short_components(proposed, hits):
        return proposed, "short"
    edges = {edge(i, BOUNDARY if j is None else j) for i, j, _ in graph.edges()}
    solution, _ = certify_long(edges, proposed, hits)
    return solution, "cuts" if solution == proposed else "repaired"


def decode_checked(graph, syndromes):
    """Derive signs and predicted departure checks from checked edges only."""
    if bounded_enabled.get():
        return decode_bounded(graph, syndromes)
    predictions = np.zeros((len(syndromes), graph.num_fault_ids), dtype=np.uint8)
    for row, syndrome in zip(predictions, syndromes, strict=True):
        chain, _ = checked_chain(graph, syndrome)
        for e in chain:
            for label in _labels(graph, e):
                row[label] ^= 1
    return predictions
