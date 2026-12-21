"""Minimum physical faults for a silent logical flip in walking CSS circuits.

    python -m php.walk_surgery_distance > docs/walk-surgery-distance.json

All observables in each trial use measurements of a single basis. Project a
physical Pauli to the anticommuting axis. Through these CSS gates this loses
neither a bit of the corresponding syndrome nor any observable. In particular
each of the 15 CX faults projects to II, PI, IP or PP at that same location.
Conversely every projected Pauli is itself allowed, and flips no check in
the other sector. No assumption of independence between components is used.
"""

import json
from collections import Counter, defaultdict, deque

import stim

from .walk_circuit import walking_memory
from .walk_head import parity_head
from .walk_prefix import prefix
from .walk_ring import Ring


def _schedule(circuit, readout):
    """Annotate measurement records and list occupied idles like walk_faults._noisy."""
    if readout not in ("X", "Z"):
        raise ValueError("expected X or Z readout")
    circuit.detector_error_model()  # require deterministic ideal comparisons
    record, axes, tape = [], [], []
    live, touched = set(), set()
    tick = detector = 0

    def finish():
        if live - touched:
            tape.append((tick, "idle", sorted(live - touched)))
        touched.clear()

    for op in circuit:
        name = op.name
        if name == "TICK":
            finish()
            tick += 1
            continue
        if name == "QUBIT_COORDS":
            continue
        qs = [q.value for q in op.targets_copy()]
        if name in ("DETECTOR", "OBSERVABLE_INCLUDE"):
            if name == "DETECTOR":
                bit = circuit.num_observables + detector
                detector += 1
                basis = "ZX"[int(op.gate_args_copy()[-1])]
            else:
                bit = int(op.gate_args_copy()[0])
                basis = readout
            for m in qs:
                if axes[m] != basis:
                    raise ValueError("mixed or mislabeled measurement basis")
                if basis == readout:
                    record[m] ^= 1 << bit
            continue
        if op.gate_args_copy() or len(set(qs)) != len(qs) or touched.intersection(qs):
            raise ValueError("expected disjoint noiseless layers")
        touched.update(qs)
        if name in ("R", "RX"):
            live.update(qs)
        elif not live.issuperset(qs):
            raise ValueError("gate on unoccupied site")
        elif name in ("M", "MX"):
            axes.extend(["X" if name == "MX" else "Z"] * len(qs))
            record.extend([0] * len(qs))
            live.difference_update(qs)
        elif name != "CX":
            raise ValueError(name)
        tape.append((tick, name, qs))
    finish()
    return record, tape


def _edges(circuit, readout, omit=()):
    """Reverse the CNOTs on record sensitivities. Keep one location per effect."""
    record, tape = _schedule(circuit, readout)
    response = [0] * circuit.num_qubits
    axis = "X" if readout == "Z" else "Z"
    n = circuit.num_observables
    edges = {}
    counts = Counter()

    def add(bits, sites, paulis):
        if not bits:
            return
        mask = bits & ((1 << n) - 1)
        hits = bits >> n
        a = hits.bit_length() - 1
        if a >= 0:
            hits ^= 1 << a
        b = hits.bit_length() - 1
        if b >= 0 and hits != 1 << b:
            raise ValueError("projected hyperedge requires a different lower bound")
        edges[a, b, mask] = (tick, name, sites, paulis)

    for tick, name, qs in reversed(tape):
        if name == "CX":
            for c, t in zip(qs[::2], qs[1::2]):
                if tick not in omit:
                    counts[name] += 1
                    add(response[c], (c, t), axis + "I")
                    add(response[t], (c, t), "I" + axis)
                    add(response[c] ^ response[t], (c, t), axis * 2)
                if axis == "X":
                    response[c] ^= response[t]
                else:
                    response[t] ^= response[c]
        else:
            counts[name] += len(qs)
            for q in reversed(qs):
                if name in ("M", "MX"):
                    response[q] = record.pop()
                if name == "idle" or name.endswith("X") == (readout == "X"):
                    add(response[q], (q,), axis)
                if name in ("R", "RX"):
                    response[q] = 0
    return edges, counts


def _graph(edges):
    """Find a small set of roots hitting every possible odd interior cycle."""
    graph = defaultdict(list)
    for (a, b, mask), fault in edges.items():
        graph[a].append((b, mask, fault))
        graph[b].append((a, mask, fault))
    potential = {}
    roots = defaultdict(int)
    for a in graph:
        if a == -1 or a in potential:
            continue
        potential[a] = 0
        stack = [a]
        while stack:
            u = stack.pop()
            for v, mask, _ in graph[u]:
                if v == -1:
                    continue
                value = potential[u] ^ mask
                if v not in potential:
                    potential[v] = value
                    stack.append(v)
                elif potential[v] != value:
                    # Gauge away the tree labels. The XOR around any cycle
                    # is unchanged, so every odd cycle contains a residual
                    # edge with its bit set. Either endpoint is a valid root.
                    roots[min(u, v)] |= potential[v] ^ value
    return graph, roots


def _shortest(graph, bit, roots):
    """Minimum odd cycle through the boundary or wholly in the interior.

    A silent odd fault set decomposes into cycles, at least one odd. For
    each candidate root, BFS on the graph with signs ignored gives a
    shortest-path tree. Every inconsistent edge closes an odd walk along
    two tree paths. From a root on a shortest odd cycle one such walk has
    length at most that cycle (sum the labels around it). The shortest
    walk over all roots is therefore tight. Replay checks realizability.
    """
    best = None
    starts = [-1, *(u for u, mask in roots.items() if mask & bit)]
    for root in starts:
        queue = deque([root])
        tree = {root: (0, 0, None, None)}
        while queue:
            u = queue.popleft()
            depth, label, _, _ = tree[u]
            if best and 2 * depth >= len(best[1]):
                break
            for v, delta, fault in graph[u]:
                if v == -1 and root != -1:
                    continue
                if v not in tree:
                    tree[v] = depth + 1, label ^ delta, u, fault
                    queue.append(v)
                    continue
                other, value, _, _ = tree[v]
                mask = label ^ delta ^ value
                if not mask & bit or (best and depth + 1 + other >= len(best[1])):
                    continue
                path = [fault]
                for here in (u, v):
                    while here != root:
                        _, _, here, edge = tree[here]
                        path.append(edge)
                best = mask, sorted(path)
    if not best:
        raise ValueError("unreachable sign")
    return best


def _replay(circuit, path, mask):
    """Saturate the lower bound with distinct physical faults, checked by Stim."""
    if len({(t, gate, tuple(qs)) for t, gate, qs, _ in path}) != len(path):
        raise ValueError("witness reuses a channel")
    ticks = [i for i, op in enumerate(circuit) if op.name == "TICK"] + [len(circuit)]
    out = stim.Circuit()
    start = 0
    for tick, name, qs, paulis in path:
        end = ticks[tick - 1] + 1 if name in ("M", "MX") else ticks[tick]
        out += circuit[start:end]
        start = end
        for q, p in zip(qs, paulis):
            if p != "I":
                out.append(p + "_ERROR", [q], 1)
    out += circuit[start:]
    hits, flips = out.compile_detector_sampler().sample(1, separate_observables=True)
    if hits.any() or sum(1 << i for i in flips[0].nonzero()[0].tolist()) != mask:
        raise ValueError("physical witness did not reproduce the silent flip")


def audit(circuit, readout, *, omit=()):
    """Distance per observable, allowing any flips on the other observables."""
    edges, counts = _edges(circuit, readout, omit)
    graph, roots = _graph(edges)
    signs = []
    for i in range(circuit.num_observables):
        mask, path = _shortest(graph, 1 << i, roots)
        _replay(circuit, path, mask)
        signs.append({"distance": len(path), "mask": mask, "faults": path})
    return {"locations": counts, "projected_signatures": len(edges), "signs": signs}


def swap_middle(circuit, before, rounds):
    """Exchange CX layers 2 and 3, verifying their ideal products agree."""
    ticks = [i for i, op in enumerate(circuit) if op.name == "TICK"]
    result = stim.Circuit()
    start = 0
    for r in range(before, before + rounds):
        x, y, z = ticks[6 * r + 2 : 6 * r + 5]
        ab, ba = circuit[x:z], circuit[y:z] + circuit[x:y]
        if stim.Tableau.from_circuit(ab) != stim.Tableau.from_circuit(ba):
            raise ValueError("middle layers do not commute")
        result += circuit[start:x] + ba
        start = z
    return result + circuit[start:]


def experiment(d):
    ring = Ring(d)
    trials = {}
    for basis in "ZX":
        trials["memory_" + basis] = walking_memory(d, ring.steps, basis, circumference=ring.width)

    def head(k):
        args = dict(ring.head_args, merge_rounds=k, after=ring.steps - ring.before - k)
        return {
            "pair_" + a + b: parity_head(d, a, readout=b, **args) for a, b in ("ZZ", "XX", "XZ")
        }

    def distances(trials):
        return [s["distance"] for t in trials.values() for s in t["signs"]]

    trials.update(head(d))
    native, exchanged, protected = {}, {}, {}
    for name, c in trials.items():
        before, rounds = (0, ring.steps) if name.startswith("memory") else (ring.before, d)
        altered = swap_middle(c, before, rounds)
        middle = {6 * r + j for r in range(before, before + rounds) for j in (3, 4)}
        native[name] = audit(c, name[-1])
        exchanged[name] = audit(altered, name[-1])
        protected[name] = audit(altered, name[-1], omit=middle)

    cuts = []
    for k in range(1, d + 1):
        live = audit(prefix(ring, k), "Z")
        split = (
            {name: audit(c, name[-1]) for name, c in head(k).items()}
            if k < d
            else {name: row for name, row in native.items() if name.startswith("pair")}
        )
        cuts.append({"k": k, "live_ZZ": live["signs"][0]["distance"], "split": distances(split)})
    return {
        "d": d,
        "circumference": ring.width,
        "before": ring.before,
        "after": ring.head_args["after"],
        "native": distances(native),
        "exchanged": distances(exchanged),
        "exchanged_clean_middle_CX": distances(protected),
        "cuts": cuts,
        "witnesses": {"native": native, "exchanged": exchanged} if d == 5 else {},
    }


if __name__ == "__main__":
    report = {
        "unit": "Minimum distinct physical faults flipping the selected sign with every detector quiet. Other signs unrestricted.",
        "channels": "Active gates and occupied idles. CX depolarizing, R/M flips in the preparation/readout basis, idle depolarizing.",
        "trials": "Ring(d) components over one lap. Moving ZZ after one pitch. Separate Z to Z, X to X, X to Z trials.",
        "order": [
            "memory Z",
            "memory X",
            "ZZ",
            "left Z",
            "right Z",
            "XX",
            "ZZ xor left Z xor right Z",
        ],
        "exchanged": "Exchange CX layers 2 and 3 every memory round or only during the pair's d merged rounds. Verify identical Clifford.",
        "exchanged_clean_middle_CX": "Same exchange, suppress only active CX fault channels on the two exchanged layers.",
        "cuts": "After k merged rounds. Live uses the causal prefix. Split actually separates and finishes the lap, in pair sign order.",
        "witnesses": "Stim replay checks every upper bound. d=5 examples give [tick, gate, sites, Pauli] and little-endian observable mask per trial.",
        "runs": [experiment(d) for d in (3, 5, 7, 9)],
    }
    print(json.dumps(report, indent=2))
