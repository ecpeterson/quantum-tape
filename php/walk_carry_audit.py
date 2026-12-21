"""Exhaust low-weight geometry and check the live sign bank for any masks."""

import json
from itertools import combinations

from .walk_carry import Carry, CarryGeometry
from .walk_sequence import single_station
from .walk_surgery import noisy
from .walk_surgery_audit import exhaustive, inspect_tables
from .walk_surgery_trials import verify_signatures


def registers(g):
    """Verify every allowed XOR at every possible retirement time.

    A future sign equals the two running output corrections on its patches.
    Between launch and commitment it has a unique slot. Later deltas must
    leave it untouched. Check both one-sided hints and all priority ties.
    """
    dec = Carry(g)
    hw = dec.compiled
    r = g.ring
    n = len(r.pairs)
    starts = r.starts
    checks = ties = 0

    def check(t, m, b):
        nonlocal checks
        checks += 1
        if m >> n != b >> hw.bank:
            raise ValueError("changed output mask")
        for j, (s, p) in enumerate(zip(starts, r.pairs)):
            if t < s:
                expected = (m >> (n + p) ^ m >> (n + p + 1)) & 1
            elif t < s + dec.lag:
                expected = b >> dec.slot(j) & 1
            else:
                expected = 0
            if m >> j & 1 != expected:
                raise ValueError(("commit disagreement", t, m, b, j))

    for h, row in enumerate(g.slices):
        for v in row.sites:
            check(h, g.gauge[v], hw.gauge[v])
            if v in g.exit:
                check(h + 2, g.exit[v], hw.exit[v])
        # At h+2 an old hit h can take a hint from an endpoint in
        # h-2..h+1. Include even impossible spatial combinations.
        hints = {
            (g.bound[u], hw.bound[u])
            for a in g.slices[max(0, h - 2) : h + 2]
            for u in a.sites
            if u in g.bound
        }
        for m, b in hints:
            check(h + 2, m, b)
        for (a, b), (x, y) in combinations(hints, 2):
            check(h + 2, min(a, x), min(b, y))
            ties += 1
    for t in range(dec.last):
        for lag in dec.stack.lags:
            for i in range(r.slots + 1):
                check(t, g.upper(i, t - lag, t), hw.upper(i, t - lag, t))
    return {
        "d": r.distance,
        "pairs": list(r.pairs),
        "starts": starts,
        "slots": dec.offset,
        "lag": dec.lag,
        "mask_checks": checks,
        "tie_checks": ties,
    }


def pairs():
    for d in (5, 7):
        for gap in (None, 0, single_station(d)):
            for trial in ("ZZ", "XX", "XZ"):
                g = CarryGeometry(d, trial, gap=gap)
                verify_signatures(g, noisy(g.circuit, 0.001))
                yield {
                    "d": d,
                    "trial": trial,
                    "gap": g.ring.gap,
                    **inspect_tables(g),
                    **exhaustive(g),
                }


def banks():
    for d in (5, 7):
        for gap in (None, 0, single_station(d)):
            yield registers(CarryGeometry(d, gap=gap))
        for gap in (0, 1, None):
            yield registers(CarryGeometry(d, pairs=(1, 0, 0, 1, 0, 1, 1, 1, 1, 0), gap=gap))


if __name__ == "__main__":
    print(json.dumps({"banks": list(banks()), "pairs": list(pairs())}, indent=2))
