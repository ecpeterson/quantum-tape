"""Icarus bridge for the two-ring overlapping-box hierarchy.

The host partitions sparse input by idle *time* intervals and delivers
ordered adjacency RAM, without precomputed paths, components, proposals
or votes. At each scale RTL reconstructs all lower tentative reductions
from still-live original hits. This is equivalent to carrying those
summaries forward because a winning box always erases whole cells.

Repeated prefixes can reuse identical Icarus inputs. Pass cache=False to
execute all islands anew. No reference decoder is involved in a cache miss.
"""

from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


@dataclass
class Boxes:
    word: int
    pending: int
    stages: tuple
    commits: list
    groups: list
    stats: dict


@dataclass(frozen=True)
class Image:
    hits: tuple
    lanes: tuple
    vertices: int
    arcs: int
    data: bytes


@lru_cache(maxsize=1)
def _folder():
    return TemporaryDirectory(prefix="walk-pair-boxes-")


@lru_cache(maxsize=64)
def _compile(n, w, v, e):
    root = Path(__file__).resolve().parents[1]
    exe = Path(_folder().name) / f"tb-{n}-{w}-{v}-{e}"
    top = "walk_pair_boxes_tb"
    subprocess.run(
        [
            "iverilog",
            "-g2012",
            "-s",
            top,
            "-o",
            exe,
            f"-P{top}.N={n}",
            f"-P{top}.W={w}",
            f"-P{top}.V={v}",
            f"-P{top}.E={e}",
            root / "rtl/walk_stream_priority.sv",
            root / "rtl/walk_pair_boxes.sv",
            root / "tests/walk_pair_boxes_tb.sv",
        ],
        check=True,
    )
    return exe


def _islands(tape, hits, radius):
    """Two groups with a time gap of 2r cannot share any radius-r core."""
    group = []
    prev = 0
    for h in sorted(hits, key=lambda v: (tape.position(v), v)):
        t = tape.raw(h)[0]
        if group and t - prev >= 2 * radius:
            yield tuple(group)
            group = []
        group.append(h)
        prev = t
    if group:
        yield tuple(group)


def _image(tape, hits, radius, through):
    # Every padded core containing a hit is a subset of its expansion by
    # 2r-1+halo. Include all coordinates in the union, whether reached or not.
    margin = 2 * radius - 1 + radius // 8
    period = tape.period
    sites = [tape.position(h) for h in hits]
    lo, hi = sites[0][0] - margin, sites[-1][0] + margin
    if through is not None:
        hi = min(hi, through)
    points = {}
    for b, block in enumerate(tape.blocks):
        start = block.start
        if start > hi or start + block.piece.rows < lo:
            continue
        piece = block.piece
        if not hasattr(piece, "_box_times"):
            times = defaultdict(list)
            for i, (t, x, y) in enumerate(piece.pos):
                times[t].append(i)
            piece._box_times = times
        for t in range(max(0, lo - start), min(piece.rows, hi - start) + 1):
            near = [(x, y) for u, x, y in sites if abs(t + start - u) <= margin]
            for i in piece._box_times.get(t, ()):
                vertex = tape.address(b, i)
                z, x, y = tape.position(vertex)
                if any(
                    abs(w - y) <= margin and min(abs(x - u), period - abs(x - u)) <= margin
                    for u, w in near
                ):
                    points[vertex] = (z, x, y)
    vertices = sorted(points)
    index = {v: i for i, v in enumerate(vertices, 1)}
    lines = [f"{index[v]}\n" for v in hits]
    lanes = {}
    arcs = []
    for u in vertices:
        t, x, y = points[u]
        if min(t, x, y) < 0 or max(t, y) + 3 * (radius // 2) >= 1 << 16 or x >= period:
            raise ValueError("coordinate exceeds 16-bit box interface")
        a = len(arcs)
        for v, (block, edge) in tape.neighbors(u, through):
            if v is not None and v not in index:
                continue
            lane = lanes.setdefault(block, len(lanes))
            label = tape.blocks[block].piece.edges[edge].label
            if not 0 <= label < 1 << 14:
                raise ValueError("invalid packet label")
            arcs.append(f"{0 if v is None else index[v]} {label << (14 * lane):x}\n")
        lines.append(f"{t:04x}{x:04x}{y:04x} {a} {len(arcs)}\n")
    header = f"{len(hits)} {period} {radius // 2} {len(vertices)} {len(arcs)}\n"
    return Image(
        hits, tuple(lanes), len(vertices), len(arcs), (header + "".join(lines + arcs)).encode()
    )


def _batch(images):
    """Collect the testbench strobes in retirement order."""
    count = max(len(i.hits) for i in images)
    # Use the same RTL instance across the published runs. Standalone
    # stress tests can still elaborate wider banks when necessary.
    n = max(8, 1 << (count - 1).bit_length())
    w = max(56, 14 * max(len(i.lanes) for i in images))
    v = max(12, max(i.vertices for i in images).bit_length())
    e = max(v, 15, max(i.arcs for i in images).bit_length())
    exe = _compile(n, w, v, e)
    with TemporaryDirectory() as d:
        path = Path(d) / "jobs"
        path.write_bytes(b"".join(i.data for i in images))
        run = subprocess.run(["vvp", exe, f"+images={path}"], text=True, capture_output=True)
        if run.returncode:
            raise RuntimeError(run.stdout[-1000:] + run.stderr[-1000:])
    results = []
    strobes = []
    for line in run.stdout.splitlines():
        if line.startswith(("W ", "P ")):
            strobes.append(tuple(int(v, 16) for v in line.split()[1:]))
        elif line.startswith("D "):
            results.append((tuple(strobes), *map(int, line.split()[1:])))
            strobes = []
    if len(results) != len(images) or strobes:
        raise ValueError("missing box transaction")
    return results


# Exact bytes of the geometry, hit slots, boundary and radius. The block
# numbers are restored only after simulation, independently on each replay.
_cache = OrderedDict()


def _solve(images, cache, stats):
    need = {}
    ready = {}
    for image in images:
        stats["peak_hits"] = max(stats["peak_hits"], len(image.hits))
        stats["peak_lanes"] = max(stats["peak_lanes"], len(image.lanes))
        stats["peak_vertices"] = max(stats["peak_vertices"], image.vertices)
        stats["peak_arcs"] = max(stats["peak_arcs"], image.arcs)
        stats["jobs"] += 1
        stats["loads"] += len(image.hits) + image.vertices + image.arcs
        if cache and image.data in _cache:
            stats["reused"] += 1
            _cache.move_to_end(image.data)
            ready[image.data] = _cache[image.data]
        elif cache:
            if image.data in need:
                stats["reused"] += 1
            need[image.data] = image
    if not cache:
        return _batch(images) if images else []
    if need:
        for data, result in zip(need, _batch(list(need.values())), strict=True):
            ready[data] = _cache[data] = result
            if len(_cache) > 512:
                _cache.popitem(last=False)
    return [ready[i.data] for i in images]


def decode(tape, remaining, through=None, *, cache=True):
    """Execute the configured hierarchy on an already filtered prefix."""
    live = set(remaining)
    if through is not None and any(tape.raw(v)[0] > through for v in live):
        raise ValueError("unavailable detector supplied to box solver")
    commits = []
    groups = []
    stages = []
    stats = dict(
        jobs=0,
        reused=0,
        loads=0,
        clocks=0,
        visits=0,
        proposals=0,
        peak_hits=0,
        peak_lanes=0,
        peak_vertices=0,
        peak_arcs=0,
    )
    total = 0
    if not 0 < tape.period < 1 << 16:
        raise ValueError("bad tape period")
    for j, r in enumerate(tape.scales):
        if r != 2 << j or tape.period % (r // 2) or tape.period < 4 * r:
            raise ValueError("expected aligned doubling radii")
        images = [_image(tape, g, r, through) for g in _islands(tape, live, r)]
        results = _solve(images, cache, stats)
        live = set()
        winners = []
        for image, (strobes, clocks, visits, proposals) in zip(images, results, strict=True):
            stats["clocks"] += clocks
            stats["visits"] += visits
            stats["proposals"] += proposals
            left = (1 << len(image.hits)) - 1
            for slots, *report in strobes:
                if not slots or slots & ~left:
                    raise ValueError("invalid box retirement")
                left ^= slots
                members = tuple(v for k, v in enumerate(image.hits) if slots >> k & 1)
                if not report:
                    live.update(members)
                    continue
                key, packet = report
                center = ((key >> 32) - r // 2, (key >> 16) & 65535, (key & 65535) - r // 2)
                word = 0
                for lane, block in enumerate(image.lanes):
                    word |= ((packet >> (14 * lane)) & 16383) << (14 * block)
                winners.append((center, word, members))
                total ^= word
            if left:
                raise ValueError("unretired hits")
        for center, word, members in sorted(winners):
            commits.append((r, center, word))
            groups.append(members)
        stages.append(len(winners))
        if not live:
            break
    cells = {tuple(x // (r // 2) for x in tape.position(v)) for v in live}
    return Boxes(total, len(cells), tuple(stages), commits, groups, stats)
