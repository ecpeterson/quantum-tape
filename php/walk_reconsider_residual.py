"""Minimize remaining d=7 walking failures on the same single-sector sample."""

import json
from collections import Counter, defaultdict
from itertools import combinations

import numpy as np
import pymatching

from .walk_dual import Join, Rolling
from .walk_dual_witness import WAIT, _projection
from .walk_reconsider import Reconsider


def _probe(table, rows, bit, steps=8):
    """Run the same compiled decoder on a batch of sorted detector lists."""
    n = len(rows)
    hits = np.concatenate(rows).astype(np.int32)
    offsets = np.cumsum([0] + list(map(len, rows)), dtype=np.int32)
    answer = np.zeros((n, 5), np.uint64)
    kept = np.empty(n + len(hits), np.int32)
    stats = np.zeros(16, np.int64)
    table.fn.slide(
        table.ptr,
        n,
        offsets.ctypes.data,
        hits.ctypes.data,
        steps,
        3,
        2,
        answer.ctypes.data,
        stats.ctypes.data,
        kept.ctypes.data,
        table.cuts.ctypes.data,
        table.nt,
        7,
        1,
    )
    if kept[offsets[:-1] + np.arange(n)].any():
        raise ValueError("unexpected live tail")
    return (answer[:, 0] >> bit) & 1


def _apply(parts):
    hits = set()
    actual = 0
    for vs, m in parts:
        hits.symmetric_difference_update(vs)
        actual ^= m
    return sorted(hits), actual


def _reduce(table, bit, parts):
    while len(parts) > 1:
        tests = [parts[:j] + parts[j + 1 :] for j in range(len(parts))]
        dets, obs = zip(*map(_apply, tests), strict=True)
        wrong = np.flatnonzero(_probe(table, dets, bit) != obs)
        if not len(wrong):
            break
        parts = tests[wrong[0]]
    # Test all proper subsets on these small residuals.
    subsets = [s for i in range(len(parts)) for s in combinations(parts, i)]
    dets, obs = zip(*map(_apply, subsets), strict=True)
    bad = np.flatnonzero(_probe(table, dets, bit) != obs)
    if len(bad):
        return subsets[bad[0]]
    return parts


def _challenge(g, table, small, bounded, bit, sigs):
    """All weight-three subsets of length-seven strings starting at round 50."""
    axis = 1 + int(bit == 5)
    starts, ends = [], set()
    links = defaultdict(list)
    for v, mask in sigs:
        if len(v) == 1:
            if mask and g.pos[v[0]][0] == 50:
                starts.append(v[0])
            if not mask:
                ends.add(v[0])
        else:
            a, b = sorted(v, key=lambda x: g.pos[x][axis])
            if g.pos[b][axis] == g.pos[a][axis] + 1:
                links[a].append(b)
    paths = [(v,) for v in starts]
    for _ in range(5):
        paths = [(*p, v) for p in paths for v in links[p[-1]]]
    patterns = {}
    for path in paths:
        if path[-1] not in ends:
            raise ValueError("no terminating edge")
        chain = [((path[0],), 1)] + [(pair, 0) for pair in zip(path, path[1:])] + [((path[-1],), 0)]
        for subset in combinations(chain, 3):
            dets, expected = _apply(subset)
            if patterns.setdefault(tuple(dets), expected) != expected:
                raise ValueError("ambiguous triple")
    rows = list(patterns)
    truth = np.asarray(list(patterns.values()))
    failures = {}
    for steps in (8, 16, 24, 32):
        wrong = _probe(table, rows, bit, steps) != truth
        failures[steps] = int(wrong.sum())
    planes = defaultdict(int)
    for i, row in enumerate(rows):
        for v in row:
            planes[v] |= 1 << i
    line = Rolling(g, Counter())
    line.advance(planes)
    failure_mask = line.pred[bit] ^ int.from_bytes(
        np.packbits(truth.astype(np.uint8), bitorder="little"), "little"
    )
    return dict(
        bit=bit,
        chains=len(paths),
        distinct=len(patterns),
        rolling_wrong=failure_mask.bit_count(),
        wrong_by_steps=failures,
        wrong_six=int((_probe(small, rows, bit) != truth).sum()),
        wrong_bounded=int((_probe(bounded, rows, bit) != truth).sum()),
    )


def trial(shots=25000):
    g = Join(7, WAIT, WAIT)
    table = Reconsider(7, 0.001, 0.0001, 0).make_decoder(WAIT, WAIT)
    small = Reconsider(7, 0.001, 0.0001, 0, six=True).make_decoder(WAIT, WAIT)
    bounded = Reconsider(7, 0.001, 0.0001, 0, six=True, weighted="bounded").make_decoder(WAIT, WAIT)
    result = []
    challenge = []
    counts = Counter()
    exact = Counter()
    narrow = Counter()
    for bit in (0, 5):
        dem, ids, sigs = _projection(g, bit)
        challenge.append(_challenge(g, table, small, bounded, bit, sigs))
        sampler = dem.compile_sampler(seed=70000 + bit)
        matcher = pymatching.Matching.from_detector_error_model(dem)
        for start in range(0, shots, 10000):
            ds, obs, edges = sampler.sample(
                min(shots - start, 10000), return_errors=True, bit_packed=True
            )
            rows, cols = np.unpackbits(ds, axis=1, bitorder="little", count=len(ids)).nonzero()
            hits = np.split(
                np.asarray(ids, np.int32)[cols],
                np.cumsum(np.bincount(rows, minlength=len(ds)))[:-1],
            )
            bad = _probe(table, hits, bit) != obs[:, 0]
            longer = _probe(table, hits, bit, 16) != obs[:, 0]
            counts["wrong"] += int(longer.sum())
            counts["fixed"] += int((bad & ~longer).sum())
            counts["introduced"] += int((~bad & longer).sum())
            local = _probe(small, hits, bit) != obs[:, 0]
            exact["wrong"] += int(local.sum())
            exact["fixed"] += int((bad & ~local).sum())
            exact["introduced"] += int((~bad & local).sum())
            compressed = _probe(bounded, hits, bit) != obs[:, 0]
            narrow["wrong"] += int(compressed.sum())
            narrow["fixed"] += int((bad & ~compressed).sum())
            narrow["introduced"] += int((~bad & compressed).sum())
            for i in np.flatnonzero(bad):
                active = np.flatnonzero(np.unpackbits(edges[i], bitorder="little"))
                parts = [sigs[j] for j in active]
                if _apply(parts) != (hits[i].tolist(), int(obs[i, 0])):
                    raise ValueError("wrong physical signature")
                parts = _reduce(table, bit, parts)
                dets, expected = _apply(parts)
                if _probe(table, [dets], bit)[0] == expected:
                    raise ValueError("reduction lost the failure")
                reduced = np.isin(ids, dets).astype(np.uint8)
                result.append(
                    dict(
                        bit=bit,
                        index=start + int(i),
                        matching_also_wrong=bool(
                            matcher.decode(np.unpackbits(ds[i], bitorder="little", count=len(ids)))[
                                0
                            ]
                            != obs[i, 0]
                        ),
                        reduced_matching_wrong=bool(matcher.decode(reduced)[0] != expected),
                        reduced_wrong_16=bool(_probe(table, [dets], bit, 16)[0] != expected),
                        reduced_wrong_six=bool(_probe(small, [dets], bit)[0] != expected),
                        reduced_wrong_bounded=bool(_probe(bounded, [dets], bit)[0] != expected),
                        faults=parts,
                        positions=[g.pos[v] for v in dets],
                        actual=expected,
                    )
                )
    return dict(
        scope="D0 projections as walk-dual-witness at d=7. Each reduced witness has all proper subsets checked. Signatures describe projected DEM edges. Challenge counts distinct syndromes from all triples on shortest nontrivial chains starting at round 50.",
        shots_per_bit=shots,
        sizes=Counter(len(r["faults"]) for r in result),
        sixteen_steps=counts,
        six=exact,
        bounded_six=narrow,
        challenge=challenge,
        records=result,
    )


if __name__ == "__main__":
    print(json.dumps(trial(), indent=2))
