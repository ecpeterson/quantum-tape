"""Check or construct a source matching graph with local physical lifts.

Both paths propagate the signed effects of intact physical faults.
No boundary vertex is shared by distant matching components in the proof.
"""

from math import isfinite

import pymatching

from .walk_lake_source_response import projected_responses


def check_graph(circuit, ports, graph):
    """Sufficient finite test for the preferred weighted graph."""
    n = circuit.num_detectors - len(ports)
    if n != graph.num_detectors or graph.num_fault_ids != 2 + len(ports):
        raise ValueError("wrong projection onto the open boundary")
    edges, weights, unmatched = set(), [], set()
    for i, j, attrs in graph.edges():
        hits = (i,) if j is None else tuple(sorted((i, j)))
        edges.add(hits)
        weights.append(attrs["weight"])
        unmatched.add((hits, tuple(sorted(attrs["fault_ids"]))))
    if not weights or not all(isfinite(w) and w > 0 for w in weights):
        raise ValueError("expected positive finite edge costs")
    ratio = max(weights) / min(weights)
    if ratio > 4:
        raise ValueError(f"edge weight ratio exceeds the chosen bound of 4 ({ratio})")

    def paired(hits):
        if not hits:
            return True
        i, *rest = hits
        if (i,) in edges and paired(rest):
            return True
        return any(
            (i, j) in edges and paired(rest[:k] + rest[k + 1 :])
            for k, j in enumerate(rest)
        )

    count = largest = 0
    for hits, labels in projected_responses(circuit, n):
        count += 1
        largest = max(largest, len(hits))
        if len(hits) > 4 or not paired(hits):
            raise ValueError(f"no bounded local comparison for {hits}")
        unmatched.discard((hits, labels))
    if unmatched:
        raise ValueError(f"edge without an intact lift {min(unmatched)}")
    return {
        "edges": len(weights),
        "signatures": count,
        "max_hits": largest,
        "ratio": ratio,
    }


def reference_matching(circuit, ports):
    """Unit-cost matching on every intact one- or two-hit support.

    Call with all ordinary noise channels present. A physical lift exists
    for each edge by construction. Comparing with output data Paulis and
    record flips can use short paths, as proved in the source bound.
    """
    n = circuit.num_detectors - len(ports)
    graph = pymatching.Matching()
    seen = set()
    for hits, labels in projected_responses(circuit, n):
        if len(hits) not in (1, 2) or hits in seen:
            continue
        # Parallel hits admit different lifts. Keep one entire signature.
        seen.add(hits)
        if len(hits) == 1:
            graph.add_boundary_edge(hits[0], fault_ids=set(labels), weight=1)
        else:
            graph.add_edge(*hits, fault_ids=set(labels), weight=1)
    graph.ensure_num_fault_ids(len(ports) + 2)
    if graph.num_detectors != n or graph.num_fault_ids != len(ports) + 2:
        raise ValueError("reference graph missed a detector or port")
    return graph
