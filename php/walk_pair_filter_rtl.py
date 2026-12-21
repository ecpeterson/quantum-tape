"""Sparse ROM bridge for the stitched physical filter.

Only the available hit prefix and circuit geometry are sent to Icarus.
The front end performs an address lookup for each physical anchor and
provides a predecessor hint for its other detectors. The RTL compares full
IDs, arbitrates conflicting votes, explores bounded components and chooses
all covers. Inverse pages are requested by vertex as needed, including
vertices absent from the measured syndrome.
"""

from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .walk_pair_filter import _possible, incident, neighborhood
from .walk_pair_graph import Lookup


ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "pair" / "rtl"
POLICIES = {"guard": 0, "pairs": 1, "defer": 2}


@dataclass
class FilterResult:
    word: int
    remaining: tuple
    wins: list
    masks: dict
    overrides: dict
    stats: dict


@lru_cache(maxsize=4)
def _compile(cap, depth):
    BUILD.mkdir(parents=True, exist_ok=True)
    src = ROOT / "rtl" / "walk_pair_filter.sv"
    tb = ROOT / "tests" / "walk_pair_filter_tb.sv"
    h = sha256(src.read_bytes() + tb.read_bytes()).hexdigest()[:12]
    path = BUILD / f"filter-{h}-{cap}-{depth}.vvp"
    if not path.exists():
        with TemporaryDirectory(dir=BUILD) as tmp:
            out = Path(tmp) / path.name
            subprocess.run(
                [
                    "iverilog",
                    "-g2012",
                    "-s",
                    "walk_pair_filter_tb",
                    f"-Pwalk_pair_filter_tb.CAP={cap}",
                    f"-Pwalk_pair_filter_tb.DEPTH={depth}",
                    "-o",
                    str(out),
                    str(src),
                    str(tb),
                ],
                check=True,
            )
            out.replace(path)
    return path


def _id(v):
    b, i = v
    if not (0 <= b < 256 and 0 <= i < (1 << 20) - 1):
        raise ValueError("filter address outside the 8+20 bit book")
    return (b << 20) + i + 1


def _vertex(addr):
    return addr >> 20, (addr & 0xFFFFF) - 1


def _compact(mask):
    if not mask:
        return 0
    part = (mask.bit_length() - 1) // 14
    if part >= 256 or mask & ((1 << (part * 14)) - 1):
        raise ValueError("invalid one-slot physical label")
    return (part << 14) | (mask >> (part * 14))


def _unpack(row):
    packet = row >> 112
    mask = (packet & 16383) << (14 * (packet >> 14))
    ids = ((row >> (28 * i)) & 0xFFFFFFF for i in range(4))
    return frozenset(_vertex(v) for v in ids if v), mask


def _inverse(tape, address, through):
    # No pruning by observed syndrome: reply with the entire incident
    # page for the canonical vertex in the exact physical tie order.
    words = []
    for group, mask in incident(tape, _vertex(address), through):
        value = _compact(mask) << 112
        for k, u in enumerate(sorted(group)):
            value |= _id(u) << (28 * k)
        words.append(f"{value:x}\n")
    return str(len(words)) + "\n" + "".join(words), len(words)


def _rom(tape, hits, path):
    slots = {v: k for k, v in enumerate(hits, 1)}
    addresses = [_id(v) for v in hits]
    if tape.width >= 1024 or tape.period >= 1024:
        raise ValueError("filter coordinate width")
    with path.open("w") as f:
        for v, addr in zip(hits, addresses, strict=True):
            t, x, y = tape.raw(v)
            if not (0 <= t < 65536 and 0 <= y < 1024 and 0 <= x < tape.width):
                raise ValueError("filter geometry out of range")
            word = addr | t << 28 | x << 44 | y << 54 | tape.position(v)[1] << 64
            f.write(f"{word:x}\n")

        # This ROM supplies sparse geometry only. Its bit 32 says two
        # detector locations can have a common neighbor even if it is
        # invisible. The device owns the guarded vote, BFS and bounds.
        near = neighborhood(hits, Lookup(tape.raw), tape.width, 4)
        possible = {}
        if tape.policy != "guard":
            possible = {v: _possible(tape, v) for v in hits if len(near[v]) > 1}
        edges = 0
        for v in hits:
            for u in sorted(near[v]):
                if u >= v:
                    continue
                link = tape.policy != "guard" and not possible[v].isdisjoint(possible[u])
                word = slots[u] | slots[v] << 16 | int(link) << 32
                f.write(f"{word:x}\n")
                edges += 1
        pages = 0
        for v in hits:
            for group, mask in tape.pages(v):
                if not 1 <= len(group) <= 4 or group[-1] != v:
                    raise ValueError("bad physical page")
                word = _compact(mask) << 148 | slots[v] << 132
                for k, u in enumerate(group[:-1]):
                    addr = _id(u)
                    # Lower-bound hints are valid slots even for a miss.
                    hint = max(1, bisect_right(addresses, addr))
                    word |= (addr | (hint << 28)) << (44 * k)
                f.write(f"{word:x}\n")
                pages += 1
    return edges, pages


def _run(tape, hits, through):
    orig, repaired, masks, overrides = {}, {}, {}, {}
    left = []
    word = 0
    seen = set()
    cycles = lookups = search_rows = 0
    n = len(hits)
    if not 0 < n < 65535:
        raise ValueError("filter capacity")
    BUILD.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=BUILD) as tmp:
        path = Path(tmp) / "pages.hex"
        edges, pages = _rom(tape, hits, path)
        cap = max(8192, 1 << (n - 1).bit_length())
        depth = max(262144, 1 << (n + edges + pages - 1).bit_length())
        cmd = [
            "vvp",
            str(_compile(cap, depth)),
            f"+FILE={path}",
            f"+COUNT={n}",
            f"+NEAR={edges}",
            f"+PAGES={pages}",
            f"+WIDTH={tape.width}",
            f"+PERIOD={tape.period}",
            f"+POLICY={POLICIES[tape.policy]}",
        ]
        inverse = {}
        with subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
        ) as p:
            try:
                for line in p.stdout:
                    parts = line.split()
                    if not parts:
                        continue
                    tag = parts[0]
                    if tag == "Q":
                        address = int(parts[1], 16)
                        if address not in inverse:
                            inverse[address] = _inverse(tape, address, through)
                        text, count = inverse[address]
                        p.stdin.write(text)
                        p.stdin.flush()
                        lookups += 1
                        search_rows += count
                    elif tag == "C":
                        k = int(parts[1])
                        packed, a, b = map(lambda x: int(x, 16), parts[2:])
                        indices = ((packed >> (i * 16)) & 65535 for i in range(8))
                        group = tuple(hits[i - 1] for i in indices if i)
                        ca, cb = _unpack(a), _unpack(b)
                        if k == 2:
                            group = tuple(sorted(group))
                            if ca[0] ^ cb[0] != frozenset(group):
                                raise ValueError("invalid hardware XOR cover")
                            overrides[group] = (ca, cb) if cb[0] else (ca,)
                            repaired[group[0]] = group
                        else:
                            orig[group[-1]] = group
                        masks[group] = ca[1] ^ cb[1]
                        if not seen.isdisjoint(group):
                            raise ValueError("overlapping filter claims")
                        seen.update(group)
                    elif tag == "R":
                        left.append(hits[int(parts[1]) - 1])
                    elif tag == "P":
                        word ^= int(parts[2]) << (14 * int(parts[1]))
                    elif tag == "D":
                        cycles = int(parts[1])
                    elif "$finish" not in line:
                        raise ValueError(f"filter simulation: {line.strip()}")
            except BaseException:
                p.kill()
                raise
            if p.wait() or not cycles:
                raise RuntimeError("incomplete physical filter simulation")
    if seen.intersection(left) or seen.union(left) != set(hits):
        raise ValueError("incomplete filter accounting")
    check = word
    for m in masks.values():
        check ^= m
    if check:
        raise ValueError("physical packet accumulator mismatch")
    stats = dict(cycles=cycles, rows=pages, links=edges, lookups=lookups, search_rows=search_rows)
    return FilterResult(
        word, tuple(left), [*orig.values(), *repaired.values()], masks, overrides, stats
    )


def _empty():
    stats = dict(cycles=0, rows=0, links=0, lookups=0, search_rows=0)
    return FilterResult(0, (), [], {}, {}, stats)


def _islands(tape, hits, through):
    """Cache at gaps longer than any possible link, not at lap boundaries.

    The key includes all templates within four comparisons, accounting
    for both sides of a cut and the hidden partner of a proposed fault.
    Changing a template, measurement prefix or policy forces a new solve.
    The physical dictionaries themselves are treated as immutable.
    """
    times = {v: tape.raw(v)[0] for v in hits}
    regions = []
    for v in sorted(hits, key=times.get):
        if not regions or times[v] - times[regions[-1][-1]] > 4:
            regions.append([])
        regions[-1].append(v)
    geometry = [
        (b.start, b.start + b.piece.rows, (k, id(b.piece), b.start, b.dy, b.ids))
        for k, b in enumerate(tape.blocks)
    ]
    for region in regions:
        lo, hi = times[region[0]] - 4, times[region[-1]] + 4
        neighbors = tuple(info for start, end, info in geometry if start <= hi and end >= lo)
        end = through if through is not None and through < hi else None
        yield (tape.policy, tape.period, end, neighbors, tuple(region)), region


def decode(tape, hits=None, through=None, *, cache=True):
    """Evaluate only measurements at or before through, using Icarus.

    Set cache=False to force one monolithic hardware pass. With caching,
    stats count actual newly simulated clocks and geometry accesses only.
    """
    if tape.policy not in POLICIES:
        raise ValueError("RTL supports guard, pairs or defer")
    available = tape.hits if hits is None else hits
    active = sorted(v for v in available if through is None or tape.raw(v)[0] <= through)
    if not cache or not active:
        result = _run(tape, active, through) if active else _empty()
        result.stats.update(cache_hits=0, hits=len(active))
        return result

    # Only keep the last pass. Any newly touching or changed islands are
    # reissued together. Never partition a connected component.
    previous = getattr(tape, "_filter_rtl_cache", {})
    current, fresh, by_hit = {}, [], {}
    masks, overrides = {}, {}
    remaining = []
    word = 0
    for key, region in _islands(tape, active, through):
        if key in previous:
            saved = current[key] = previous[key]
            for group, m in saved.masks.items():
                masks[group] = m
                word ^= m
            remaining.extend(saved.remaining)
            overrides.update(saved.overrides)
        else:
            entry = current[key] = _empty()
            fresh.extend(region)
            for v in region:
                by_hit[v] = entry
    hw = _run(tape, sorted(fresh), through) if fresh else _empty()
    hw.stats.update(hits=len(active), cache_hits=len(active) - len(fresh))
    for g, m in hw.masks.items():
        entry = by_hit[g[0]]
        if not all(by_hit[v] is entry for v in g):
            raise ValueError("filter group crossed a physical separation")
        entry.masks[g] = m
        if g in hw.overrides:
            entry.overrides[g] = hw.overrides[g]
    for v in hw.remaining:
        by_hit[v].remaining += (v,)
    tape._filter_rtl_cache = current
    if len(active) == len(fresh):
        return hw
    masks.update(hw.masks)
    overrides.update(hw.overrides)
    remaining.extend(hw.remaining)
    wins = sorted(masks, key=lambda g: (1, g[0]) if g in overrides else (0, g[-1]))
    return FilterResult(word ^ hw.word, tuple(sorted(remaining)), wins, masks, overrides, hw.stats)
