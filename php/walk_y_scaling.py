"""Scalable extrapolation of the Gidney Y launch. Theory/audit variant.

Mask source: C. Gidney, Data for "Inplace Access to the Surface Code Y
Basis", https://doi.org/10.5281/zenodo.7487893 (CC BY 4.0,
https://creativecommons.org/licenses/by/4.0/). Derive local update classes
from the two packaged distances 5 and 7. Extrapolate to larger squares,
rebuild the detector bases by coordinates and verify the local flows.
"""

import argparse
from collections import Counter
from functools import lru_cache
import json

from .walk_circuit import checks, data_sites
from .walk_source import Source, source


def _class(d, q):
    x, y = q
    return ((x+y) % 4, x % 2, *(min(t, 2) for t in (x, y, 2*d-x, 2*d-y)),
            max(-3, min(3, x+y-2*d)))


@lru_cache(maxsize=1)
def _lookup():
    """Each odd site owns its CZ instructions, stored as displacement pairs."""
    table = {}
    for d in (5, 7):
        src = source(d)
        rows = {p: [None]*23 for p in src.footprint}
        for k, layer in enumerate(src.layers[-23:]):
            for op, p, *rest in layer:
                if op == "CZ":
                    q, = rest
                    if q[0] % 2:
                        p, q = q, p
                    op = (q[0]-p[0], q[1]-p[1])
                rows[p][k] = op
        for p, row in rows.items():
            if table.setdefault(_class(d, p), tuple(row)) != tuple(row):
                raise ValueError("conflicting launch masks")
    return table


def _old(d, q):
    """Final records giving the old syndrome, and their sign bit."""
    x, y = q
    s = x+y-2*d
    if s == 0:
        return 1, (q, (x, y+2))
    if s < 0 or max(x, y) == 2*d:
        return int(s == 2), (q,)
    return int(s == 2), ((x, y+2) if (x+y) % 4 else (x+2, y),)


def _new(d, q):
    """Final records giving the output patch check."""
    x, y = q
    if x == 2*d-2 and (x+y) % 4:
        return q, (2*d, y)
    if y == 2*d-2 and (x+y) % 4 == 0:
        return q, (x, 2*d)
    return (q,)


def _masks(d):
    all_sites = data_sites(d) | {(x, y) for x in range(0, 2*d+1, 2)
                                 for y in range(0, 2*d+1, 2)
                                 if (x or y % 4 == 2 and y < 2*d)
                                 and (y or x % 4 == 0) and (x, y) != (2*d, 2*d)}
    layers = [set() for _ in range(23)]
    for p in all_sites:
        for k, op in enumerate(_lookup()[_class(d, p)]):
            if isinstance(op, tuple):
                layers[k].add(("CZ", p, (p[0]+op[0], p[1]+op[1])))
            elif op:
                layers[k].add((op, p))
    first = [layer.copy() for layer in layers[:10]]
    for x, y in data_sites(d) - {(1, 2*d-1)}:
        first[0].add(("R", (x,y)))
        if x > y:
            first[1] ^= {("H", (x,y))}
            if x == 2*d-1 and y % 4 == 3:
                first[1].remove(("H", (x,y)))
                first[3].remove(("H", (x,y)))

    def order(layer, transition=False):
        def key(gate):
            if gate[0] != "M":
                return 0, gate
            x, y = gate[1]
            group = 1 if (x+y) % 4 == 2 else 2
            if transition:
                group = 0 if x == 2*d else 2 if y == 2*d else group
            return group, -x, y

        return tuple(sorted(layer, key=key))

    return (frozenset(all_sites), tuple(map(order, first)), tuple(map(order, layers[:10])),
            tuple(order(l, True) for l in layers[10:]))


def launch(d):
    if d < 3 or d % 2 != 1:
        raise ValueError("need odd d >= 3")
    if d == 3:
        return source(d)
    footprint, first, repeat, final = _masks(d)
    n = d*d-1
    m = (d//2 + 1)*n
    pre = {p: j for j, (_, p) in enumerate(first[-1])}
    post = {p: m+j for j, (_, p) in enumerate(final[-2])}
    detectors = []
    for p in sorted(pre, key=lambda v: (v[0], -v[1])):
        x, y = p
        if (y > x if (x+y) % 4 else x > y):
            detectors.append((0, (pre[p],)))
    for t in range(d//2):
        for p in sorted(pre, key=lambda v: (v[0], -v[1])):
            i = pre[p] + t*n
            detectors.append((0, (i, i+n)))
    for p in sorted(pre, key=lambda v: (v[0], -v[1])):
        s, terms = _old(d, p)
        detectors.append((s, (m-n+pre[p], *(post[q] for q in terms))))
    new = {p: tuple(sorted(post[q] for q in _new(d, p))) for p in checks(d)}
    y = tuple(j for p, j in post.items() if sum(p) <= 2*d)
    return Source(((),)*(7*d-6) + first + repeat*(d//2) + final, y, new,
                  tuple(detectors), m+len(post), footprint)


def compare(s, ref):
    """Ignore order of disjoint gates, preserving actual record identities."""
    def canonical(layer):
        return sorted((op, *sorted(qs)) for op, *qs in layer)

    if s.footprint != ref.footprint or len(s.layers) != len(ref.layers):
        raise ValueError("geometry mismatch")
    for k, (a, b) in enumerate(zip(s.layers, ref.layers, strict=True)):
        if canonical(a) != canonical(b):
            raise ValueError((k, "layer mismatch", set(canonical(a)) ^ set(canonical(b))))
        if [g for g in a if g[0] == "M"] != [g for g in b if g[0] == "M"]:
            raise ValueError((k, "record mismatch"))
    if s.sign != ref.sign or s.checks != ref.checks or s.num_measurements != ref.num_measurements:
        raise ValueError(("sign mismatch", set(s.sign) ^ set(ref.sign),
                          set(s.checks.items()) ^ set(ref.checks.items())))
    if s.detectors != ref.detectors:
        raise ValueError(("detector mismatch", set(s.detectors) ^ set(ref.detectors)))


@lru_cache(maxsize=None)
def _image(op, word, reverse):
    """One small Clifford conjugation in Stim's I X Y Z order."""
    import stim

    table = stim.Tableau.from_named_gate(op)
    result = (table.inverse() if reverse else table)(stim.PauliString(word))
    return int(result.sign == -1), tuple(result)


def _unitary(layers):
    result = []
    for layer in layers:
        links = {}
        for op, *qs in layer:
            for p in qs:
                if p in links:
                    raise ValueError("concurrent gate conflict")
                links[p] = (op, tuple(qs))
        result.append(links)
    if {g for g, _ in result[0].values()} != {"R"}:
        raise ValueError("invalid fresh reset layer")
    return result


def _conjugate(unitary, paulis, reverse=True):
    state = paulis.copy()
    sign = 0
    for layer in reversed(unitary) if reverse else unitary:
        active = {layer[q] for q in state if q in layer}
        for op, qs in active:
            if op in ("R", "M"):
                continue
            flip, image = _image(op, tuple(state.pop(q, 0) for q in qs), reverse)
            sign ^= flip
            state.update((q, b) for q, b in zip(qs, image, strict=True) if b)
    return sign, state


def _flow(unitary, post, records, pre=None, negative=0):
    """Check a signed identity by conjugating its data and readout product."""
    sign, state = _conjugate(unitary, {**post, **dict.fromkeys(records, 3)})
    for q in unitary[0].keys() & state.keys():
        if state.pop(q) != 3:
            raise ValueError("X or Y on a reset")
    if state != (pre or {}) or sign != negative:
        raise ValueError((records, "mismatched logical flow", sign, state, pre))


def verify(d):
    """Local template identities, plus the phase of the global Y product."""
    if d < 5 or not d % 2:
        raise ValueError("the scalable templates start at d=5")
    footprint, first, repeat, final = _masks(d)
    if any(k[:-1] == t[:-1] and v[:10] != w[:10]
           for k, v in _lookup().items() for t, w in _lookup().items()):
        raise ValueError("unexpected ordinary dependence on the anti-diagonal")
    old = {p for _, p in repeat[-1]}
    new = {p for _, p in final[-2]}
    noncorners = {(a, b) for a in range(d+1) for b in range(d+1)
                  if 0 < a < d or 0 < b < d}
    expected_old = {(2*a, 2*b) for a, b in noncorners
                    if ((a != 0 and b != d) or (a+b) % 2 == 1)
                    and ((b != 0 and a != d) or (a+b) % 2 == 0)}
    expected_new = {(2*a, 2*b) for a, b in noncorners
                    if (a != 0 or b % 2) and (b != 0 or a % 2 == 0)}
    if old != expected_old or new != expected_new:
        raise ValueError("wrong old or new check geometry")
    old_data = data_sites(d) - {(1, 2*d-1)}
    data = data_sites(d)
    if any(g != "M" for g, _ in first[-1] + repeat[-1] + final[-2]):
        raise ValueError("incorrect measurement layer")
    if first[-1] != repeat[-1]:
        raise ValueError("different first measurement order")
    if Counter(v for q in old for v in _old(d,q)[1]) != Counter(new):
        raise ValueError("the incoming measurement groups do not partition the meters")
    if Counter(v for q in checks(d) for v in _new(d,q)) != Counter(new):
        raise ValueError("the outgoing measurement groups do not partition the meters")
    diagonal = {q for q in old if sum(q) == 2*d}
    if diagonal != {(2*i, 2*d-2*i) for i in range(1,d)}:
        raise ValueError("incorrect diagonal")
    for p in diagonal:
        a, b = _old(d,p)[1]
        if a != p or a not in _new(d,a) or b not in _new(d,b):
            raise ValueError("diagonal measurement pair is misplaced")
    first, repeat, final = map(_unitary, (first, repeat, final))

    for layers, before, after, meters in ((first, set(), old_data, old),
                                          (repeat, old_data, old_data, old),
                                          (final, old_data, data, new)):
        if before & set(layers[0]) or before | set(layers[0]) != after | meters:
            raise ValueError("bad preparation footprint")
        if {q for l in layers for q, (g, _) in l.items() if g == "M"} != meters:
            raise ValueError("wrong meter set")
        if any(g == "R" or g == "M" and i != (11 if layers is final else 9)
               for i, l in enumerate(layers) if i for g, _ in l.values()):
            raise ValueError("interleaved reset or measurement")
        if not all(set(l) <= after | meters for l in layers):
            raise ValueError("gate outside patch")
        if any(abs(q[0]-p[0]) != 1 or abs(q[1]-p[1]) != 1
               for l in layers for g, (p,*rest) in l.values() if g == "CZ" for q in rest):
            raise ValueError("nonlocal CZ")
    if footprint != data | new or set(final[-1]) - data:
        raise ValueError("bad transition footprint")

    incidence = Counter()
    for x, y in old:
        q = x, y
        check = {(x+i, y+j): 3 if (x+y) % 4 else 1 for i in (-1,1) for j in (-1,1)
                 if (x+i, y+j) in old_data}
        incidence.update(check.items())
        _flow(first, check, [q])
        if (y > x if (x+y) % 4 else x > y):
            _flow(first, {}, [q])
        _flow(repeat, {}, [q], check)
        _flow(repeat, check, [q])
        bit, records = _old(d, q)
        _flow(final, {}, records, check, bit)

    if max(incidence.values()) > 2:
        raise ValueError("old single-Pauli component hits more than two checks")
    for p in old_data:
        for a in (1, 3):
            _, err = _conjugate(repeat, {p:a}, reverse=False)
            if {q:b for q,b in err.items() if q in old_data} != {p:a}:
                raise ValueError("old Pauli changes support across ordinary round")

    for p, (basis, support) in checks(d).items():
        _flow(final, dict.fromkeys(support, 1 if basis == "X" else 3), _new(d,p))
    y = {(x, j): 2 if x == j == 1 else 1 if j == 1 else 3
         for x, j in data if x == 1 or j == 1}
    _flow(final, y, [q for q in new if sum(q) <= 2*d])
    return dict(d=d, old=len(old), final=len(new), data=len(data),
                independent_pairs=len(diagonal), maximum_incidence=max(incidence.values()))


def compare_archive(path):
    """Check gates, measurement order and signed parities against the pinned archive."""
    from zipfile import ZipFile
    from .walk_source import _compile
    from .walk_y import read_archive

    with ZipFile(read_archive(path)) as archive:
        for d in range(3, 18, 2):
            item = _compile(archive, d)
            sites = list(map(tuple, item["sites"]))

            def layer(groups):
                for op, *indices in groups:
                    step = 2 if op == "CZ" else 1
                    for k in range(0, len(indices), step):
                        yield (op, *(sites[j] for j in indices[k:k+step]))

            start, mid, end = item["layers"]
            layers = tuple(tuple(layer(row)) for row in start + mid*(d//2) + end)
            a, b, c = item["detectors"]
            records = [(s, [j+t*(d*d-1) for j in row]) for t in range(d//2) for s, row in b]
            expected = Source(
                ((),)*(7*d-6) + layers,
                tuple(item["sign"]),
                {(x, y): tuple(ms) for x,y,ms in item["checks"]},
                tuple((s, tuple(ms)) for s, ms in a + records + c),
                sum(g[0] == "M" for row in layers for g in row),
                frozenset(sites),
            )
            compare(launch(d), expected)
            yield d


def certificate():
    """The all-distance reduction uses the last three consecutive odd sizes."""
    result = [verify(d) for d in range(5, 40, 2)]
    for d in (3,5,7):
        compare(launch(d), source(d))
    return dict(mask_classes=len(_lookup()), local_clip=18, polynomial_checks=[33,35,37],
                bundled_matches=[3,5,7], templates=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", help="path to Gidney circuits.zip")
    options = parser.parse_args()
    output = certificate()
    if options.archive:
        output["archive_matches"] = list(compare_archive(options.archive))
    print(json.dumps(output, indent=2))
