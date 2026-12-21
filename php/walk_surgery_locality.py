"""Local flow check for the six physical layers of walking surgery.

The assertions use direct CSS conjugation on the generated CX layers.
The all-size reduction and the dual fault substitution are explained in
docs/walking-surgery-locality.md.
"""
from collections import Counter
from functools import reduce
from operator import xor
import json

from .walk_circuit import _template, checks, data_sites


def _parity(terms):
    return reduce(xor, terms, frozenset())


def _translate(points, v):
    return frozenset((x + v[0], y + v[1]) for x, y in points)


def lines(h, w, b):
    """Order representatives from the top (X) or left (Z)."""
    if b == "X":
        for y in range(1, 2*h, 2):
            yield frozenset((x, y) for x in range(1, 2*w, 2))
    else:
        for x in range(1, 2*w, 2):
            yield frozenset((x, y) for y in range(1, 2*h, 2))


def verify_step(h, w, s):
    """All local stabilizer, thin logical and dual identities on a rectangle."""
    if not __debug__:
        raise RuntimeError("Run without -O so the flow assertions are active.")
    layer = _template(h, w, s)
    v = int(s != 0), s
    data = data_sites(h, width=w)
    moved = _translate(data, v)
    old = checks(h, width=w)
    extra = layer.reset.keys() - old.keys()
    assert extra == moved - data - old.keys()
    assert all(layer.reset[q] == b for q, (b, _) in old.items())
    active = data | layer.reset.keys()
    assert layer.measure.keys() == active - moved
    assert len(layer.cx) == 4
    for pairs in layer.cx:
        assert len({q for p in pairs for q in p}) == 2*len(pairs)
        for q, r in pairs:
            assert q in active and r in active
            assert abs(q[0]-r[0]) == abs(q[1]-r[1]) == 1
    expected = {}
    for x, y in active - moved:
        if (x, y) in data:
            b = "X" if (x+y-1-s) % 4 else "Z"
        else:
            b = old[x, y][0]
        expected[x, y] = b
    assert expected == layer.measure

    totals = Counter(templates=1, checks=len(old), extra_resets=len(extra))
    for b in ("X", "Z"):
        spread = [dict(pairs if b == "X" else ((t, c) for c, t in pairs))
                  for pairs in layer.cx]

        def conjugate(support):
            result = frozenset(support)
            for across in spread:
                result ^= {across[u] for u in result if u in across}
            return result

        measured = {q for q, k in expected.items() if b == k}
        extra_b = {q for q in extra if layer.reset[q] == b}
        for x, y in extra_b:
            assert conjugate({(x, y)}) == {(x, y), (x-1, y-s)}
        check_delta = {}
        c_degree, e_degree, b_degree = Counter(), Counter(), Counter()
        for q, (kind, support) in old.items():
            if kind != b:
                continue
            x, y = q
            out_q = x+v[0], y+v[1]
            reset = {q}
            contract = {q}
            expand = {q}
            if s:
                # Nominal distance along the axis from the trailing side.
                span = 2*(h if b == "Z" else w)
                depth = (y if s > 0 else span-y) if b == "Z" else x
                if depth:
                    contract = {(x-1, y-s)}
                    expand.clear()
                if depth < span:
                    expand.add(out_q)
                along = (x, y+2*s) if b == "Z" else (x+2, y)
                transverse = (x+2, y) if b == "Z" else (x, y+2*s)
                if depth == span:
                    reset.add(transverse)
                if depth == span-2:
                    reset.add(along)
            assert reset - {q} <= extra_b
            assert conjugate(support | {q}) == contract
            assert conjugate(reset) == _translate(support, v) | expand
            assert contract == layer.contract[q] and expand == layer.expand[out_q]
            assert contract | expand <= measured
            c_degree.update(contract)
            e_degree.update(expand)
            b_degree.update(support)
            # One equality as sets proves the dual rule for every record.
            check_delta[q] = contract ^ expand
            assert check_delta[q] == support & measured
            totals["dual_check_rows"] += 1

        # Separate fake fault columns before combining a physical mechanism.
        for p in measured:
            assert c_degree[p] <= 1 and e_degree[p] <= 1
            totals[f"departures_degree_{c_degree[p]+e_degree[p]}"] += 1
        for p in data:
            assert b_degree[p] in (1, 2)
            totals[f"data_degree_{b_degree[p]}"] += 1

        previous = None
        for i, line in enumerate(lines(h, w, b)):
            translated = _translate(line, v)
            update = measured & line
            assert conjugate(line | (translated & extra_b)) == translated | update
            if i == 0:
                assert update == layer.observable[b]
            if b == "Z" and w == 2*h+1 and i == h+1:
                assert update == layer.observable["ZR"]
            if previous is not None:
                strip = [q for q in check_delta if q[int(b == "X")] == 2*i]
                assert _parity(old[q][1] for q in strip) == previous ^ line
                assert _parity(check_delta[q] for q in strip) == (previous ^ line) & measured
                totals["strip_identities"] += 1
            previous = line
            totals["thin_flows"] += 1
    return totals


def verify_seam(d, b):
    """Check both rectangular join directions and every split line."""
    if not __debug__:
        raise RuntimeError("Run without -O so the flow assertions are active.")
    vertical = b == "X"
    h, w = (2*d+1, d) if vertical else (d, 2*d+1)
    v = (0, 2*d+2) if vertical else (2*d+2, 0)
    a = checks(d)
    other = {(x+v[0], y+v[1]): (kind, _translate(s, v)) for (x, y), (kind, s) in a.items()}
    joined = checks(h, width=w)
    separate = a | other
    strip = data_sites(h, width=w) - data_sites(d) - _translate(data_sites(d), v)
    assert len(strip) == d
    seam = joined.keys() - separate.keys()
    assert len(seam) == d+1
    assert all(joined[q][0] == b for q in seam)
    old_lines = list(lines(d, d, b))
    assert _parity(joined[q][1] for q in seam) == old_lines[-1] ^ _translate(old_lines[0], v)
    split_degree = Counter()
    for q, (kind, support) in separate.items():
        enlarged = joined[q][1]
        assert joined[q][0] == kind and enlarged - strip == support
        assert len(enlarged & strip) in ((0,) if kind == b else (0, 2))
        split_degree.update(enlarged & strip)
    assert sorted(split_degree[p] for p in strip) == [1, 1] + [2]*(d-2)
    dual = "Z" if vertical else "X"
    hits = []
    for l, m in zip(lines(d, d, dual), lines(h, w, dual), strict=True):
        assert m - strip == l | _translate(l, v)
        p, = m & strip
        hits.append(p)
    assert set(hits) == strip
    return Counter(joins=1, seam_births=len(seam), split_lines=len(hits))


def certificate():
    dims = list(range(3, 20, 2))
    total = Counter()
    for h in dims:
        for w in dims:
            for s in (-1, 0, 1):
                total.update(verify_step(h, w, s))
        for b in ("X", "Z"):
            total.update(verify_seam(h, b))
    return dict(dimensions=dims, directions=[-1, 0, 1], **total)


if __name__ == "__main__":
    print(json.dumps(certificate(), indent=2))
