"""Capture the shared two-ring solver's instrumented RTL search.

Run python -m php.walk_pair_hierarchy to regenerate the archived decoder trace.
Each run ID maps to a list of jobs. Job t identifies the Q sweep. Job at
and each event's first field count clocks from that sweep's SEAL edge.

Each event starts with [clock, tag]. The remaining fields are

    CELL    scale, slot, t, x, y
    ROOT    slot, minimum, value
    TRY     slot, offset, t, x, y, covered, skip
    VIS     second, vertex, parent, path, match
    EXIT    vertex, weight
    END     second, odd, sink, minimum, need, value
    OFFER   mask, better, accepted
    VOTE    retire, erase, t, x, y
    WIN     t, x, y, mask, delta
    REPORT  t, x, y, owned, older

Positions [t,x,y] use the same comparison and doubled spatial coordinates
as the hit archive. Vertices index job.points. Slot masks index job.hits.
Values, paths, weights and deltas contain [packet, bits] pairs. Reports
are attached to the job that won, even if other jobs ran in between.
"""

import json
from collections import deque
from hashlib import sha256
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
ARCHIVE = DOCS / "walk-pair-hierarchy.json"


def recordings():
    for name in ("walk-pair-rtl.json", "walk-pair-variants.json"):
        yield from json.loads((DOCS / name).read_text())["runs"]


def point(packed, bias=0):
    """Decode a packed solver key, removing the t and y proposal bias."""
    return [
        (packed >> 32) - bias,
        2 * (packed >> 16 & 65535),
        2 * ((packed & 65535) - bias),
    ]


def packets(job, value):
    """Never send a 56-bit bus through a JSON number."""
    return [
        [k, m] for i, k in enumerate(job["owners"]) if (m := value >> (14 * i) & 16383)
    ]


def members(mask, ids):
    return [v for i, v in enumerate(ids) if mask >> i & 1]


def path_xor(*paths):
    """Combine labels by packet, independent of the four bus lane assignments."""
    masks = {}
    for path in paths:
        for packet, bits in path:
            masks[packet] = masks.get(packet, 0) ^ bits
    return [[key, value] for key, value in sorted(masks.items()) if value]


def event(job, tag, fields):
    b = job["r"] // 2
    if tag == "CELL":
        scale, slot, key = fields
        return [scale, slot, *point(key)]
    if tag == "TRY":
        slot, offset, key, covered, skip = fields
        return [slot, offset, *point(key, b), covered, skip]
    if tag == "VIS":
        second, dense, pos, parent, path, match = fields
        xyz = point(pos)
        if job["points"].setdefault(dense, xyz) != xyz:
            raise ValueError(("vertex moved within one job", job["t"], dense))
        return [second, dense, parent, packets(job, path), match]
    if tag in ("EXIT", "END", "ROOT"):
        return [*fields[:-1], packets(job, fields[-1])]
    if tag == "OFFER":
        return fields
    if tag == "VOTE":
        retire, erase, key = fields
        return [retire, erase, *(point(key, b) if erase else [0, 0, 0])]
    if tag == "WIN":
        key, mask, value = fields
        return [*point(key, b), mask, packets(job, value)]
    raise ValueError(("unknown search event", tag))


def check_search(job):
    """Check that the probe gives a complete explanation of each retirement.

    A feasible offer can displace an earlier one and still lose on a different
    slot. Keep each slot's best rank until the end of the enumeration.
    """
    n = len(job["hits"])
    live = (1 << n) - 1
    best = [None] * n
    costs = [[] for _ in range(n)]
    value = exit_cost = []
    cells = trials = 0
    seen = set()
    minimum = sink = parity = need = 0
    replay = False
    pending = None
    for clock, tag, *fields in job["events"]:
        where = (job["t"], clock, tag)
        if tag in ("CELL", "TRY", "VOTE", "REPORT") and pending:
            raise ValueError(("unfinished search", where))
        if tag == "CELL":
            scale, slot = fields[:2]
            if (scale, slot) != (1 << (cells // n), cells % n):
                raise ValueError(("unexpected cell order", where))
            cells += 1
            pending = "ROOT"
            need = group = 1 << slot
            value = costs[slot]
        elif tag == "TRY":
            slot, offset, *center, group, skip = fields
            if (slot, offset) != divmod(trials, 64) or not group & (1 << slot):
                raise ValueError(("unexpected candidate order", where))
            if skip != bool(group & ((1 << slot) - 1)):
                raise ValueError(("wrong candidate owner", where))
            trials += 1
            if not skip:
                need = group
                pending = "OFFER"
        elif tag == "VIS":
            second, u, parent, path, match = fields
            if (
                second != replay
                or not pending
                or u in seen
                or not 0 < u <= job["vertices"]
                or match & ~group
            ):
                raise ValueError(("invalid BFS vertex", where))
            if not seen:
                if parent or path:
                    raise ValueError(("invalid BFS root", where))
                if not second:
                    sink = parity = 0
                elif u != minimum:
                    raise ValueError(("second pass started at wrong root", where))
            elif parent not in seen:
                raise ValueError(("missing BFS parent", where))
            seen.add(u)
            if not second:
                need &= ~match
                parity ^= match.bit_count() % 2
            elif (match.bit_count() % 2) ^ (pending == "WIN" and parity and u == sink):
                value = path_xor(value, path)
        elif tag == "EXIT":
            sink, exit_cost = fields
            if sink not in seen:
                raise ValueError(("exit off search tree", where))
        elif tag == "END":
            second, odd, boundary, minimum, remaining, recorded = fields
            if minimum not in seen or (second, odd, boundary, remaining) != (
                replay,
                parity,
                sink,
                need,
            ):
                raise ValueError(("wrong BFS summary", where))
            seen.clear()
            if second and value != path_xor(recorded):
                raise ValueError(("wrong path XOR", where))
            if not second and pending == "WIN" and odd:
                value = path_xor(value, exit_cost)
            replay = not second and pending in ("ROOT", "WIN")
            if pending == "OFFER" and odd and not boundary:
                pending = None
        elif tag == "ROOT":
            if fields[:2] != [slot, minimum] or path_xor(fields[2]) != value:
                raise ValueError(("wrong cell reduction", where))
            costs[slot] = value
        elif tag == "OFFER":
            mask, better, accepted = fields
            rank = (-mask.bit_count(), center, mask)
            improved = 0
            for i in members(mask, range(n)):
                if best[i] is None or rank < best[i]:
                    improved |= 1 << i
                    best[i] = rank
            if mask != group or better != improved or accepted != (improved == mask):
                raise ValueError(("incorrect local rank", where))
        elif tag == "VOTE":
            retire, group, *center = fields
            if retire != live & -live or not retire:
                raise ValueError(("wrong retirement order", where))
            leader = best[retire.bit_length() - 1]
            if leader and all(x == leader for x in members(leader[2], best)):
                if (center, group) != leader[1:]:
                    raise ValueError(("incorrect winning group", where))
                pending = "WIN"
                need = group
                value = path_xor(*members(group, costs))
            elif group:
                raise ValueError(("missing escalation", where))
            live &= ~(retire | group)
        elif tag == "WIN" and (
            fields[:4] != [*center, group] or path_xor(fields[4]) != value
        ):
            raise ValueError(("winner changed after vote", where))
        if tag in ("ROOT", "OFFER", "WIN"):
            if pending != tag or seen or need or replay:
                raise ValueError(("unexpected search result", where))
            pending = None
    if (
        live
        or pending
        or seen
        or cells != n * (job["r"].bit_length() - 1)
        or trials != 64 * n
    ):
        raise ValueError(("incomplete solver job", job["t"], job["r"]))


def decode(row, lines):
    """Join Z observations to H hit IDs and W strobes, including replayed windows."""
    observed = {}
    for line in lines:
        if line.startswith("H "):
            _, _, _, v, pos = line.split()
            observed[int(v, 16)] = point(int(pos, 16))
    ordered = sorted(observed, key=lambda v: (observed[v], v))
    if [observed[v] for v in ordered] != row["hits"]:
        raise ValueError("hits disagree with recording")
    indices = {v: i for i, v in enumerate(ordered)}
    stream = row["rtl"]["stream"]
    clocks = {t: cycles for t, cycles, *_ in stream["sweeps"]}
    forwarded = dict(stream["forwarded"])
    jobs = []
    winners = deque()
    commits, expected = [], []
    last = (-1, 0)
    job = None
    for line in lines:
        if line.startswith("W "):
            _, t, r, key, group, owners, masks = line.split()
            commits.append(
                (int(t), int(r), *[int(x, 16) for x in (key, group, owners, masks)])
            )
        if not line.startswith("Z "):
            continue
        _, tag, *values = line.split()
        t, clock, *fields = map(int, values)
        if (t, clock) <= last or not 0 < clock <= clocks.get(t, 0):
            raise ValueError(("outside Q sweep or out of order", line))
        last = t, clock
        if tag == "JOB":
            r, cut, frontier, stop, vertices, arcs, owners, count, *ids = fields
            hits = [indices[v] for v in ids]
            if (
                len(hits) != count
                or not 1 <= count <= 8
                or any(forwarded.get(h, t + 1) > t for h in hits)
            ):
                raise ValueError(("invalid input slots", line))
            job = {
                "t": t,
                "r": r,
                "at": clock,
                "cut": cut,
                "frontier": frontier,
                "stop": stop,
                "vertices": vertices,
                "arcs": arcs,
                "owners": list(owners.to_bytes(4, "little")),
                "hits": hits,
                "points": {},
                "events": [],
            }
            jobs.append(job)
        elif tag == "REPORT":
            # The window collects every WIN before reporting in FIFO order.
            r, key, owned, older = fields
            if not winners:
                raise ValueError(("report without a winner", line))
            src, proposal, mask, value = winners.popleft()
            if (t, r, key) != (src["t"], src["r"], proposal):
                raise ValueError(("report does not match solver", line))
            times = [row["hits"][h][0] for h in members(mask, src["hits"])]
            if owned != any(
                src["frontier"] <= at < src["stop"] for at in times
            ) or older != any(at < src["frontier"] for at in times):
                raise ValueError(("wrong ownership band", line))
            if owned and not older:
                group = sum(
                    ordered[h] << (28 * i)
                    for i, h in enumerate(src["hits"])
                    if mask >> i & 1
                )
                packet_ids = int.from_bytes(bytes(src["owners"]), "little")
                expected.append((t, r, key, group, packet_ids, value))
            src["events"].append([clock, tag, *point(key, r // 2), owned, older])
        else:
            if job is None or t != job["t"]:
                raise ValueError(("event without job", line))
            if tag == "WIN":
                winners.append((job, *fields))
            job["events"].append([clock, tag, *event(job, tag, fields)])
    if winners or expected != commits:
        raise ValueError("reports do not match W strobes")
    for job in jobs:
        check_search(job)
    return jobs


def capture(row, sensors=None):
    """Verify the archived physical inputs and *all* ordinary outputs before exporting."""
    from .walk_pair_stream import execute, stimulus, validate

    if sensors is None:
        sensors = stimulus(row)
    reference = row["rtl"]["stream"]
    if sha256(sensors.encode()).hexdigest() != reference["sensorSha256"]:
        raise ValueError(("different physical input", row["id"]))
    lines = execute(sensors, "+TRACE_BOXES", shared=True)
    check = validate(row, [line for line in lines if not line.startswith("Z ")])
    if check.pop("pins") != row["rtl"]["pins"] or any(
        reference[k] != v for k, v in check.items()
    ):
        raise ValueError(("instrumentation changed stream", row["id"]))
    return decode(row, lines)


def main():
    from .walk_pair_rtl import save

    archive = {}
    for row in recordings():
        jobs = capture(row)
        print(row["id"], len(jobs), "jobs", flush=True)
        archive[row["id"]] = jobs
    save(ARCHIVE, archive)


if __name__ == "__main__":
    main()
