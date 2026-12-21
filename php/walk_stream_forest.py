"""On-demand signed routing maps for the walking detector stream.

The graph fixes the answer to a geometry query before any measurements
arrive. Only cells and proposals actually queried consume cache space.
"""
from bisect import bisect_left
from collections import OrderedDict


class StreamForest:
    """Index one detector graph for repeated local routing queries.

    The input order of the edges fixes all parallel-edge and BFS ties.
    Coordinates are (time, x, y), optionally periodic in x. Different
    detector IDs remain independent even when their coordinates coincide.
    A single caller owns the traversal scratch space and the cache.
    """

    def __init__(self, pos, edges, period=None, *, cache_entries=65536):
        if period is not None and period <= 0:
            raise ValueError("positive circumference required")
        if cache_entries < 0:
            raise ValueError("negative cache capacity")
        self.period = period
        self._capacity = cache_entries
        self.clear_cache()

        # Nested range index. Clip to populated times and columns before
        # examining individual vertices, even for very large padded boxes.
        rows = {}
        for u, (t,x,y) in enumerate(pos):
            if period is not None:
                x %= period
            rows.setdefault(t, {}).setdefault(x, []).append((y,u))
        self._times = sorted(rows)
        self._rows = {}
        for t, row in rows.items():
            for column in row.values():
                column.sort()
            self._rows[t] = (sorted(row), row)

        n = len(pos)
        self._adj = [[] for _ in range(n)]
        self._exit = [None]*n
        for e in edges:
            ends = e.detectors
            if len(ends)>2 or any(u<0 or u>=n for u in ends):
                raise ValueError("invalid incidence column")
            if len(ends)==2:
                u,v = ends
                self._adj[u].append((v,e.label))
                self._adj[v].append((u,e.label))
            elif ends:
                u, = ends
                # At a fixed endpoint only the first free edge can win.
                if self._exit[u] is None:
                    self._exit[u] = e.label

        self._mark = [0]*n
        self._path = [0]*n
        self._epoch = 0

    def clear_cache(self):
        self._cache = OrderedDict()
        self.cache_weight = self.cache_hits = self.cache_misses = 0

    def maps(self, low, size, halo):
        """Return {core vertex: (representative, lift, free label or None)}.

        Treat the result as read-only. A cache entry costs one unit per
        returned vertex plus one for the box. Set cache_entries=0 for a
        single pass without reuse.
        """
        if size<=0 or halo<0:
            raise ValueError("nonpositive core or negative halo")
        t,x,y = low
        if self.period:
            x %= self.period
        key = t,x,y,size,halo
        result = self._cache.get(key)
        if result is not None:
            self.cache_hits += 1
            self._cache.move_to_end(key)
            return result
        self.cache_misses += 1
        result = self._compile(*key)
        weight = 1+len(result)
        if weight <= self._capacity:
            while self.cache_weight + weight > self._capacity:
                _, old = self._cache.popitem(last=False)
                self.cache_weight -= 1+len(old)
            self._cache[key] = result
            self.cache_weight += weight
        return result

    def _vertices(self, t, x, y, size):
        p = self.period
        if p:
            x %= p
        if p and size >= p:
            spans = ((0,p),)
        elif p and x+size > p:
            spans = ((x,p),(0,x+size-p))
        else:
            spans = ((x,x+size),)
        upper = y+size
        vertices = []
        times = self._times
        for z in times[bisect_left(times,t):bisect_left(times,t+size)]:
            keys, row = self._rows[z]
            for a,b in spans:
                for col in keys[bisect_left(keys,a):bisect_left(keys,b)]:
                    for v,u in row[col]:
                        if v>=upper:
                            break
                        if v>=y:
                            vertices.append(u)
        return vertices

    def _compile(self, t, x, y, size, halo):
        core = self._vertices(t,x,y,size)
        if not core:
            return {}
        # Stamp only this box. Every older mark is smaller than 'inside',
        # so no per-query clear or allocation proportional to the graph.
        self._epoch += 2
        inside = self._epoch
        mark, path = self._mark, self._path
        if halo:
            border = inside+1
            for v in self._vertices(t-halo,x-halo,y-halo,size+2*halo):
                mark[v] = border
        for v in core:
            mark[v] = inside

        # The first unvisited core ID is already the canonical root of its
        # component. This takes a single BFS even when it crosses the halo.
        adj, exits = self._adj, self._exit
        result = {}
        core.sort()
        for root in core:
            if mark[root]!=inside:
                continue
            path[root] = mark[root] = 0
            queue = [root]
            members = [root] if halo else queue
            first = len(exits)
            free = None
            for u in queue:
                if exits[u] is not None and u<first:
                    first, free = u, path[u] ^ exits[u]
                for v,label in adj[u]:
                    if mark[v]>=inside:
                        if halo and mark[v]==inside:
                            members.append(v)
                        mark[v] = 0
                        path[v] = path[u] ^ label
                        queue.append(v)
            for u in members:
                result[u] = root, path[u], free
        return result
