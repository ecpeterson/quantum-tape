"""Offline fine-to-upper chain audit for the spaced walking experiment.

Run with python -m php.walk_lake_lift. After paying the raw detector
potentials, represent a relative boundary by its live vertices and XOR
of absorbing face taps. A fine vertex maps to the same upper vertex at
the same clock tick, or to the upper wall tap if already closed. The
undirected paths below are error-chain witnesses, never online requests.
"""

import json
from collections import Counter

from .walk_program import SLOTS


def _xy(geom, q):
    """Unfold the two axes of the charge sheet, not the laboratory wires."""
    i, s, u, v = q
    row, col = divmod(geom.life[i].slot, SLOTS)
    if s:
        row, col = col, row
    return col * geom.d + u, row * ((geom.d + 1) // 2) + v


def _cross(plane, q, h, dx, dy):
    """A same-time path inside the endpoint box. Both ends are live."""
    if q == h:
        return True
    if not (dx and dy):
        return (dx or dy) and plane.neighbor(q, dx, dy) == h
    for x, y in ((dx, 0), (0, dy)):
        mid = plane.neighbor(q, x, y)
        if mid is not None and plane.neighbor(mid, dx - x, dy - y) == h:
            return True
    return False


def _face(upper, t, q, tap, limit, lag=0):
    """Route to a free lip or adjacent closed temporal site at the same q.

    Return the route, number of primitives, and largest absolute time
    offset from the earlier input endpoint (t - lag). The last step to
    a closed time slice is itself a singleton primitive.
    """
    mask = upper[t].wall(q)
    if mask is not None:
        if mask != tap:
            raise ValueError(("unequal closed labels", t, q, mask, tap))
        return "vanish", 0, 0
    i, s, u, _ = q
    for delta in (-1, 1):
        stop = 1 if delta == -1 else limit + 1
        for offset in range(stop + 1):
            k = t + delta * offset
            if not 0 <= k < len(upper):
                break
            plane = upper[k]
            mask = plane.wall(q)
            span = max(lag, abs(lag + delta * offset))
            if mask is not None:
                if mask == tap:
                    return "temporal", offset, span
                break
            if u in (1, plane.w):
                side = -1 if u == 1 else 1
                if (
                    plane.neighbor(q, side, 0) is None
                    and plane.geom.lip(i, s, side, plane.t) == tap
                ):
                    return "lip", offset + 1, span
    raise ValueError(("missing local tap", t, q, tap))


def _pair(upper, t, q, u, h, limit):
    """Use a single connected path when both images remain live."""
    geom = upper[t].geom
    x, y = _xy(geom, q)
    r, s = _xy(geom, h)
    dx, dy = r - x, s - y
    if q[1] != h[1] or not (0 <= u - t <= 1 and max(abs(dx), abs(dy)) <= 1):
        raise ValueError(("nonlocal pair", t, q, u, h))
    a, b = upper[t].wall(q), upper[u].wall(h)
    if a is not None:
        return _face(upper, u, h, a, limit, u - t)
    if b is not None:
        return _face(upper, t, q, b, limit)
    length = u - t + abs(dx) + abs(dy)
    if u != t and upper[t].wall(h) is None and _cross(upper[t], q, h, dx, dy):
        return "direct", length, u - t
    # Both wait legs must remain open up to the chosen crossing time.
    for k in range(u, min(len(upper), u + limit + 1)):
        p = upper[k]
        if p.wall(q) is not None or p.wall(h) is not None:
            break
        if _cross(p, q, h, dx, dy):
            return ("direct" if k == u else "detour"), length + 2 * (k - u), k - t
    raise ValueError(("missing local path", t, q, u, h))


def _summary(counts):
    routes = Counter()
    for (kind, _, _), n in counts.items():
        routes[kind] += n
    return {
        "edges": routes.total(),
        "routes": routes,
        "max_length": max((n for _, n, _ in counts), default=0),
        "max_time": max((dt for _, _, dt in counts), default=0),
    }


def intact(g, geom, physical):
    """Check signs and support jointly across sectors before decomposition.

    Distances here use the common comoving detector coordinates, before
    either sector transposes or compresses its sheet. Count distinct DEM
    terms, not independent random variables.
    """
    from .walk_lake_faults import _single_faults

    counts = Counter()
    span = [0, 0, 0]
    for hits, mask in _single_faults(physical):
        parts = ([], [])
        for v in hits:
            parts[geom.site[v][1]].append(v)
        n = tuple(map(len, parts))
        counts[f"{n[0]}Z {n[1]}X"] += 1
        for vs in parts:
            if len(vs) == 1:
                mask ^= g.bound[vs[0]]
            elif len(vs) == 2:
                mask ^= g.near[vs[0]][vs[1]]
            elif vs:
                raise ValueError("more than two hits in a sector")
        if mask:
            raise ValueError("intact fault sign mismatch")
        for i, coords in enumerate(zip(*(g.pos[v] for v in hits), strict=True)):
            span[i] = max(span[i], max(coords) - min(coords))
    return {"terms": counts.total(), "sectors": counts, "max_span_txy": span}


def lift(g, schedule):
    """Certify each projected edge and a superset of all fine operations.

    Assumes motion along open links with same-site promotion at expiry.
    No charge can outlive the last hit plus the fine timeout. Include
    the wait (or absorption) entering that final tick. A promotion itself
    needs no path, since the vertex map is exactly the receiver's input.
    """
    geom = schedule.geom
    if schedule.latency or schedule.drift_periods[0] or len(schedule.timers) < 2:
        raise ValueError("need unfiltered, drift-free input and an upper slice")
    if g.ambiguous or any(g.silent):
        raise ValueError("ambiguous or silent signed circuit fault")
    if len(g.near) != len(geom.site) or len(g.pos) != len(geom.site):
        raise ValueError("detector count mismatch")
    limit = schedule.timers[0]
    last = geom.times - 1 + limit
    if len(schedule.planes) <= last + limit + 1:
        raise ValueError("missing upper drain interval")
    fine = [row[0] for row in schedule.planes]
    upper = [row[1] for row in schedule.planes]
    raw, ends, spatial, temporal, absorbed = (Counter() for _ in range(5))
    for v, q in enumerate(geom.site):
        t, x, y = g.pos[v]
        if q[1]:
            x, y = y, x
        if (
            not 0 <= t < geom.times
            or geom.time[v] != t
            or fine[t].wall(q) is not None
            or q[1] != (x + y) % 2
            or _xy(geom, q) != (x - x // (geom.d + 1), y // 2)
        ):
            raise ValueError(("invalid raw hit", v))
        for w, m in g.near[v].items():
            if (
                not 0 <= w < len(g.near)
                or w == v
                or g.near[w].get(v) != m
                or geom.phi[v] ^ geom.phi[w] != m
            ):
                raise ValueError(("invalid signed edge", v, w))
            if w > v:
                raw[_pair(upper, t, q, geom.time[w], geom.site[w], limit)] += 1
        if v in g.bound:
            ends[_face(upper, t, q, g.bound[v] ^ geom.phi[v], limit)] += 1
    if ends.total() != len(g.bound) or raw.total() + ends.total() != len(g.arcs):
        raise ValueError("missing circuit edge")

    for t in range(last):
        p = fine[t]
        for i in range(len(geom.life)):
            for a in (0, 1):
                for x in range(1, p.w + 2):
                    for y in range(p.h):
                        q = i, a, x, y
                        if p.wall(q) is not None:
                            continue
                        # Check both orientations, then count each link once.
                        for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1)):
                            h = p.neighbor(q, dx, dy)
                            if h is None:
                                continue
                            if p.neighbor(h, -dx, -dy) != q:
                                raise ValueError(("asymmetric link", t, q, h))
                            if dx + dy == 1:
                                spatial[_pair(upper, t, q, t, h, limit)] += 1
                        w = fine[t + 1].wall(q)
                        if w is None:
                            temporal[_pair(upper, t, q, t + 1, q, limit)] += 1
                        else:
                            absorbed[_face(upper, t, q, w, limit)] += 1
    groups = {
        "raw_pair": raw,
        "raw_single": ends,
        "motion": spatial,
        "wait": temporal,
        "absorption": absorbed,
    }
    result = {name: _summary(group) for name, group in groups.items()}
    return {
        "distance": geom.d,
        "max_length": max(r["max_length"] for r in result.values()),
        "max_time": max(r["max_time"] for r in result.values()),
        **result,
    }


def run(d, pad=0):
    from .walk_lake_overlap import compile_schedule, guarded_schedule
    from .walk_lake_spaced import circuit

    g, o = compile_schedule(d, pad=pad)
    return {
        "pad": pad,
        **lift(g, guarded_schedule(o.geom)),
        "intact": intact(g, o.geom, circuit(d, pad=pad)),
    }


if __name__ == "__main__":
    cases = [run(d) for d in (7, 9, 11, 13)]
    cases.append(run(7, pad=9))
    print(json.dumps({"cases": cases}, indent=2))
