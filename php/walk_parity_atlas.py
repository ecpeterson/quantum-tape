"""Compile a signed surgery graph into local inputs to binary Lake grids.

For each detector choose the two closest inequivalent boundary completions.
A chart bit chooses between them. The route to a boundary is only used to
compile these labels and coordinates. No live samples enter this compiler.
"""

from collections import Counter, deque
from dataclasses import dataclass
from functools import lru_cache

from .walk_dual import sheet
from .walk_noisy import PARK
from .walk_program import split_action


@dataclass
class Atlas:
    entries: list
    components: list
    last: dict
    max_distance: int


def distances(g, sources):
    near = g.near
    dist = dict.fromkeys(sources, 1)
    todo = deque(sources)
    while todo:
        v = todo.popleft()
        for u in near[v]:
            if u < g.n and u not in dist:
                dist[u] = dist[v] + 1
                todo.append(u)
    return dist


@lru_cache(maxsize=32)
def compile_atlas(d, key, receiver_rounds=None):
    g = sheet(d, key, receiver_rounds if key == PARK else None)
    inject = key[0] == "T" or split_action(key[0])[0] == "S"
    gauge = {}
    entries = [None] * g.n
    components = []
    last = {}
    maximum = 0
    for root in range(g.n):
        if root in gauge:
            continue
        comp = [root]
        gauge[root] = 0
        groups = {}
        for v in comp:
            if v in g.bound:
                label = g.bound[v] ^ gauge[v]
                groups.setdefault(label, []).append(v)
            for u, m in g.near[v].items():
                if u >= g.n:
                    continue
                p = gauge[v] ^ m
                if u not in gauge:
                    comp.append(u)
                    gauge[u] = p
                elif gauge[u] != p:
                    raise ValueError(f"non-flat signed graph for {key}")
        if not groups:
            raise ValueError(f"isolated component for {key}")
        dist = {m: distances(g, vs) for m, vs in groups.items()}
        components.append((len(comp), sorted(groups)))
        # Fix the otherwise arbitrary additive gauge once per component.
        # Prefer the side that requires no packet change on most sites.
        count = Counter(gauge[v] for v in comp)
        rank = {m: i for i, m in enumerate(sorted(groups, key=lambda m: (-count[m], m)))}
        for v in comp:
            t, x, y = g.pos[v]
            choices = sorted(groups, key=lambda m: (dist[m][v], rank[m]))[:2]
            if len(choices) == 1:
                entries[v] = (gauge[v] ^ choices[0], 0, None)
                continue
            a, b = sorted(choices, key=rank.get)
            da, db = dist[a][v], dist[b][v]
            maximum = max(maximum, da, db)
            # Keep both interior points even at the growing ancilla tip.
            col = max(1, min(d - 1, (2 * d * da + da + db) // (2 * (da + db))))
            # Compressed transverse coordinate. A horizontal row of
            # data errors affects X-frame bits. Mixed/preparation regions
            # also use a single local transverse coordinate.
            delta = a ^ b
            horizontal = bool(delta & 31 or inject and delta & 1024)
            row = ((y if horizontal else x) % (d + 1)) // 2
            entries[v] = (gauge[v] ^ a, delta, (col, row))
            last[delta] = max(last.get(delta, 0), t)
    return Atlas(entries, components, last, maximum)


if __name__ == "__main__":
    from .walk_frame_trace import _key_for

    for template in [
        "T",
        "S",
        "WAIT+Y",
        "CX0",
        "XC1",
        "SWAP1",
        "SWAP2",
        "SWAP3",
        "DUMP",
        "CHECK",
        "WAIT_OUT",
        "INIT",
        "ACCEPT",
        "REJECT",
        "PARK",
    ]:
        a = compile_atlas(7, _key_for(template))
        print(template, a.last, a.max_distance, flush=True)
