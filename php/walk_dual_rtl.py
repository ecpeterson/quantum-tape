"""Lower the d=5 continuous factory decoder to a serialized RTL reference.

All templates and both sides of every adaptive branch are compiled before
any reports arrive. A ROM serializes operations on neighboring sites in
the same order as Rolling.push.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

from .walk_dual import MASK, WIDTH, Join, forward
from .walk_lap import name
from .walk_meter_rtl import TEMPLATES
from .walk_noisy import PARK
from .walk_program import BODY
from .walk_surgery import color

D = 5
K = 12 * (D * D - 1)
W = 7 * (2 * D + 2)
ROOT = Path(__file__).resolve().parents[1]
(DEG, UNIT, HINT, REPEAT, PAIR, DEFER, EXIT, UP, WAVE, ABSORB, FINISH) = range(11)


def _word(op, a=0, b=0, m=0):
    if max(a, b) >= 2048 or min(a, b, m) < 0 or m >= 1 << 28:
        raise ValueError("word overflow")
    return (op << 50) | (a << 39) | (b << 28) | m


def _edges(g, t):
    """ROM words touching ages 0, 1, 2."""
    if t < 2:
        return []
    cuts, pos, near, bound = g.cuts, g.pos, g.near, g.bound
    lo, hi = cuts[t - 2], cuts[t + 1]

    def site(a):
        r = pos[a][0]
        return (t - r) * K + a - cuts[r]

    def rank(a, b):
        return color(pos[a], pos[b]) if pos[a] != pos[b] else (0,) * 4

    degree = [_word(DEG, site(a), site(b)) for a in range(lo, hi) for b in near[a] if a < b < hi]
    unit, double, last = [], [], []
    for a in range(lo, cuts[t - 1]):
        floor = g.n if a >= g.n else 0
        exits = []
        two = {}
        for v, m in near[a].items():
            if v < floor:
                continue
            if v < hi and (pos[a], a) < (pos[v], v):
                unit.append((rank(a, v), a, v, m))
            if v in bound:
                exits.append(m ^ bound[v])
            for b, s in near[v].items():
                if lo <= b < hi and b not in near[a] and (pos[a], a) < (pos[b], b):
                    two[b] = min(m ^ s, two.get(b, m ^ s))
        double.extend((rank(a, b), a, b, m) for b, m in two.items())
        if a in bound or exits:
            last.append(_word(EXIT, site(a), 0, bound[a] if a in bound else min(exits)))
        else:
            last.append(_word(UP, site(a)))

    def hint(v, m):
        if pos[v][0] >= g.a.nt + D - 2:
            m = (m >> WIDTH) ^ forward(m & MASK, g.following[0])
        return m

    work = []
    for _, a, b, m in sorted(unit):
        work.append(_word(UNIT, site(a), site(b), m))
        for u, v in ((a, b), (b, a)):
            if u in bound:
                for w, s in near[v].items():
                    if w not in (a, b) and lo <= w < hi:
                        work.append(_word(HINT, site(w), 0, hint(w, bound[u] ^ m ^ s)))
    work.append(_word(REPEAT, m=len(work)))
    for _, a, b, m in sorted(double):
        if a in bound and pos[b][0] != t - 2:
            work.append(_word(DEFER, site(a), site(b), hint(b, bound[a] ^ m)))
        else:
            work.append(_word(PAIR, site(a), site(b), m))
    return degree + work + last


def _waves(g, t):
    """Static first-arrival tree for every site that can be promoted."""
    if t < D:
        return []

    def site(a):
        r = g.pos[a][0]
        return (t - r) * K + a - g.cuts[r]

    out = []
    for a in range(g.cuts[t - D], g.cuts[t - D + 1]):
        if a in g.bound or any(v in g.bound for v in g.near[a]):
            continue
        exit_mask = None
        for b, m, k in g.routes(a, None):
            if exit_mask is None and b in g.bound:
                exit_mask = m ^ g.bound[b]
            if k > D - 2 and exit_mask is not None:
                break
            if k <= D - 2 and a < b < g.cuts[t - 1]:
                out.append(_word(WAVE, site(a), site(b), m))
        if exit_mask is None:
            raise ValueError("no wave exit")
        out.append(_word(ABSORB, site(a), 0, exit_mask))
    return out


def _keys():
    init = ("INIT", False, "")
    body = [(op, False, "") for op in BODY]
    wait = ("WAIT", True, "T")
    check = ("CHECK", False, "")
    tail = ("WAIT", False, "CHECK")
    yield init, body[0]
    yield from zip(body, body[1:] + [wait])
    for s in ("S", "DUMP"):
        gate = (s, False, "")
        yield wait, gate
        yield gate, body[0]
        yield gate, check
    yield check, tail
    for release in ("ACCEPT", "REJECT"):
        gate = (release, False, "")
        yield tail, gate
        yield gate, PARK if release == "ACCEPT" else None


def _number(key):
    return TEMPLATES.index(name(*key)) if key else 63


def lower(target):
    """Deduplicate identical row programs. Dispatch uses measured codes only."""
    target.mkdir(parents=True, exist_ok=True)
    tables, index, words = {}, {}, []
    worst = 0
    for key, following in _keys():
        g = Join(D, key, following)
        if max(b - a for a, b in zip(g.cuts, g.cuts[1:])) > K:
            raise ValueError("detector bus overflow")
        for t in range(0 if key[0] == "INIT" else D, W + D):
            if t < W:
                address = (63, _number(key), t)
            else:
                address = (_number(key), _number(following), t - W)
            if address in index and t < W - D:
                continue
            work = _edges(g, t)
            waves = _waves(g, t)
            body = tuple(work + waves + [_word(FINISH)])
            base = tables.setdefault(body, len(words))
            if base == len(words):
                words.extend(body)
            if base + len(body) >= (1 << 24):
                raise ValueError("ROM overflow")
            # When there is no hit at age two, jump to the wave section.
            entry = (base, base + len(work))
            if index.setdefault(address, entry) != entry:
                raise ValueError(f"premature successor dependence at {address}")
            extra = sum(2 * ((x & MASK) + 1) for x in work if x >> 50 == REPEAT)
            worst = max(worst, 1 + len(body) + extra)
    with (target / "dual.memh").open("w") as f:
        for x in words:
            print(f"{x:014x}", file=f)
    cases = []
    for (prev, op, row), (base, skip) in sorted(index.items()):
        cases.append(
            f"20'h{prev << 14 | op << 8 | row:05x}: begin entry=24'd{base}; wave=24'd{skip}; end"
        )
    meta = dict(
        d=D,
        templates=len({k for k, _ in _keys()}),
        joins=len(list(_keys())),
        rows=len(index),
        programs=len(tables),
        words=len(words),
        word_bits=54,
        max_ticks=worst,
        opcodes=dict(Counter(x >> 50 for x in words)),
    )
    (target / "dual-case.txt").write_text("\n".join(cases))
    (target / "rom.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def emit(target):
    meta = json.loads((target / "rom.json").read_text())
    code = (ROOT / "rtl/walk_dual.sv.in").read_text()
    code = code.replace("@WORDS@", str(meta["words"])).replace(
        "@CASES@", (target / "dual-case.txt").read_text()
    )
    (target / "decoder.sv").write_text(code)
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "build/walk-rtl/dual")
    args = parser.parse_args()
    lower(args.out)
    print(json.dumps(emit(args.out), indent=2))


if __name__ == "__main__":
    main()
