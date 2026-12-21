"""Replay single signatures and all potentially interacting pairs."""

import json
from collections import defaultdict

from .walk_surgery import Front, Geometry, flip


def replay(g, start, a, b=None, debug=False):
    """Lanes with first fault in a, second in b (b includes a as prefix)."""
    words = {}
    truth = [0] * g.n
    for k, (vs, mask) in enumerate(a if b is None else b):
        for v in vs:
            words[v] = words.get(v, 0) | (1 << k)
        flip(truth, mask, 1 << k)
    lanes = len(a)
    if b is not None:
        n = ((len(b) + 7) // 8) * 8
        low = (1 << len(b)) - 1
        upper = sum(((low >> i) << i) << (n * i) for i in range(len(a)))
        lanes = upper.bit_count()

        def expand(w):
            rows = sum(1 << (i * n) for i in range(len(a)) if (w >> i) & 1)
            repeat = int.from_bytes(w.to_bytes(n // 8, "little") * len(a), "little")
            return (((rows << n) - rows) ^ repeat) & upper

        words = {v: expand(w) for v, w in words.items()}
        truth = list(map(expand, truth))
    front = Front(g)
    for t in range(start, min(start + (3 if b is None else 5), g.nt + 2)):
        sites = g.slices[t].sites if t < g.nt else ()
        front.push(t, {v: words[v] for v in sites if v in words})
    if front.q or front.hints:
        raise ValueError("stale hits")
    errors = 0
    for pred, actual in zip(front.pred, truth):
        errors |= pred ^ actual
    wrong = errors & ~front.promoted
    if debug and (wrong or front.promoted):
        f = wrong or front.promoted
        first = (f & -f).bit_length() - 1
        i, j = divmod(first, n) if b else (first, None)
        print(
            "wrong" if wrong else "promoted",
            start,
            [[g.pos[v] for v in vs] for vs, m in ([a[i], b[j]] if b else [a[i]])],
        )
    return lanes, wrong.bit_count(), front.promoted.bit_count()


def exhaustive(g, debug=False):
    by_t = defaultdict(list)
    for vs, m in g.signatures.items():
        by_t[min(g.pos[v][0] for v in vs)].append((vs, m))

    def run(pair):
        ls = bad = up = 0
        for t in range(g.nt):
            a = by_t[t]
            if not a:
                continue
            b = a + by_t[t + 1] + by_t[t + 2] if pair else None
            n, x, y = replay(g, t, a, b, debug)
            ls += n
            bad += x
            up += y
        return {"trials": ls, "wrong": bad, "promoted": up}

    single = run(False)
    if single["wrong"] or single["promoted"]:
        raise ValueError(single)
    n = single["trials"]
    return {
        "singles": single,
        "near_pairs": run(True),
        "all_pairs_with_repetition": n * (n + 1) // 2,
    }


def inspect_tables(g):
    sizes = []
    for attr in ["unit", "double"]:
        colors = set()
        for row in g.slices:
            by_color = defaultdict(set)
            for c, a, b in getattr(row, attr):
                if a in by_color[c] or b in by_color[c]:
                    raise ValueError("conflicting uses of detector")
                by_color[c].update((a, b))
            colors.update(by_color)
        sizes.append(len(colors))
    return {
        "unit_colors": sizes[0],
        "double_colors": sizes[1],
        "max_degree": max(map(len, g.adj.values())),
    }


def report(d):
    checks = {}
    for name in ["live", "ZZ", "XX", "XZ"]:
        g = Geometry(d, name)
        checks[name] = {**inspect_tables(g), **exhaustive(g)}
    return {"distance": d, "checks": checks}


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "coverage": "Ring active pair. Each trial uses its own projected signatures and signs. Include repeated edges. A silent signature reduces to a single. Enumerate all pairs with start gap <= 2. Disjoint start windows follow by single clearance.",
                "results": [report(d) for d in (5, 7, 9)],
            },
            indent=2,
        )
    )
