"""Reproduce the isolated seam and packed NARROW controls at distance 7.

Run python -m php.walk_lake_route_trials > docs/walk-lake-route.json
"""

import json
from collections import Counter
from itertools import islice

import stim

from .walk_lake_faults import reset_chain, reset_chains, single_faults
from .walk_lake_route import batch, geometry
from .walk_lake_seam import Head, decode


def early_cases(head):
    return [case for start in range(4, 9) for case in head.temporal(start)]


def isolated(hold, timers, *, multiplier=2, single_phases=(0, 5), compare_cap=False):
    head = Head(7, hold)
    cases = early_cases(head)
    singles = list(head.signatures.items())
    witness = next(c for c in cases if head.pos[c[0][0]] == (4, 6, 0))
    results = {}
    for mode in ("simultaneous", "early_join", "no_cap", "staged"):
        params = {"timers": timers, "mode": mode, "multiplier": multiplier}

        def check(sample, phase, params=params):
            wrong, busy, reject, cap = decode(head, sample, phase=phase, **params)
            return {
                "phase": phase,
                "wrong_accepted": (wrong & ~reject).bit_count(),
                "pending": busy.bit_count(),
                "rejected": reject.bit_count(),
                "cap": cap.bit_count(),
            }

        trace = []
        decode(head, [witness], phase=5, trace=trace, **params)
        row = {"early": [check(cases, p) for p in range(10)], "trace": trace}
        if mode in ("simultaneous", "staged") or (compare_cap and mode == "no_cap"):
            row["singles"] = [check(singles, p) for p in single_phases]
        results[mode] = row
    return {
        "hold": hold,
        "timers": timers,
        "multiplier": multiplier,
        "early_per_phase": len(cases),
        "projected_singles_per_phase": len(singles),
        "trace": {
            "phase": 5,
            "positions": [head.pos[v] for v in witness[0]],
            "mask": witness[1],
        },
        "results": results,
    }


def packed():
    geo = geometry(7)
    case = reset_chain(7)
    chains = list(reset_chains(7, cross=True))
    index = chains.index(case)
    resets = [(c.hits, c.actual) for c in chains]
    policies = {"direct": False, "one_row": True}

    def check(cases, micro, phase=0):
        w, b, ca = batch(geo, cases, micro=micro, phase=phase)
        counts = {
            "trials": len(cases),
            "wrong": w.bit_count(),
            "pending": b.bit_count(),
        }
        counts.update(
            {f"level_{k}": bits.bit_count() for k, bits in enumerate(ca.reached)}
        )
        return w, counts

    strings = {}
    for name, micro in policies.items():
        rows = []
        for phase in range(10):
            wrong, row = check(resets, micro, phase)
            row.update(phase=phase, witness_wrong=bool(wrong & 1 << index))
            if wrong:
                first = chains[(wrong & -wrong).bit_length() - 1]
                row["example"] = {"positions": first.positions, "mask": first.actual}
            rows.append(row)
        strings[name] = rows
    counts = {name: Counter() for name in policies}
    sizes = Counter()
    source = single_faults(7)
    while chunk := list(islice(source, 8000)):
        sizes.update(len(hits) for hits, _ in chunk)
        for name, micro in policies.items():
            _, row = check(chunk, micro)
            counts[name].update(row)
    return {
        "detectors": len(geo.site),
        "components": geo.components,
        "colors": geo.ncolors,
        "witness": {
            "hits": case.hits,
            "positions": case.positions,
            "mask": case.actual,
        },
        "reset_strings": strings,
        "single_phase": 0,
        "single_sizes": sizes,
        "singles": counts,
    }


def main():
    report = {
        "distance": 7,
        "stim": stim.__version__,
        "packed": packed(),
        "isolated": [
            isolated(140, (10, 20, 40)),
            isolated(42, (3, 6, 12), single_phases=range(10), compare_cap=True),
            isolated(28, (2, 4, 8)),
            isolated(7, (1, 2, 4), multiplier=1),
        ],
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
