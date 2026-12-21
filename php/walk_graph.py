"""Finite graph decoder for a lap and lookahead, with a matching RTL core.

The graph itself depends on the operation, never on the measured hits.
Edges have XOR labels for a 14-bit packet and outgoing check ports. The
algorithm is deliberately simple so that all actions including split,
Y launch, and parking can run on the same engine.
"""

from heapq import heappop, heappush

import numpy as np

from .walk_noisy import Machine


class Graph:
    def __init__(self, matching):
        self.num_detectors = n = matching.num_detectors
        self.num_fault_ids = matching.num_fault_ids
        rows = [[] for _ in range(n)]
        self.boundary = [None] * n
        self.paths = [None] * n
        dist = [float("inf")] * n
        lightest = float("inf")
        queue = []
        for u, v, edge in matching.edges():
            w = edge["weight"]
            label = sum(1 << int(b) for b in edge["fault_ids"])
            if w <= 0:
                raise ValueError("expected low-rate fault priors")
            lightest = min(lightest, w)
            if v is None:
                self.boundary[u] = label
                dist[u] = w
                heappush(queue, (w, u, label))
            else:
                rows[u].append((w, v, label))
                rows[v].append((w, u, label))
        # Sufficient dual-price inequalities for the local certificate.
        # Use a small strict margin for the matching weight quantization.
        cutoff = lightest * 0.999
        self.single_safe = [w < 1.5 * cutoff for w in dist]
        self.pair_safe = [sum(w < 2 * cutoff for w, _, _ in row) for row in rows]
        # Offline Dijkstra to the nearest boundary, retaining only XORs.
        while queue:
            du, u, mask = heappop(queue)
            if self.paths[u] is not None:
                continue
            self.paths[u] = mask
            for w, v, label in rows[u]:
                if du + w < dist[v]:
                    dist[v] = du + w
                    heappush(queue, (du + w, v, mask ^ label))
        self.adj = [tuple((v, l) for w, v, l in sorted(row)) for row in rows]
        self.degree = max(map(len, self.adj))

    def components(self):
        """Disconnected detector regions, excluding open boundary vertices.

        A boundary edge terminates a path. It never joins two components.
        """
        ids = [-1] * self.num_detectors
        for v in range(len(ids)):
            if ids[v] < 0:
                ids[v] = v
                stack = [v]
                for u in stack:
                    for w, _ in self.adj[u]:
                        if ids[w] < 0:
                            ids[w] = v
                            stack.append(w)
        return ids

    def certified(self, hits):
        """Return a unique minimum-weight correction or None to escalate.

        Assign half the selected cost to each end of a direct pair, and
        the whole cost to a singleton. Two unpaired ends are at distance
        at least two (at least three if either is a singleton). Their
        prices sum to strictly less than any such connecting path.
        """
        live = set(hits)
        mask = 0
        for u in hits:
            mate = None
            for slot, (v, label) in enumerate(self.adj[u]):
                if v in live:
                    if mate is not None or slot >= self.pair_safe[u]:
                        return None
                    mate = v
                    if u < v:
                        mask ^= label
            if mate is None:
                if not self.single_safe[u]:
                    return None
                for v, _ in self.adj[u]:
                    if any(w != u and w in live for w, _ in self.adj[v]):
                        return None
                mask ^= self.boundary[u]
        return mask

    def correct(self, hits):
        """Resolve live hits in detector order. Each successful match consumes both ends."""
        live = set(hits)
        mask = 0
        for u in hits:
            if u in live:
                for v, label in self.adj[u]:
                    if v in live:
                        live.remove(u)
                        live.remove(v)
                        mask ^= label
                        break
        for u in hits:
            if u in live and self.boundary[u] is not None:
                live.remove(u)
                mask ^= self.boundary[u]
        for u in hits:
            if u in live and len(live) > 1:
                for v, a in self.adj[u]:
                    for w, b in self.adj[v]:
                        if w != u and w in live:
                            live.remove(u)
                            live.remove(w)
                            mask ^= a ^ b
                            break
                    else:
                        continue
                    break
        for u in live:
            if self.paths[u] is None:
                raise ValueError("unmatched event in a closed component")
            mask ^= self.paths[u]
        return mask

    def decode_batch(self, events):
        row_bytes = (self.num_fault_ids + 7) // 8
        data = b"".join(
            self.correct(np.flatnonzero(e).tolist()).to_bytes(row_bytes, "little") for e in events
        )
        return np.unpackbits(
            np.frombuffer(data, dtype=np.uint8).reshape(len(events), row_bytes),
            axis=1,
            bitorder="little",
            count=self.num_fault_ids,
        )


class GraphMachine(Machine):
    decoder_name = "graph"

    def make_decoder(self, key, following):
        if (key, following) not in self.decoders:
            self.decoders[key, following] = Graph(super().make_decoder(key, following))
        return self.decoders[key, following]


class GuardedMachine(Machine):
    """Try the local certificate on every window, then match only flagged ones."""

    decoder_name = "guarded"

    def __init__(self, *args, check=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.graphs = {}
        self.regions = {}
        self.sent = self.hits = self.groups = self.escalated = 0
        self.certified = self.calls = 0
        self.check = check

    def decode(self, key, following, events, out):
        if (key, following) not in self.graphs:
            matching = self.make_decoder(key, following)
            self.graphs[key, following] = Graph(matching)
            self.regions[key, following] = self.graphs[key, following].components()
        graph = self.graphs[key, following]
        regions = self.regions[key, following]
        result = np.zeros((len(events), 14 + out), np.uint8)
        residual = np.zeros_like(events)
        todo = []
        n = (14 + out + 7) // 8
        sent = hits = groups = escalated = 0
        for j, row in enumerate(events):
            vs = np.flatnonzero(row).tolist()
            hits += len(vs)
            if self.decoder_name == "components":
                blocks = {}
                for v in vs:
                    blocks.setdefault(regions[v], []).append(v)
                parts = list(blocks.values())
            else:
                parts = [vs] if vs else []
            word = 0
            need_matching = False
            groups += len(parts)
            for block in parts:
                guess = graph.certified(block)
                if guess is None:
                    sent += len(block)
                    escalated += 1
                    need_matching = True
                    residual[j, block] = 1
                else:
                    word ^= guess
            if need_matching:
                todo.append(j)
            if word:
                result[j] = np.unpackbits(
                    np.frombuffer(word.to_bytes(n, "little"), np.uint8),
                    bitorder="little",
                    count=14 + out,
                )
        if todo:
            result[todo] ^= super().decode(key, following, residual[todo], out)
        if self.check and not np.array_equal(result, super().decode(key, following, events, out)):
            raise ValueError("local certificate and matching disagree")
        if key[0] != "PARK":
            self.calls += len(events)
            self.certified += len(events) - len(todo)
            self.sent += sent
            self.hits += hits
            self.groups += groups
            self.escalated += escalated
        return result


class ComponentMachine(GuardedMachine):
    decoder_name = "components"


class SeedOverride:
    """Give the walking seam decoder ownership of T.a, with flag fallback.

    The early prefix is stitched using exactly the same previous carry as
    the full window. The other packet bits and all outgoing endpoints are
    still those of the graph engine. The local certificate applies only to
    the graph answer, never to this override.
    """

    def __init__(self, *args, **kwargs):
        from .walk_seed_ca import SeedWiring

        super().__init__(*args, **kwargs)
        self.head = SeedWiring(self.d, self.p or 0.0001, self.idle)

    def decode(self, key, following, events, out):
        from .walk_ca import Schedule
        from .walk_inline import local, pack

        result = super().decode(key, following, events, out)
        if key[0] != "T":
            return result
        hits = pack(events[:, self.head.full_index])
        guess, flags = local(self.head, hits, radius=4, schedule=Schedule())
        data = b"".join(x.to_bytes((len(events) + 7) // 8, "little") for x in (guess, flags))
        self.early, self.flags = np.unpackbits(
            np.frombuffer(data, np.uint8).reshape(2, -1),
            count=len(events),
            axis=1,
            bitorder="little",
        )
        self.graph_a = result[:, 10].copy()
        result[:, 10] = np.where(self.flags, self.graph_a, self.early)
        return result


class WalkingMachine(SeedOverride, GuardedMachine):
    """A walking T head backed by certified graph decoding and matching."""

    decoder_name = "walking"
