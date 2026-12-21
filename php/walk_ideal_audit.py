"""Search the kernel of the enlarged ideal-history graph in overlapping boxes.

python -m php.walk_ideal_audit > docs/walk-ideal-audit.json

Use the program and its logical coefficients, rebuilding incidence from patch
geometry. No detector error model, noisy circuit, elimination of physical
readouts, or shifted representatives enter the graph. This finite check can
find errors in the cleaning argument. It does not prove the scaling step.
"""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product
import json

from .walk_circuit import checks
from .walk_clean_flow import flows, project
from .walk_dual import forward
from .walk_factory_theory import MASKS, Signature, canonical, signature
from .walk_frame_trace import _key_for
from .walk_port_rank import JOINS
from .walk_program import DOCK, SLOTS, windows
from .walk_y_scaling import launch


@lru_cache(maxsize=12)
def _rectangle(height, width):
    incidence = defaultdict(list)
    patch = checks(height, width=width)
    for q, (b, sites) in patch.items():
        for site in sites:
            incidence[b, site].append(q)
    return patch, incidence


def _source(d, pitch, width):
    """Independent mixed-source records and both Pauli components at each cut."""
    station = launch(d)
    left = DOCK*pitch
    records = [(width-pitch+k//6, left+x, y)
               for k, layer in enumerate(station.layers) for g, (x, y), *_ in layer if g == 'M']
    incident = defaultdict(list)
    old = {}
    for _, indices in station.detectors:
        vertex = records[max(indices)]
        for i in indices:
            incident[i].append(vertex)
        # The last comparison may use a different transition meter. Identify
        # its old check by the first (pre-transition) member of the product.
        _, x, y = records[min(indices)]
        old[vertex[0], x, y] = vertex
    for (x, y), indices in station.checks.items():
        for i in indices:
            incident[i].append((width, left+x, y))
    signs = set(station.sign)
    for i, pos in enumerate(records):
        yield pos, tuple(incident[i]), 8192 if i in signs else 0, 'Y_record'

    times = sorted({t for t, x, y in records})
    for t, nxt in zip(times, times[1:]):
        for x, y in product(range(1, 2*d, 2), repeat=2):
            if (x, y) == (1, 2*d-1):
                continue
            for residue in (0, 2):
                neighbors = product((x-1, x+1), (y-1, y+1))
                hits = tuple(old[nxt, left+a, b] for a, b in neighbors
                             if (a+b) % 4 == residue and (nxt, left+a, b) in old)
                yield (t, left+x, y), hits, 0, 'Y_old'
    for (b, (x, y)), centers in _rectangle(d, d)[1].items():
        hits = tuple((width, left+a, r) for a, r in centers)
        mask = 8192 if (y if b == 'X' else x) == 1 else 0
        yield (width-1, left+x, y), hits, mask, 'Y_output'


def generators(d, name, *, alias_retirement=False):
    """Yield (anchor, detector vertices, packet mask, kind) for every column.

    Vertices are (comparison time, lab x, lab y). Terminal checks are at
    translated check centers in the last measurement layer. The negative
    control deliberately moves those checks onto a subsequent preparation.
    """
    if d < 5 or d % 2 == 0:
        raise ValueError("use an odd distance at least five")
    pitch, width = 2*d+2, SLOTS*(2*d+2)
    if name == 'T+Y':
        yield from _source(d, pitch, width)
    specs = windows(d, _key_for(name)[0]) if name != 'PARK' else [None]
    _, blocks = flows(name)
    t = 0
    for spec, block in zip(specs, blocks, strict=True):
        duration = (spec.rounds or d) if spec else d
        paired = {i for pair in block.joins for i in pair}
        parts = list(block.joins) + [(i, None) for i, b in block.end
                                     if b == 'X' and i not in paired]
        for i, j in parts:
            vertical = j == i+SLOTS
            height = 2*d+1 if vertical else d
            w = 2*d+1 if j is not None and not vertical else d
            patch, data = _rectangle(height, w)
            stationary = name == 'PARK' or spec.park == i
            basis, weight = block.joins.get((i, j), (None, 0))
            for k in range(duration):
                clk = t+k
                phase = (0 if name == 'PARK' else d+1) if stationary else clk
                dx, dy = i % SLOTS*pitch+phase, i//SLOTS*pitch+phase % 2
                sx, sy = (0, 0) if stationary else (1, 1-2*(phase % 2))

                def place(x, y, moved=False):
                    return ((x+dx+moved*sx) % width, y+dy+moved*sy)

                c, e = {}, {}
                for q, (b, sites) in patch.items():
                    x, y = q
                    index = y if vertical else x
                    slot = j if index >= pitch else i
                    seam = b == basis and index in (2*d, pitch)
                    birth = block.births.get(slot) if k == 0 else None
                    known = birth is None or birth == b
                    if birth == 'T':
                        known = all((a, r) != (1, 1) and (a >= r) == (b == 'X')
                                    for a, r in sites)
                    if known and not (k == 0 and seam):
                        c[q] = (clk, *place(x, y))
                    last = k+1 == duration
                    read = block.reads.get(slot) if last else None
                    if not (last and seam) and (not read or b == read[0]):
                        terminal = bool(read) and not alias_retirement
                        e[q] = (clk+1-int(terminal), *place(x, y, True))

                    # Use current contractions for every old check in the
                    # full left/top strip of the first parity measurement.
                    along = y if b == 'X' else x
                    mask = weight if k == 0 and b == basis and 0 < along <= pitch else 0
                    hits = tuple(table[q] for table in (c, e) if q in table)
                    yield (clk, *place(x, y)), hits, mask, 'f'

                for (b, (x, y)), centers in data.items():
                    slot = j if (y if vertical else x) >= pitch else i
                    # In the joint basis the two coefficients agree and the
                    # through line also contains one bridge datum.
                    if (y if b == 'X' else x) % pitch == 1:
                        output = block.end[slot, b]
                        entry = output ^ (weight if k == 0 and b == basis else 0)
                    else:
                        entry = output = 0
                    yield (clk, *place(x, y)), tuple(c[q] for q in centers if q in c), entry, 'u'
                    yield (clk, *place(x, y, True)), tuple(e[q] for q in centers if q in e), output, 'e'
        t += duration
    if t != (d if name == 'PARK' else width):
        raise ValueError("incomplete lap")


class _Components:
    """Signed forest on the incident vertices plus one shared free end."""

    def __init__(self):
        self.parent = {}
        self.silent = set()

    def root(self, v):
        if v not in self.parent:
            return v, 0
        prev, m = self.parent[v]
        r, n = self.root(prev)
        result = r, m ^ n
        self.parent[v] = result
        return result

    def insert(self, hits, mask):
        # A zero-ended column is a self-loop at 0. Fundamental cycles
        # span ker H, including paths between two free ends.
        u = hits[0] if hits else 0
        v = hits[1] if len(hits) == 2 else 0
        a, b = self.root(u)
        c, e = self.root(v)
        m = mask ^ b ^ e
        if a == c:
            if m:
                self.silent.add(m)
        elif a < c:
            self.parent[c] = a, m
        else:
            self.parent[a] = c, m


def _keys(t, x, y, h, width):
    i, j, k = t//h, x//h, y//h
    return product((i, i-1), (j, (j-1) % (width//h)), (k, k-1))


def _inspect(name, boxes, d, h, previous=None):
    counts = Counter()
    examples = []
    farthest = 0
    width = SLOTS*(2*d+2)
    for key, graph in boxes.items():
        for mask in sorted(graph.silent):
            effective = project(name, mask) if previous == 'INIT' or name.startswith('S') else mask
            if not effective:
                counts['redundant'] += 1
                continue
            t, x, y = [(a+1)*h for a in key]
            dx = (x-(2*DOCK+1)*(d+1)-1) % width
            radius = max(min(dx, width-dx), abs(y-1), abs(t))
            if name == 'T+Y' and not effective & ~1536:
                farthest = max(farthest, radius)
                if radius <= 16*(h+64):
                    counts['T'] += 1
                    continue
            counts['violations'] += 1
            if len(examples) < 3:
                examples.append(dict(center=[t, x % width, y], mask=mask, effective=effective))
    return dict(boxes=len(boxes), raw=counts['T'], max_raw_radius=farthest,
                redundant=counts['redundant'], violations=counts['violations'], examples=examples)


def _template(d, h, name, alias_retirement=False):
    width = SLOTS*(2*d+2)
    if h < 1 or width % h or 2*h >= d:
        raise ValueError("stride must divide the circumference and satisfy 0 < 2h < d")
    boxes = defaultdict(_Components)
    kinds, degrees = Counter(), Counter()
    head, tail = [], []
    # Pack vertices for the many small signed forests. A width-time
    # translation subtracts exactly one lap from the packed name.
    plane = width*2*(2*d+2)
    labelled_zero = assignments = 0
    for (t, x, y), vertices, m, kind in generators(d, name, alias_retirement=alias_retirement):
        if len(vertices) > 2:
            raise ValueError("non-graphlike generator")
        hits = tuple(1+u*plane+b*width+a for u, a, b in vertices)
        kinds[kind] += 1
        degrees[len(hits)] += 1
        labelled_zero += int(not hits and bool(m))
        if t < h:
            head.append((t, x, y, hits, m))
        if t >= width-h:
            # Identify exactly the time-width port with time zero. Earlier
            # vertices keep their high IDs, disjoint from the next head.
            mapped = tuple(v-width*plane if v > width*plane else v for v in hits)
            tail.append((t-width, x, y, mapped, m))
        for key in _keys(t, x, y, h, width):
            if 0 <= key[0] < width//h-1:
                boxes[key].insert(hits, m)
                assignments += 1
    total = kinds.total()
    if assignments + 4*(len(head)+len(tail)) != 8*total:
        raise ValueError("lost a column in the overlapping cover")
    result = dict(name=name, generators=total, kinds=dict(kinds),
                  degree=[degrees[k] for k in range(3)], labelled_zero=labelled_zero,
                  head=len(head), tail=len(tail), interior_assignments=assignments,
                  **_inspect(name, boxes, d, h))
    return result, head, tail


def _join(d, h, src, dst, tail, head):
    boxes = defaultdict(_Components)
    op = _key_for(dst)[0]
    width = SLOTS*(2*d+2)
    for rows, advance in ((tail, True), (head, False)):
        for t, x, y, hits, m in rows:
            if advance:
                m = forward(m, op)
            for key in _keys(t, x, y, h, width):
                if key[0] == -1:
                    boxes[key].insert(hits, m)
    return dict(pair=[src, dst], assignments=4*(len(tail)+len(head)),
                **_inspect(dst, boxes, d, h, src))


def audit(d, h):
    """All anchor boxes, including all thirteen choices of stitched port.

    The first and last half-boxes of the entire history are subsets of
    interior boxes. Width 2h < d keeps every other box within two laps.
    """
    heads, tails, templates = {}, {}, []
    for name in JOINS:
        summary, heads[name], tails[name] = _template(d, h, name)
        templates.append(summary)
    ports = [_join(d, h, a, b, tails[a], heads[b]) for a in JOINS for b in JOINS[a]]
    return dict(d=d, stride=h, generators=sum(t['generators'] for t in templates),
                boxes=sum(t['boxes'] for t in templates+ports),
                violations=sum(t['violations'] for t in templates+ports),
                templates=templates, ports=ports)


def signature_check():
    """Compare every port directly in the final 35-packet signature."""
    cases = (0, 32767, *(1 << i for i in range(15)))
    masks = {name: flows(name) for name in JOINS}
    ports = raw = 0
    for j in cases:
        names = ['INIT', 'NARROW']
        for i in range(15):
            dock = 'S' if j >> i & 1 else 'DUMP'
            names.extend(['T+Y', dock+('+NARROW' if i < 14 else '')])
        names.extend(['CHECK', 'WAIT_OUT', 'ACCEPT', 'PARK'])

        def at(lap, mask):
            packets = [0]*35
            packets[min(lap, 34)] = mask  # PARK adds to the ACCEPT frame
            return signature(packets, j)

        for i, (src, dst) in enumerate(zip(names, names[1:])):
            incoming = masks[dst][0]
            outgoing = masks[src][1][-1].end.copy()
            if src == 'T+Y':
                outgoing.update({(DOCK, b): 8192 for b in 'XZ'})
            if outgoing.keys() != incoming.keys():
                raise ValueError("incompatible port")
            for line, w in outgoing.items():
                a, b = at(i, w), at(i+1, incoming[line])
                if i == 0 and line[1] == 'Z':
                    a, b = canonical(a, j), canonical(b, j)
                if a != b:
                    raise ValueError((src, dst, line, w, incoming[line], a, b))
                ports += 1
        for i, support in enumerate(MASKS):
            if (at(2+2*i, 512) != Signature(0, support, 0) or
                    at(2+2*i, 1024) != Signature(1 << i, 0, 0)):
                raise ValueError("wrong raw T direction")
            raw += 2
    return dict(branches=list(cases), port_lines=ports, raw_directions=raw)


def certificate(cases=((5, 2), (7, 2), (11, 4))):
    control = _template(5, 2, 'NARROW', alias_retirement=True)[0]
    if not control['violations']:
        raise ValueError("retirement alias was not detected")
    return dict(signature=signature_check(), alias_control=dict(d=5, stride=2, **control),
                audits=[audit(d, h) for d, h in cases])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', nargs=2, type=int, action='append', metavar=('D', 'H'))
    args = parser.parse_args()
    print(json.dumps(certificate(args.case) if args.case else certificate(), indent=2))
