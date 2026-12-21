"""Inspect the preferred matching graph or test the constructive alternative."""

import argparse
import json

from .walk_lake_source_graph import check_graph, reference_matching
from .walk_lake_sources import _projected_matching, _support


def audit(d, p=0.001, *, reference=False):
    results = {}
    for k in ("T", "Y"):
        support = _support(d, k)
        graph = (
            reference_matching(*support)
            if reference
            else _projected_matching(d, k, p, p / 10)
        )
        results[k] = check_graph(*support, graph)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("distances", nargs="*", type=int, default=[3, 5, 7, 9, 13])
    parser.add_argument("--p", type=float, default=0.001)
    parser.add_argument("--reference", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            {d: audit(d, args.p, reference=args.reference) for d in args.distances},
            indent=2,
        )
    )
