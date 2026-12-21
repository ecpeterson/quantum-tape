"""First-round proposals from intact physical fault signatures.

A mechanism is a nonempty detector set and its signed packet label. The
hardware only has to read the page at the latest hit of each mechanism.
Pages depend on circuit geometry and channel support, never the shot.
"""
from array import array
from bisect import bisect_right
from collections import Counter
from functools import lru_cache
from itertools import pairwise
from struct import Struct

import stim

from .walk_incidence import _location_key
from .walk_port_rank import JOINS, layout
from .walk_stream_inputs import _circuit


def _physical_key(loc):
    # A single two-qubit channel can offer distinct Pauli components
    # on exactly the same physical wires. Break those ties physically.
    return _location_key(loc), tuple(str(t.gate_target) for t in loc.flipped_pauli_product)


def _ordered(c):
    """Use physical explanations only when detector tuples coincide."""
    dem = c.detector_error_model(decompose_errors=False)
    ids = list(range(c.num_detectors))
    rows = []
    for op in dem:
        if op.type != "error":
            continue
        hits, label = [], 0
        for t in op.targets_copy():
            if t.is_relative_detector_id():
                hits.append(ids[t.val])
            elif t.is_logical_observable_id():
                label |= 1 << t.val
            else:
                raise ValueError("unexpected decomposed error")
        if hits:
            rows.append((tuple(sorted(hits)), label))
    del dem
    rows.sort(key=lambda r: r[0])
    ambiguous = set()
    for a, b in pairwise(rows):
        if a[0] == b[0]:
            ambiguous.update((a, b))
    if not ambiguous:
        return rows
    query = stim.DetectorErrorModel()
    for hits, label in ambiguous:
        query.append("error", 0.001,
                     [stim.target_relative_detector_id(v) for v in hits] +
                     [stim.target_logical_observable_id(k) for k in range(14) if label >> k & 1])
    keys = {}
    for explanation in c.explain_detector_error_model_errors(dem_filter=query):
        terms = [t.dem_target for t in explanation.dem_error_terms]
        hits = tuple(sorted(t.val for t in terms if t.is_relative_detector_id()))
        mask = sum(1 << t.val for t in terms if t.is_logical_observable_id())
        keys[hits, mask] = min(map(_physical_key, explanation.circuit_error_locations))
    if keys.keys() != ambiguous or len(set(keys.values())) != len(keys):
        raise ValueError("missing or ambiguous physical channel identity")
    rows.sort(key=lambda r: (r[0], keys.get(r, ())))
    return rows


def mechanisms(d, name):
    """Sorted (tuple of detector IDs, 14-bit local sign) for each possibility."""
    return _ordered(_circuit(d, name, 0.001))


class Book:
    """Compact local page index. Store only backward ID offsets and signs."""
    entry = Struct("<4H")

    def __init__(self, size, records):
        groups = [[] for _ in range(size)]
        for hits, mask in records:
            if len(hits) > 4 or mask >> 14 or hits[-1]-hits[0] > 65535:
                raise ValueError("mechanism too large for packed pages")
            groups[hits[-1]].append((hits, mask))
        self.offsets = array("I", [0])
        self.data = bytearray()
        for v, group in enumerate(groups):
            group.sort(key=lambda p: (-len(p[0]), p[0]))
            for hits, mask in group:
                diffs = [v-u for u in hits[:-1]]
                self.data.extend(self.entry.pack(*diffs, *([0]*(3-len(diffs))), mask))
            self.offsets.append(len(self.data))

    def __len__(self):
        return len(self.offsets)-1

    def __getitem__(self, v):
        if not 0 <= v < len(self):
            raise IndexError(v)
        data = memoryview(self.data)[self.offsets[v]:self.offsets[v+1]]
        return [(tuple(v-d for d in (a,b,c) if d)+(v,), mask)
                for a, b, c, mask in self.entry.iter_unpack(data)]


@lru_cache(maxsize=12)
def book(d, name):
    """Shared read-only page table for one complete local slab."""
    c = _circuit(d, name, 0.001)
    return Book(c.num_detectors, _ordered(c))


class Pages:
    """Stitched lookup by global detector, retaining both sides of a cut.

    Values are (global detector tuple, unfolded packet mask). A stable
    sort preserves earlier slab ownership and then the local physical
    tie rule when the global hit tuples coincide.
    """

    def __init__(self, d, slabs):
        self.d = d
        self.bases, self.names, self.ends = [], [], []
        base = 0
        for slab in slabs:
            self.bases.append(base)
            self.names.append(slab.name)
            self.ends.append(base + len(slab.pos))
            base = self.ends[-1] - slab.outgoing

    def __len__(self):
        return self.ends[-1] if self.ends else 0

    def __getitem__(self, v):
        if not 0 <= v < len(self):
            raise IndexError(v)
        records = []
        for i in range(bisect_right(self.ends, v), bisect_right(self.bases, v)):
            base = self.bases[i]
            for hits, label in book(self.d, self.names[i])[v-base]:
                records.append((tuple(base+u for u in hits), label << (14*i)))
        records.sort(key=lambda p: (-len(p[0]), p[0]))
        return records


def pages(d, slabs):
    """Build a lazy global page lookup from an iterable of local slabs."""
    return Pages(d, slabs)


def select(hits, pages, *, isolate=None, period=56):
    """Return (packet delta, remaining IDs, winning hit tuples).

    Every valid proposal competes, including ones losing on some other
    detector. Select a proposal only if every one of its hits votes for it.
    With isolate=positions, a singleton additionally needs an empty
    two-bin neighborhood in the original syndrome.
    """
    live = set(hits)
    best = {}
    proposals = []
    for v in sorted(live):
        for i, (group, label) in enumerate(pages[v]):
            if all(u in live for u in group):
                rank = -len(group), v, i
                proposals.append((rank, group, label))
                for u in group:
                    if u not in best or rank < best[u]:
                        best[u] = rank
    wins = []
    word = 0
    marked=set()
    if isolate is not None:
        from collections import deque
        window=deque()
        for v in sorted(live,key=isolate.__getitem__):
            t,x,y=isolate[v]
            while window and isolate[window[0]][0]<t-2:
                window.popleft()
            for u in window:
                _,xx,yy=isolate[u]
                if abs(y-yy)<=2 and min(abs(x-xx),period-abs(x-xx))<=2:
                    marked.update((u,v))
            window.append(v)
    for rank, group, label in proposals:
        if len(group)==1 and group[0] in marked:
            continue
        if all(best[u] == rank for u in group):
            word ^= label
            wins.append(group)
            live.difference_update(group)
    return word, tuple(sorted(live)), wins


def inventory(d=7):
    """Size a direct table and two dictionaries for all legal accept paths.

    All IDs are relative to a page's anchor. Store each interior page
    once per template and each joint page once per legal adjacent pair.
    At a joint page a high label bit marks the older sign packet. This
    is logical payload size, excluding FPGA memory granularity, control
    and the geometry required by subsequent scales.
    """
    unique = set()
    addresses = records = largest = longest = max_back = 0
    profiles, joins = {}, {}
    interfaces = {}

    def include(blob):
        nonlocal addresses, records
        unique.add(bytes(blob))
        addresses += 1
        records += len(blob)//Book.entry.size

    for name in JOINS:
        incoming, outgoing, rows = layout(d, name)
        if name == "PARK":
            rows.append(incoming)  # terminal scoring port is not stitched
        ts = [t for t, row in enumerate([*rows, outgoing]) for _ in row]
        table = book(d, name)
        if len(table) != len(ts):
            raise ValueError("wrong channel table length")
        lo, hi = len(incoming), len(table)-len(outgoing)
        degrees = [0]*len(table)
        spans, sizes = Counter(), Counter()
        fan = 0
        for v in range(len(table)):
            a, b = table.offsets[v:v+2]
            blob = table.data[a:b]
            if lo <= v < hi:
                include(blob)
            fan = max(fan, len(blob)//Book.entry.size)
            for x, y, z, label in Book.entry.iter_unpack(blob):
                sizes[1+bool(x)+bool(y)+bool(z)] += 1
                spans[ts[v]-ts[v-x]] += 1
                degrees[v] += 1
                max_back = max(max_back, x)
                for delta in (x, y, z):
                    if delta:
                        degrees[v-delta] += 1
        interfaces[name] = incoming, outgoing, degrees[:lo], degrees[hi:]
        largest = max(largest, fan)
        longest = max(longest, max(spans))
        profiles[name] = dict(vertices=len(table), mechanisms=sum(sizes.values()),
                              arity=dict(sorted(sizes.items())), span=dict(sorted(spans.items())),
                              max_degree=max(degrees), max_page=fan)

    for before, afters in JOINS.items():
        for after in afters:
            _, outgoing, _, tail = interfaces[before]
            incoming, _, head, _ = interfaces[after]
            if outgoing != incoming:
                raise ValueError("incompatible channel port")
            old, new = book(d, before), book(d, after)
            offset = len(old)-len(tail)
            fan = 0
            for v in range(len(tail)):
                group = [(hits, mask | (1 << 14)) for hits, mask in old[offset+v]]
                group.extend((tuple(u+offset for u in hits), mask) for hits, mask in new[v])
                group.sort(key=lambda p: (-len(p[0]), p[0]))
                merged = bytearray()
                for hits, label in group:
                    diffs = [offset+v-u for u in hits[:-1]]
                    merged.extend(Book.entry.pack(*diffs, *([0]*(3-len(diffs))), label))
                include(merged)
                fan = max(fan, len(group))
            joins[f"{before} -> {after}"] = dict(max_page=fan,
                max_degree=max(a+b for a, b in zip(tail, head, strict=True)))
            largest = max(largest, fan)

    words = {w for blob in unique for w in Book.entry.iter_unpack(blob)}
    distinct_records = sum(len(v)//Book.entry.size for v in unique)
    # Zero offsets are padding. Page length, stored explicitly, permits
    # a genuine singleton with zero sign even though all its bits are zero.
    w = 3*max_back.bit_length()+15
    page_index = addresses*(len(unique)-1).bit_length()
    directory = len(unique)*(distinct_records.bit_length()+largest.bit_length())
    return dict(d=d, templates=profiles, joins=joins, span=longest, max_back=max_back,
                max_page=largest, page_addresses=addresses, records=records, record_bits=w,
                distinct_pages=len(unique), distinct_records=distinct_records, words=len(words),
                fixed_page_bits=addresses*largest*(w+1),
                page_dictionary_bits=page_index+directory+distinct_records*w,
                two_dictionary_bits=page_index+directory+
                    distinct_records*(len(words)-1).bit_length()+len(words)*w)
