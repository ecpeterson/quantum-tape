"""Finite local identities for the bridge memory. See walking-memory-locality.md.

The four CX layers are taken directly from the circuit generator. The
proposed flows are local formulas, independent of the elimination order.
"""
import json

from .walk_circuit import _template, checks, data_sites, logical_sites


def verify_step(d, s):
    if not __debug__:
        raise RuntimeError("run without -O so that flow assertions are checked")
    v = int(s != 0), s
    layer = _template(d, d, s)
    old = checks(d)
    data = data_sites(d)
    outgoing = {(x + v[0], y + v[1]) for x, y in data}
    extra = layer.reset.keys() - old.keys()
    measurements = {}

    def measure(q, basis):
        assert q not in outgoing and measurements.setdefault(q, basis) == basis

    for pairs in layer.cx:
        used = {q for pair in pairs for q in pair}
        assert len(used) == 2*len(pairs)
        assert all(abs(x-u) == abs(y-w) == 1 for (x, y), (u, w) in pairs)

    def propagate(basis, support):
        word = set(support)
        for pairs in layer.cx:
            if basis == "Z":
                word ^= {c for c, t in pairs if t in word}
            else:
                word ^= {t for c, t in pairs if c in word}
        return word

    for x, y in extra:
        b = layer.reset[x, y]
        assert propagate(b, {(x, y)}) == {(x, y), (x-1, y-s)}
        assert (x, y) in outgoing

    for b in ("Z", "X"):
        # Axis perpendicular to leading edge, and its sign.
        axis, sign = (1, s) if b == "Z" else (0, 1)
        diffs = set()
        for q, (kind, support) in old.items():
            if kind != b:
                continue
            x, y = q
            shifted = x + v[0], y + v[1]
            source = {q}
            contract = {q}
            expand = {q}
            if s:
                n = q[axis] if sign > 0 else 2*d - q[axis]
                if n:
                    contract = {(x-1, y-s)}
                    expand.clear()
                if n < 2*d:
                    expand.add(shifted)
                if n == 2*d:
                    source.add((x+2, y) if b == "Z" else (x, y+2*s))
                elif n == 2*d-2:
                    source.add((x, y+2*s) if b == "Z" else (x+2, y))
            assert all(layer.reset[p] == b for p in source)
            assert source - {q} <= extra
            assert propagate(b, support | {q}) == contract
            moved_support = {(u + v[0], w + v[1]) for u, w in support}
            assert propagate(b, source) == moved_support | expand
            assert contract == layer.contract[q] and expand == layer.expand[shifted]
            for p in contract | expand:
                measure(p, b)
            diffs ^= contract ^ expand

        line = logical_sites(d, b)
        moved_line = {(u + v[0], w + v[1]) for u, w in line}
        add = set()
        if s == -1 and b == "Z":
            add.add((2, 0))
        if s == 1 and b == "X":
            add.add((2*d, 2))
        assert all(layer.reset[p] == b for p in add)
        assert all(p[1-axis] in (1, 2*d-1) for p in diffs)
        obs = {p for p in diffs if p[1-axis] == 1}
        assert propagate(b, line | add) == moved_line | obs
        assert obs == layer.observable[b]
        for p in obs:
            measure(p, b)
    assert measurements == layer.measure
    assert measurements.keys() == (data | layer.reset.keys()) - outgoing
    return len(old)


def certificate():
    distances = list(range(3, 20, 2))
    directions = (0, 1, -1)
    count = sum(verify_step(d, s) for d in distances for s in directions)
    return dict(distances=distances, steps=len(directions)*len(distances),
                checks=count, flows=2*count, observables=2*len(directions)*len(distances))


if __name__ == "__main__":
    print(json.dumps(certificate(), indent=2))
