"""Local silent signatures of intact faults in the 35-lap acceptance circuit."""
from collections import defaultdict
from itertools import product
import argparse
import json
import sys

from .walk_circuit import checks
from .walk_dual import forward
from .walk_faults import slab
from .walk_frame_trace import _key_for
from .walk_program import SLOTS
from .walk_syndrome import _plan
from .walk_tip_audit import basis, origin, physical

JOINS = {
    "INIT": ("NARROW",), "NARROW": ("T+Y",),
    "T+Y": ("S+NARROW", "DUMP+NARROW", "S", "DUMP"),
    "S+NARROW": ("T+Y",), "DUMP+NARROW": ("T+Y",),
    "S": ("CHECK",), "DUMP": ("CHECK",),
    "CHECK": ("WAIT_OUT",), "WAIT_OUT": ("ACCEPT",), "ACCEPT": ("PARK",),
    "PARK": (),
}


def layout(d, name):
    if name == "PARK":
        port = tuple(sorted(checks(d)))
        return port, (), [port] * d
    plan = _plan(d, *_key_for(name))
    rows = [[label[2] for label in row.labels] for row in plan.rounds]
    if name == "T+Y":
        a = origin(d)
        rows[0] = list(plan.incoming) + [
            q for q, (b, support) in sorted(checks(d, offset=a).items())
            if all(basis("inclusive", x-a, y) == b for x, y in support)
        ]
    return plan.incoming, plan.outgoing, rows


def windows(t, x, y, h, width):
    """Cubes of 2h bins spaced every h, wrapping the lab column on the tape."""
    if width % h:
        raise ValueError("stride must divide the half circumference")
    i, j, k = t//h, (x//2)//h, (y//2)//h
    return frozenset(product((i-1, i), ((j-1) % (width//h), j % (width//h)), (k-1, k)))


class Span:
    """Span of (H,L) in one window. Syndrome pivots precede label pivots."""
    def __init__(self):
        self.pivots = {}
        self.silent = {}

    def add(self, hits, label):
        while hits:
            p = min(hits)
            item = self.pivots.get(p)
            if item is None:
                self.pivots[p] = hits, label
                return
            hits = hits ^ item[0]
            label ^= item[1]
        while label:
            p = label.bit_length()
            if p not in self.silent:
                self.silent[p] = label
                return
            label ^= self.silent[p]


def classify(labels, before, name, early):
    """Use only genuine redundancies in the *realized* instrument."""
    if before == "INIT" and name == "NARROW" and all(m < 32 for m in labels):
        return "initial_X"
    if name in ("S", "S+NARROW"):
        both = 1024 | (512 if name == "S" else 256)
        if labels == [both]:
            return "S_byproduct"
    if name == "T+Y" and early and all(m & ~1536 == 0 for m in labels):
        return "raw_input"
    return "unexplained"


def inspect(boxes, d, h, name, before=None):
    width = SLOTS*(d+1)
    exceptions = []
    for (i, j, k), span in sorted(boxes.items()):
        if not span.silent:
            continue
        labels = sorted(span.silent.values())
        seed = origin(d)//2
        dx = min(abs((j*h + a - seed + width//2) % width - width//2) for a in range(2*h))
        kind = classify(labels, before, name, -1 <= i <= 1)
        entry = dict(start=[i*h, j*h, k*h], basis=labels, kind=kind)
        if kind == "raw_input":
            # Report the actual spatial extent. Do not assume a tip radius.
            entry["distance_to_seed"] = max(dx, k*h, -(k+2)*h+1, 0)
        exceptions.append(entry)
    return dict(windows=len(boxes), nontrivial=exceptions,
                violations=sum(e["kind"] == "unexplained" for e in exceptions))


def analyze(d, h, name):
    incoming, outgoing, rows = layout(d, name)
    if tuple(rows[0][:len(incoming)]) != incoming:
        raise ValueError("port order")
    width = SLOTS*(d+1)
    c = (physical(d, True, "inclusive") if name == "T+Y"
         else slab(d, _key_for(name), 0.001, 0.0001))
    last = incoming if name == "PARK" else outgoing
    places = [windows(t, x, y, h, width) for t, row in enumerate([*rows, last]) for x, y in row]
    if len(places) != c.num_detectors:
        raise ValueError("detector geometry")
    n = len(places) - len(last)
    boxes = defaultdict(Span)
    silent = set()
    total = covered = 0
    dem = c.detector_error_model(decompose_errors=False)
    for line in str(dem).splitlines():
        if not line.startswith("error("):
            continue
        terms = line.split()[1:]
        if "^" in terms:
            raise ValueError("decomposed mechanism")
        total += 1
        label = sum(1 << int(x[1:]) for x in terms if x.startswith("L"))
        hits = frozenset(int(x[1:]) for x in terms if x.startswith("D"))
        if not hits:
            if label:
                silent.add(label)
            continue
        common = None
        for u in hits:
            common = places[u] if common is None else common & places[u]
        if common:
            covered += 1
        for box in common:
            boxes[box].add(hits, label)
    result = inspect(boxes, d, h, name)
    result.update(template=name, detectors=len(places), mechanisms=total,
                  nonempty_in_cover=covered, detector_free=sorted(silent))
    if silent and (name != "T+Y" or any(m & ~1536 for m in silent)):
        result["violations"] += 1
    head = {b: a for b, a in boxes.items() if b[0] in (-1, 0)}
    tail = {(i-len(rows)//h,j,k): a for (i,j,k), a in boxes.items()
            if outgoing and i >= len(rows)//h-1}
    return result, (incoming, head), (outgoing, tail, n)


def join(d, h, name, next_name, a, b):
    if a[0] != b[0] or not a[0]:
        raise ValueError("incompatible templates")
    boxes = defaultdict(Span)
    for side, old in ((a[1], True), (b[1], False)):
        for box, space in side.items():
            out = boxes[box]
            for hits, label in space.pivots.values():
                if old:
                    hits = frozenset(u-a[2] for u in hits)
                    label = forward(label, _key_for(next_name)[0])
                out.add(hits, label)
            for label in space.silent.values():
                out.add(frozenset(), forward(label, _key_for(next_name)[0]) if old else label)
    return dict(pair=[name, next_name], **inspect(boxes, d, h, next_name, name))


def audit(d, h, verbose=False):
    summaries, heads, tails = [], {}, {}
    for name in JOINS:
        data, heads[name], tails[name] = analyze(d, h, name)
        summaries.append(data)
        if verbose:
            print(d, name, data["violations"], "violations", len(data["nontrivial"]),
                  "nontrivial", data["detector_free"], file=sys.stderr, flush=True)
    joins = [join(d,h,l,r,tails[l],heads[r]) for l in JOINS for r in JOINS[l]]
    return dict(d=d, stride=h, templates=summaries, joins=joins,
                violations=sum(s["violations"] for s in summaries + joins))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distances", nargs="+", type=int, default=[5,7])
    parser.add_argument("--stride", type=int)
    args = parser.parse_args()
    print(json.dumps([audit(d, args.stride or (1 if d == 5 else 2), True)
                      for d in args.distances], indent=2))
