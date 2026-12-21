"""Compile a fixed detector tile into streaming multiscale SystemVerilog.

Only positions, signed edges and the physical input port list enter this
compiler. Its output supports arbitrary subsets of those ports. Non-input
vertices remain in every forest, including halo vertices and free ends.
"""
from collections import defaultdict
from dataclasses import dataclass
from itertools import product
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build" / "walk-rtl" / "boxes"
SOURCES = tuple(ROOT / "rtl" / f"walk_box_{s}.sv" for s in ("arbiter", "stage"))


@dataclass(frozen=True)
class Candidate:
    center: tuple
    cover: int
    tests: tuple
    paths: tuple


@dataclass
class Stage:
    radius: int
    cells: tuple
    children: tuple
    roots: tuple
    owners: tuple
    parity: tuple
    labels: tuple
    candidates: tuple
    count: int


@dataclass
class Tile:
    pins: tuple
    width: int
    stages: tuple

    @property
    def latency(self):
        return 5*len(self.stages)

    def stats(self):
        return dict(pins=list(self.pins), packet_bits=self.width, clocks=self.latency,
                    scales=[dict(radius=s.radius, cells=len(s.cells), roots=len(s.roots),
                                 proposals=s.count, unique=len(s.candidates))
                            for s in self.stages])


class Forest:
    """Compute the linear routing action from topology, before any shots."""

    def __init__(self, pos, edges, period):
        self.pos, self.edges, self.period = pos, edges, period
        adj = defaultdict(list)
        for i, edge in enumerate(edges):
            u = sorted(edge.detectors)
            if not u:
                continue
            if u[0] < 0 or u[-1] >= len(pos):
                raise ValueError("invalid incidence endpoint")
            if len(u)>2:
                raise ValueError("expected incidence columns")
            adj[u[0]].append((u[-1] if len(u)==2 else None, i))
            if len(u)==2:
                adj[u[1]].append((u[0], i))
        self.adj = adj

    def maps(self, seeds, low, size, halo):
        """Return (representative, lift, exit or None) for every input root."""
        def inside(v, pad):
            t, x, y = self.pos[v]
            x -= low[1]-pad
            if self.period:
                x %= self.period
            return (0 <= x < size+2*pad and -pad <= t-low[0] < size+pad
                    and -pad <= y-low[2] < size+pad)

        remaining = set(seeds)
        result = {}
        while remaining:
            # Find the component and its canonical core root. A free end
            # never leads back into a different component.
            queue = [min(remaining)]
            seen = set(queue)
            exits = []
            for u in queue:
                for v, i in self.adj[u]:
                    if v is None:
                        exits.append((u,i))
                    elif v not in seen and inside(v, halo):
                        seen.add(v)
                        queue.append(v)
            root = min(v for v in seen if inside(v,0))
            queue = [root]
            path = {root: 0}
            for u in queue:
                for v,i in self.adj[u]:
                    if v in seen and v not in path:
                        path[v] = path[u] ^ self.edges[i].label
                        queue.append(v)
            free = None
            if exits:
                v,i = min(exits)
                free = path[v] ^ self.edges[i].label
            for v in seen & remaining:
                result[v] = root, path[v], free
            remaining -= seen
        return result


def compile_tile(pos, edges, pins, scales, *, period=None, width=14):
    """Compile only the geometry. No input masks or expected outputs are used."""
    pins, scales, edges = tuple(pins), tuple(scales), tuple(edges)
    if not pins or not scales or len(pins)!=len(set(pins)):
        raise ValueError("need distinct pins and at least one scale")
    if width < 1 or any(e.label < 0 or e.label.bit_length()>width for e in edges):
        raise ValueError("packet width would truncate an edge")
    if any((p < 0 or p >= len(pos)) for p in pins):
        raise ValueError("invalid detector index")
    if period is not None and (period <= 0 or any(not 0 <= x < period for _,x,_ in pos)):
        raise ValueError("normalize wrapped coordinates to the physical circumference")
    graph = Forest(pos, edges, period)
    cells = tuple(pos[p] for p in pins)
    roots, owners = pins, tuple(range(len(pins)))
    stages = []
    last = 1
    for t in scales:
        b = t//2
        if t<2 or t%2 or b%last or (period and (period%b or period<4*t)):
            raise ValueError("misaligned width or circumference")
        last = b
        groups = defaultdict(list)
        for i,p in enumerate(cells):
            groups[tuple(u//b*b for u in p)].append(i)
        cells = tuple(sorted(groups))
        children = tuple(tuple(groups[p]) for p in cells)
        out, owner, terms, labels = [], [], [], []
        coverage = defaultdict(set)
        for k,p in enumerate(cells):
            indices = [i for i,v in enumerate(owners) if v in groups[p]]
            routes = graph.maps((roots[i] for i in indices), p, b, b//4)
            parity, label = defaultdict(list), []
            for i in indices:
                rep, path, _ = routes[roots[i]]
                parity[rep].append(i)
                if path:
                    label.append((i,path))
            for r in sorted(parity):
                out.append(r)
                owner.append(k)
                terms.append(tuple(parity[r]))
            labels.append(tuple(label))
            for shift in product(range(-1,3), repeat=3):
                z,x,y = (v+b*j for v,j in zip(p,shift,strict=True))
                coverage[z,x%period if period else x,y].add(k)
        roots, owners = tuple(out), tuple(owner)
        candidates = {}
        for center, group in sorted(coverage.items()):
            indices = [i for i,v in enumerate(owners) if v in group]
            routes = graph.maps((roots[i] for i in indices),
                                tuple(q-t for q in center), 2*t, b//4)
            no_exit, paths = defaultdict(list), []
            for i in indices:
                rep, path, free = routes[roots[i]]
                if free is None:
                    no_exit[rep].append(i)
                else:
                    path ^= free
                if path:
                    paths.append((i,path))
            # An identical coverage and validity test competes on the
            # identical hit set. The earlier center wins every such tie,
            # even if the later center would have used a different path.
            tests = tuple(sorted(tuple(v) for v in no_exit.values()))
            mask = sum(1<<v for v in group)
            candidates.setdefault((mask, tests), Candidate(center, mask, tests, tuple(paths)))
        stages.append(Stage(t,cells,children,roots,owners,tuple(terms),tuple(labels),
                            tuple(candidates.values()),len(coverage)))
    return Tile(pins,width,tuple(stages))


def _const(n, value):
    return f"{n}'h{value:x}"


def _path(word, terms, width, extra=()):
    parts = list(extra)
    for i,mask in terms:
        parts.append(f"({word}[{i}] ? {_const(width,mask)} : {width}'d0)")
    return " ^ ".join(parts) or f"{width}'d0"


def emit(tile, name="walk_box_tile"):
    """Static fan-in and path masks, no memories indexed by syndrome."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError("invalid module name")
    w = tile.width
    n = len(tile.pins)
    top = len(tile.stages[-1].cells)
    lines = [f"""// Generated by php.walk_box_rtl.emit from incidence only.
// Input detector order, bit zero first: {', '.join(map(str,tile.pins))}
module {name} (
    input wire clk, rst, in_valid, out_ready,
    input wire [{n-1}:0] hits,
    output wire in_ready, out_valid,
    output wire [{w-1}:0] correction,
    output wire [{top-1}:0] pending,
    output wire unresolved
);
    wire ce;
    walk_box_flow #(.LATENCY({tile.latency})) flow (
        .clk(clk), .rst(rst), .in_valid(in_valid), .out_ready(out_ready),
        .in_ready(in_ready), .out_valid(out_valid), .advance(ce));
    wire [{n-1}:0] live0 = hits, par0 = hits;
    wire [{w*n-1}:0] lab0 = 0;
    wire [{w-1}:0] word0 = 0;"""]
    for a,s in enumerate(tile.stages):
        z = a+1
        n, r, k = len(s.cells),len(s.roots),len(s.candidates)
        cw = max(1,(n-1).bit_length())
        cov = sum(p.cover << (n*i) for i,p in enumerate(s.candidates))
        own = sum(v << (cw*i) for i,v in enumerate(s.owners))
        lines.append(f"""
    // Radius {s.radius}, {s.count} centers before equivalent tests were folded.
    wire [{n-1}:0] full{z}, live{z};
    wire [{r-1}:0] roots{z}, test{z}, paths{z}, par{z};
    wire [{w*n-1}:0] labels{z}, lab{z};
    wire [{w-1}:0] word{z};
    wire [{k-1}:0] ok{z};
    wire [{w*k-1}:0] masks{z};""")
        for j, kids in enumerate(s.children):
            expr = " | ".join(f"live{a}[{i}]" for i in kids)
            lines.append(f"    assign full{z}[{j}] = {expr};")
            extra = (f"lab{a}[{i*w}+:{w}]" for i in kids)
            expr = _path(f"par{a}", s.labels[j], w, extra)
            lines.append(f"    assign labels{z}[{j*w}+:{w}] = {expr};")
        for j, contributors in enumerate(s.parity):
            expr = " ^ ".join(f"par{a}[{i}]" for i in contributors)
            lines.append(f"    assign roots{z}[{j}] = {expr};")
        for j,p in enumerate(s.candidates):
            tests = ["(" + " ^ ".join(f"test{z}[{i}]" for i in group) + ")"
                     for group in p.tests]
            expr = " | ".join(tests) or "1'b0"
            lines.append(f"    assign ok{z}[{j}] = ~({expr});")
            expr = _path(f"paths{z}", p.paths,w)
            lines.append(f"    assign masks{z}[{j*w}+:{w}] = {expr};")
        lines.append(f"""    walk_box_stage #(.N({n}),.R({r}),.K({k}),.W({w}),
        .COV({_const(n*k,cov)}), .OWNER({_const(cw*r,own)})) level{z} (
        .clk(clk),.rst(rst),.ce(ce),.live(full{z}),.parity(roots{z}),
        .labels(labels{z}),.packet(word{a}),.test_parity(test{z}),
        .route_parity(paths{z}),.feasible(ok{z}),.path_mask(masks{z}),
        .next_live(live{z}),.next_parity(par{z}),.next_labels(lab{z}),
        .next_packet(word{z}));""")
    lines.extend([f"    assign correction = word{len(tile.stages)};",
                  f"    assign pending = live{len(tile.stages)};",
                  "    assign unresolved = |pending;", "endmodule", ""])
    return "\n".join(lines)

