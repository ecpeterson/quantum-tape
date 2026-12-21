"""Embed the actual factory decoding windows on the physical cylinder.

    python -m php.walk_locality --save docs/walk-locality.json
    python -m php.walk_locality -d 5 --shortcuts 2 3 --p .0001 --p .001 --save docs/walk-routes.json

Vertices stay at their physical check centers (the last readout of a
mixed Y-source parity). A site's local storage has a page per detector
round. Temporal neighbors access those pages at endpoints. The spatial
links are the hardware diagonals. A boundary is a local sink.

One synchronous exchange sends an independent word in both directions
on every non-boundary edge from frozen local state. For a group size g,
a path starts at clock min(t1,t2)//g and takes one clock per hop.
Both ends use the same path in reverse. A lane is one word per *directed*
physical link per clock. Counting coincident routes is sufficient for
static lane assignment with programmable local crossbars. The next
exchange starts after the last arrival. Local processing, memory ports,
wire delays, other traffic and physical timing are excluded.

For a correction chain, toggle every selected edge once. Accumulate
14-bit packet contributions locally, then send XORs up walk_program.wiring,
one hop per clock. Raw sign terms can accumulate at measurement sites on
the same tree. Carry contributions route directly to next-lap check
centers, never to the root. These need only single-bit lanes. The separate
PARK window includes the ideal final syndrome used only for scoring.
"""

import argparse
import itertools
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

from .walk_circuit import checks
from .walk_lap import compile_lap, name
from .walk_noisy import PARK, Machine
from .walk_processor import windows
from .walk_program import SLOTS, wiring
from .walk_readout import _rows
from .walk_syndrome import _plan, _record_order


def templates():
    """Resident jobs with any number of extra T and CHECK wait laps."""
    wait, out = ("WAIT", False, "T"), ("WAIT", False, "CHECK")
    return (
        *windows(),
        (("T", False, ""), wait),
        (wait, wait),
        (wait, ("WAIT", True, "T")),
        (out, out),
        (PARK, None),
    )


def vertex_sites(d, key, following):
    """(x,y,t) in exact decoder input order, including stitched interfaces."""
    w = SLOTS * (2 * d + 2)
    if key == PARK:
        if following is not None:
            raise ValueError("receiver has no successor")
        return [(*q, t) for t in range(d + 1) for q in sorted(checks(d))]
    plan = _plan(d, *key)
    sites = [(*q, t) for t, g in enumerate(plan.rounds) for _, _, q in g.labels]
    if following == PARK:
        if plan.outgoing != tuple(sorted(checks(d))):
            raise ValueError("wrong receiver checks")
        sites.extend((*q, w + t) for t in range(d) for q in plan.outgoing)
    elif following is not None:
        nxt = _plan(d, *following)
        if plan.outgoing != nxt.incoming:
            raise ValueError("window has incompatible cut ports")
        sites.extend((*q, w + t) for t, g in enumerate(nxt.rounds[:d]) for _, _, q in g.labels)
    elif plan.outgoing:
        raise ValueError("only final windows may omit lookahead")
    return sites


@lru_cache(maxsize=100000)
def path(d, start, end):
    """Shortest diagonal route including both endpoints, with x wrap."""
    p = 2 * d + 2
    w = SLOTS * p
    x, y = start
    a, b = end
    n = max(abs((a - x + w // 2) % w - w // 2), abs(b - y))
    result = [start]
    for _ in range(n):
        x = (x + (1 if (a - x) % w <= w // 2 else -1)) % w
        y += 1 if y < b or (y == b and y == 0) else -1
        result.append((x, y))
    if result[-1] != end:
        raise ValueError("incompatible diagonal parity")
    return tuple(result)


@lru_cache(maxsize=64)
def meter_span(d, key):
    """Max distance from each physical report to a detector or carry tap."""
    if key == PARK:
        return 0, 1
    code = compile_lap(d, *key)
    plan = _plan(d, *key)
    moving, fixed, _ = _record_order(code, d, key[1])
    table = {j: (q, t) for (t, q), j in moving.items()}
    p = 2 * d + 2
    table.update({j: ((x + 5 * p, y), SLOTS * p - p + k // 6) for k, (x, y), j in fixed})
    longest = delay = 0
    for t, g in enumerate(plan.rounds):
        dest = [q for _, _, q in g.labels]
        if t == len(plan.rounds) - 1:
            dest.extend(plan.outgoing)
        for q, row in zip(dest, _rows(g), strict=True):
            for j in row:
                orig, time = table[j]
                longest = max(longest, len(path(d, orig, q)) - 1)
                delay = max(delay, t - time)
    return longest, delay


def reduce_labels(d, key, following, selected):
    """Reference local reduction of a correction chain.

    Each selected item is (u, v, fault_ids) as on the compiled graph.
    The owner is the lower detector index or the sole boundary endpoint.
    Return the packed packet XOR and endpoint XORs in next-lap order.
    """
    sites = vertex_sites(d, key, following)
    ports = _plan(d, *key).outgoing if key != PARK else ()
    parent, depth = wiring(d)
    packet, carry = Counter(), Counter()
    for u, v, labels in selected:
        owner = sites[u if v is None else min(u, v)][:2]
        for k in labels:
            if k < 14:
                packet[owner] ^= 1 << k
            else:
                route = path(d, owner, ports[13 - k])
                carry[route[-1]] ^= 1
    for q in sorted(parent, key=depth.get, reverse=True):
        up = parent[q]
        if up is not None:
            packet[up] ^= packet[q]
    return packet[min(depth, key=depth.get)], tuple(carry[q] for q in ports)


class Routes:
    """Count slots of the proposed nearest-neighbor transport schedule."""

    def __init__(self):
        self.active = Counter()
        self.clocks = 0

    def send(self, route, start=0, duplex=False):
        hops = len(route) - 1
        for j, (a, b) in enumerate(itertools.pairwise(route)):
            self.active[start + j, a, b] += 1
            if duplex:
                self.active[start + hops - 1 - j, b, a] += 1
        self.clocks = max(self.clocks, start + hops)

    def summary(self):
        return {"lanes": max(self.active.values(), default=0), "clocks": self.clocks}


def audit(engine, key, following):
    d = engine.d
    w = SLOTS * (2 * d + 2)
    points = vertex_sites(d, key, following)
    sites = [q[:2] for q in points]
    if any(not (0 <= x < w and 0 <= y < 4 * d + 4 and x % 2 == y % 2) for x, y in sites):
        raise ValueError("bad site")
    matcher = engine.make_decoder(key, following)
    if matcher.num_detectors != len(sites):
        raise ValueError("detector numbering mismatch")
    ports = _plan(d, *key).outgoing if key != PARK else ()
    send = {g: Routes() for g in (1, 8, 0)}
    carry = Routes()
    degree = Counter()
    longest = delay = carry_hops = carry_delta = 0
    max_signs = max_carry = edges = ends = 0
    for u, v, e in matcher.edges():
        degree[u] += 1
        if v is None:
            ends += 1
            v = u
        else:
            edges += 1
            degree[v] += 1
            a, b = points[u][2], points[v][2]
            route = path(d, sites[u], sites[v])
            longest = max(longest, len(route) - 1)
            delay = max(delay, abs(b - a))
            for g, scheduler in send.items():
                scheduler.send(route, min(a, b) // g if g else 0, True)
        labels = e["fault_ids"]
        signs = sum(k < 14 for k in labels)
        max_signs = max(max_signs, signs)
        max_carry = max(max_carry, len(labels) - signs)
        for k in labels:
            if k < 14:
                continue
            # walk_faults.augmented numbers these observables in reverse.
            target = ports[13 - k]
            for j in (u, v):
                hops = len(path(d, sites[j], target)) - 1
                carry_hops = max(carry_hops, hops)
                carry_delta = max(carry_delta, abs(w - points[j][2]))
            carry.send(path(d, sites[min(u, v)], target))
    qr, dt = meter_span(d, key)
    return {
        "window": [name(*key), name(*following) if following else None],
        "vertices": len(points),
        "edges": edges,
        "boundary_edges": ends,
        "vertices_per_site": max(Counter(sites).values()),
        "max_degree": max(degree.values()),
        "max_hops": longest,
        "max_rounds": delay,
        "max_packet_bits": max_signs,
        "max_carry_bits": max_carry,
        "carry_hops": carry_hops,
        "carry_rounds": carry_delta,
        "meter_hops": qr,
        "meter_rounds": dt,
        "transport": {str(g) if g else "all": s.summary() for g, s in send.items()},
        "carry_transport": carry.summary(),
    }


def survey(d, p=0.0001, idle=0.00001):
    engine = Machine(d, p, idle, 0)
    rows = []
    for key, following in templates():
        rows.append(audit(engine, key, following))
        engine.decoders.clear()
    _, depth = wiring(d)
    limits = {k: max(row[k] for row in rows) for k, v in rows[0].items() if isinstance(v, int)}
    limits["transport"] = {
        g: {k: max(r["transport"][g][k] for r in rows) for k in ("lanes", "clocks")}
        for g in rows[0]["transport"]
    }
    limits["carry_transport"] = {
        k: max(r["carry_transport"][k] for r in rows) for k in ("lanes", "clocks")
    }
    return {
        "d": d,
        "p": p,
        "idle": idle,
        "root_hops": max(depth.values()),
        "maxima": limits,
        "windows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-d", nargs="+", type=int, default=[3, 5, 7])
    parser.add_argument(
        "--p", type=float, action="append", help="gate error probability (repeatable)"
    )
    parser.add_argument(
        "--shortcuts", nargs="+", type=int, help="offer radii to audit instead of elementary links"
    )
    parser.add_argument("--idle", type=float)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    results = []
    for d in args.d:
        for p in args.p or [0.0001]:
            idle = p / 10 if args.idle is None else args.idle
            jobs = shortcuts(d, args.shortcuts, p, idle) if args.shortcuts else [survey(d, p, idle)]
            for result in jobs:
                results.append(result)
                print(json.dumps({k: v for k, v in result.items() if k != "windows"}), flush=True)
            if args.save:
                args.save.write_text(json.dumps(results, indent=2) + "\n")


def pressure_templates():
    wait = ("WAIT", False, "T")
    before = ("INIT", "CX0", "XC1", "SWAP1", "SWAP2", "SWAP3", "S", "DUMP")
    after = ("CX0", "XC1", "SWAP1", "SWAP2", "SWAP3", "T", "CHECK")
    return (
        *templates(),
        *(((op, False, ""), wait) for op in before),
        *((wait, (op, False, "")) for op in after),
    )


def shortcut_routes(d, sites, arcs, periods=(128, 256, 384, 512)):
    """Static upper bound for firing every *directed* shortcut at once.

    Use one independent word per directed arc, even between vacant cells.
    A schedule of length L launches arc j in compiler order at clock j%L.
    Each hop afterwards consumes a fresh directed lane on a diagonal link.
    These routes are directed, so opposite arcs may use different paths.
    """
    import numpy as np

    p = 2 * d + 2
    w = SLOTS * p
    coords = np.asarray(sites, np.int32)
    x, y, t = coords[arcs[:, 0]].T
    a, b, z = coords[arcs[:, 1]].T
    n = np.maximum(abs((a - x + w // 2) % w - w // 2), abs(b - y))
    longest = int(n.max(initial=0))
    dt = int(abs(t - z).max(initial=0))
    total = int(n.sum())
    # Encode each source site by (y, x//2) and select one of four
    # diagonal outputs. Pack link addresses for all traversals.
    addr = np.empty(total, np.int32)
    tick = np.empty(total, np.int32)
    index = np.empty(total, np.int32)
    words = w * p * 4
    offset = 0
    for hop in range(longest):
        alive = np.flatnonzero(n > hop)
        sel = slice(offset, offset + len(alive))
        u, v = x[alive], y[alive]
        right = (a[alive] - u) % w <= w // 2
        down = (v < b[alive]) | ((v == b[alive]) & (v == 0))
        addr[sel] = 4 * (v * (w // 2) + u // 2) + 2 * right.astype(np.int32) + down
        tick[sel] = hop
        index[sel] = alive
        x[alive] = (u + np.where(right, 1, -1)) % w
        y[alive] = v + np.where(down, 1, -1)
        offset += len(alive)
    if not (np.array_equal(x, a) and np.array_equal(y, b) and offset == total):
        raise ValueError("shortcut routing failed")

    def measure(launch):
        clocks = int((launch + n).max(initial=0))
        lane_count = np.bincount((launch[index] + tick) * words + addr)
        return {"lanes": int(lane_count.max(initial=0)), "clocks": clocks}

    phase = np.arange(len(arcs), dtype=np.int32)
    schedules = {"all": measure(phase * 0), "slice": measure(np.minimum(t, z))}
    for period in periods:
        schedules[str(period)] = measure(phase % period)
    return {"max_hops": longest, "max_rounds": dt, "total_word_hops": total, "transport": schedules}


def carry_trees(d, sites, ports, decoder, arcs):
    """Send endpoint contributions by spatial XOR trees at the cut.

    Each singleton emits its termination label or the lower-ID endpoint of
    a pair emits the shortcut label. For each destination q, paths merge
    after their first common site. Every node can XOR all terms at once.
    Clock -1 delivers into q, clock -2 delivers into a neighbor, etc.
    """
    import numpy as np

    w = SLOTS * (2 * d + 2)
    tags = decoder.labels()
    carries = np.array([k >> 14 != 0 for k in tags])
    src, dst, _, _, mask = arcs.T
    active = (src < dst) & carries[mask]
    terms = zip(src[active].tolist(), mask[active].tolist())
    links = set()
    longest = offset = 0

    def marked():
        yield from terms
        yield from enumerate(decoder.terminations())

    for u, j in marked():
        bits = tags[j] >> 14
        while bits:
            bit = bits & -bits
            bits -= bit
            q = ports[-bit.bit_length()]
            route = path(d, sites[u][:2], q)
            offset = max(offset, abs(w - sites[u][2]))
            longest = max(longest, len(route) - 1)
            for k, (a, b) in enumerate(itertools.pairwise(route)):
                links.add((1 - len(route) + k, a, b, q))
    load = Counter((t, a, b) for t, a, b, _ in links)
    return {
        "carry_hops": longest,
        "carry_rounds": offset,
        "carry_bit_lanes": max(load.values(), default=0),
    }


def shortcuts(d, radii=(2, 3), p=0.0001, idle=0.00001):
    from .walk_offers import Offers

    engine = Machine(d, p, idle, 0)
    rows = {r: [] for r in radii}
    for key, following in pressure_templates():
        g = engine.make_decoder(key, following)
        sites = vertex_sites(d, key, following)
        if len(sites) != g.num_detectors:
            raise ValueError("graph did not match detector locations")
        for r in radii:
            decoder = Offers(g, radius=r)
            arcs = decoder.arcs()
            row = shortcut_routes(d, sites, arcs[:, :2])
            ports = _plan(d, *key).outgoing if key != PARK else ()
            row.update(carry_trees(d, sites, ports, decoder, arcs))
            row["vertices"] = len(sites)
            row.update(
                window=[name(*key), name(*following) if following else None],
                depth=decoder.depth,
                fan=decoder.fan,
                links=decoder.links,
                gain=decoder.gain,
            )
            rows[r].append(row)
            del decoder, arcs
        engine.decoders.clear()
    return [shortcut_summary(d, r, p, idle, rows[r]) for r in radii]


def shortcut_summary(d, r, p, idle, rows):
    limits = {k: max(row[k] for row in rows) for k, v in rows[0].items() if isinstance(v, int)}
    limits["transport"] = {
        g: {k: max(row["transport"][g][k] for row in rows) for k in ("lanes", "clocks")}
        for g in rows[0]["transport"]
    }
    estimate = {period: service(d, limits, period) for period in limits["transport"]}
    return {
        "d": d,
        "p": p,
        "idle": idle,
        "radius": r,
        "maxima": limits,
        "service": estimate,
        "windows": rows,
    }


def service(d, limits, period="128", ticks_per_round=100, local_ticks=8):
    """Illustrative timing for 8 updates, 3 votes and optional pair refinements.

    All detector vertices in one window are replicated, with all their
    traffic reserved, including unoccupied sites. One 12-bit word per
    directed lane. Invalid offers use the reserved all-ones value. Scan
    candidate occupancies in parallel, one rank per tick per vertex.
    Budget local_ticks per exchange plus one final local reduction and
    simultaneous 14-bit packet and 1-bit carry trees. This assumes
    sufficient memory ports and programmable crossbars at each site.

    An exchange sends one word per directed candidate. Start with occupancy
    then the accepted initial gain or invalid. Send 8 updated offers, then
    three vote/done pairs. For refinement, first share the eight live peers
    (ID and gain with zero gain padding) once. Alternatively, with replicated
    lookup tables for the neighboring rows, send just eight row ranks plus
    implicit zero padding. Each refinement costs five further exchanges.
    Broadcast mate slot, share best proposal with mate (two words, holding
    the 13-bit positive delta, peer slot and prospective mate's new slot),
    exchange votes, then send commit to the old mate.
    """
    route = limits["transport"][period]
    if limits["gain"] >= 4095:
        raise ValueError("no spare invalid code")
    word_ticks = route["clocks"] + local_ticks
    fixed = limits["fan"] + local_ticks + max(max(wiring(d)[1].values()), limits["carry_hops"])
    explicit = (
        8 * ((limits["vertices"] - 1).bit_length() + limits["gain"].bit_length()) + 11
    ) // 12
    ranks = (8 * limits["fan"].bit_length() + 11) // 12

    def job(n):
        cost = fixed + n * word_ticks
        return {
            "exchanges": n,
            "ticks": cost,
            "rounds": (cost + ticks_per_round - 1) // ticks_per_round,
        }

    return {
        "ticks_per_round": ticks_per_round,
        "local_ticks": local_ticks,
        "wires_per_direction": max(12 * route["lanes"], 14 + limits["carry_bit_lanes"]),
        "ticks_per_exchange": word_ticks,
        "fixed_ticks": fixed,
        "plain": job(16),
        "two_refinements_ids": job(16 + explicit + 2 * 5),
        "two_refinements_ranks": job(16 + ranks + 2 * 5),
    }


if __name__ == "__main__":
    main()
