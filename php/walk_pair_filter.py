"""Local physical explanations on the original joined syndrome.

Coordinates use raw lab bins. One physical mechanism spans at most two
bins in each direction. Two with a cancelled detector span at most four.
"""

from collections import deque

import numpy as np


def neighborhood(hits, pos, period, radius):
    near = {v: {v} for v in hits}
    window = deque()
    for v in sorted(near, key=pos.__getitem__):
        t, x, y = pos[v]
        while window and window[0][0] < t - radius:
            window.popleft()
        for _, xx, yy, u in window:
            dx = abs(x - xx)
            if abs(y - yy) <= radius and min(dx, period - dx) <= radius:
                near[v].add(u)
                near[u].add(v)
        window.append((t, x, y, v))
    return near


def isolated(hits, pages, pos, period):
    """Replace only first-level winners isolated from every other core vote."""
    near = neighborhood(hits, pos, period, 3)
    word, wins, left = 0, [], set(near)
    for v in sorted(near):
        group = near[v]
        if v not in left or len(group) > 4 or any(near[u] != group for u in group):
            continue
        for ids, mask in pages[v]:
            if len(ids) == len(group) and group.issuperset(ids):
                wins.append(ids)
                word ^= mask
                left.difference_update(group)
                break
    return word, tuple(sorted(left)), wins


def _index(book):
    """Invert the local physical dictionary. Postings point to original rows."""
    if not hasattr(book, "postings"):
        raw = np.frombuffer(book.data, dtype="<u2").reshape(-1, 4)
        count = np.diff(np.asarray(book.offsets)) // book.entry.size
        anchors = np.repeat(np.arange(len(count), dtype=np.int32), count)
        g = anchors[:, None] - raw[:, :3]
        k, j = np.nonzero(raw[:, :3])
        vertices = np.concatenate((anchors, g[k, j]))
        indices = np.concatenate((np.arange(len(raw), dtype=np.int32), k.astype(np.int32)))
        offsets = np.empty(len(count) + 1, dtype=np.int32)
        offsets[0] = 0
        np.bincount(vertices, minlength=len(count)).cumsum(out=offsets[1:])
        # Physical page order breaks ties, independently of the mask.
        postings = indices[vertices.argsort(kind="stable")]
        # The latest and earlier endpoints were input separately.
        for i in range(len(count)):
            postings[offsets[i] : offsets[i + 1]].sort()
        book.postings = anchors, offsets, postings, {}
    return book.postings


def incident(tape, vertex, through=None):
    """All complete physical mechanisms containing a chosen detector."""
    for b, i in (vertex, tape.next[vertex]) if vertex in tape.next else (vertex,):
        piece = tape.blocks[b].piece
        book = piece.pages
        anchors, offsets, postings, _ = _index(book)
        for row in postings[offsets[i] : offsets[i + 1]]:
            end = int(anchors[row])
            if through is not None and tape.blocks[b].start + piece.pos[end][0] > through:
                continue
            *diffs, mask = book.entry.unpack_from(book.data, int(row) * book.entry.size)
            ids = [tape.address(b, end - n) for n in diffs if n]
            ids.append(tape.address(b, end))
            yield frozenset(ids), mask << (14 * b)


def explain(tape, group, through=None):
    """Find a physical explanation of weight at most two, or return None.

    An observed pivot belongs to exactly one of two proposed patterns.
    That fixes the complementary pattern, including any hidden hits.
    """
    pivot = min(group)
    first = list(incident(tape, pivot, through))
    for a, label in first:
        if a == group:
            return ((a, label),)
    lookup = {}
    for a, label in first:
        other = group ^ a
        if len(other) > 4:
            continue
        v = min(other)
        if v not in lookup:
            table = lookup[v] = {}
            for ids, word in incident(tape, v, through):
                table.setdefault(ids, word)
        if other in lookup[v]:
            return ((a, label), (other, lookup[v][other]))
    return None


def _possible(tape, v):
    """Include silent-by-cancellation neighbors even if they did not fire."""
    out = {v}
    for b, i in (v, tape.next[v]) if v in tape.next else (v,):
        book = tape.blocks[b].piece.pages
        anchors, offsets, postings, cache = _index(book)
        if i not in cache:
            rows = postings[offsets[i] : offsets[i + 1]]
            raw = np.frombuffer(book.data, dtype="<u2").reshape(-1, 4)
            ends = anchors[rows]
            cache[i] = tuple(
                np.unique(np.column_stack((ends, ends[:, None] - raw[rows, :3]))).tolist()
            )
        out.update(tape.address(b, k) for k in cache[i])
    return out


def links(tape, hits, pos):
    # Each mechanism has diameter <=2. Compare nearby pairs only. A
    # shared possible detector (including a hit itself) witnesses a link.
    near = neighborhood(hits, pos, tape.width, 4)
    possible = {v: _possible(tape, v) for v in hits if len(near[v]) > 1}
    for v in possible:
        for u in tuple(near[v]):
            if u > v and possible[v].isdisjoint(possible[u]):
                near[v].remove(u)
                near[u].remove(v)
    return near


def _bounded(seed, near, pos, period):
    """Explore at most eight hits. Stop on the first size or diameter violation."""
    group = [seed]
    for u in group:
        for v in near[u]:
            if v in group:
                continue
            if len(group) == 8:
                return None
            t, x, y = pos[v]
            for w in group:
                r, a, b = pos[w]
                dx = abs(a - x)
                if max(abs(t - r), abs(y - b), min(dx, period - dx)) > 8:
                    return None
            group.append(v)
    return frozenset(group)


def paired(tape, hits, pos, provisional, through=None, *, defer=False):
    """Test bounded components for complete physical covers before committing.

    Reuse a complete one- or two-pattern provisional solution when available.
    Otherwise search with cancellations. Oversize and uncovered regions either
    retain the original votes or are passed untouched to the hierarchy.
    """
    word, remaining, wins = provisional
    near = links(tape, hits, pos)
    owner = {v: k for k, g in enumerate(wins) for v in g}
    seen = set()
    proposals = []
    keep = set() if defer else set(range(len(wins)))
    for seed in sorted(hits):
        if seed in seen:
            continue
        group = _bounded(seed, near, pos, tape.width)
        if group is None:
            continue
        seen.update(group)
        old = {owner[v] for v in group if v in owner}
        if len(old) <= 2 and all(v in owner for v in group):
            keep.update(old)
            continue
        cover = explain(tape, group, through)
        if cover is not None:
            keep.difference_update(old)
            proposals.append((tuple(sorted(group)), cover))
    chosen = [(wins[i], None) for i in sorted(keep)]
    chosen.extend(proposals)
    left = set(hits)
    correction = word
    for i, g in enumerate(wins):
        if i not in keep:
            correction ^= next(m for g0, m in tape.pages(g[-1]) if g0 == g)
    for group, cover in chosen:
        left.difference_update(group)
        if cover is not None:
            for _, m in cover:
                correction ^= m
    return correction, tuple(sorted(left)), chosen
