"""Offline circuit witnesses for projected two-edge NARROW strings.

A projected edge may be only part of a gate fault. Ask Stim for locations
with the *entire* given detector and observable signature. Two alternatives
of one depolarizing channel cannot occur together. Two target groups of
one batched instruction, on the other hand, are independent.
"""

from collections import Counter
from itertools import product

import stim

_CHANNELS = {"M", "MX", "X_ERROR", "Z_ERROR", "DEPOLARIZE1", "DEPOLARIZE2"}


def paths(g, hits, mask):
    """Factor a signed one- or two-hit string through a common check."""
    if len(hits) not in (1, 2) or len(set(hits)) != len(hits):
        raise ValueError("expected one or two distinct detectors")
    a = hits[0]
    for v, left in sorted(g.near[a].items()):
        if len(hits) == 1:
            right = g.bound.get(v)
            other = (v,)
        else:
            right = g.near[v].get(hits[1])
            other = tuple(sorted((v, hits[1])))
        if right is not None and left ^ right == mask:
            yield ((tuple(sorted((a, v))), left), (other, right))


def _dem_term(edge):
    hits, mask = edge
    terms = [f"D{i}" for i in hits]
    terms.extend(f"L{i}" for i in range(mask.bit_length()) if (mask >> i) & 1)
    return "error(1) " + " ".join(terms)


def _locations(circuit, edges, limit):
    """Index a bounded number of distinct channels per target in one backward pass."""
    if not edges:
        return {}
    wanted = stim.DetectorErrorModel("\n".join(map(_dem_term, sorted(edges))))
    result = {}
    for error in circuit.explain_detector_error_model_errors(dem_filter=wanted):
        hits, mask = [], 0
        for term in error.dem_error_terms:
            target = term.dem_target
            if target.is_relative_detector_id():
                hits.append(target.val)
            elif target.is_logical_observable_id():
                mask ^= 1 << target.val
            else:
                raise ValueError("unexpected separator")
        found = result[tuple(sorted(hits)), mask] = {}
        for loc in error.circuit_error_locations:
            op = loc.instruction_targets
            if op.gate not in _CHANNELS:
                raise ValueError(f"unsupported channel {op.gate}")
            stack = tuple(
                (f.instruction_offset, f.iteration_index) for f in loc.stack_frames
            )
            key = (stack, op.target_range_start, op.target_range_end)
            found.setdefault(key, loc)
            # At most limit - 1 of these can clash with other terms.
            if len(found) == limit:
                break
    return result


def _describe(edge, loc):
    op = loc.instruction_targets
    measure = loc.flipped_measurement
    return {
        "hits": edge[0],
        "mask": edge[1],
        "tick": loc.tick_offset,
        "gate": op.gate,
        "targets": [p.gate_target.value for p in op.targets_in_range],
        "paulis": [str(p) for p in loc.flipped_pauli_product],
        "record": measure.record_index if measure else None,
        "stack": [(f.instruction_offset, f.iteration_index) for f in loc.stack_frames],
        "offset": op.target_range_start,
    }


def certify(circuit, cases):
    """Return a witness or None for each set of two to five signed edges.

    All locations have zero-based indices. Applicable to the independent
    reset, measurement and depolarizing channels used by walk_faults._noisy.
    """
    cases = list(cases)
    if not cases:
        return []
    limit = max(map(len, cases))
    if limit > 5 or any(len(case) < 2 for case in cases):
        raise ValueError("expected two to five edges")
    sites = _locations(circuit, {edge for case in cases for edge in case}, limit)

    def example(case):
        for choices in product(*(sites[edge].items() for edge in case)):
            if len({key for key, _ in choices}) == len(case):
                return {
                    "faults": [
                        _describe(edge, loc)
                        for edge, (_, loc) in zip(case, choices, strict=True)
                    ]
                }
        return None

    return [example(case) for case in cases]


def witness(g, circuit, hits, mask):
    """Get an intact pair for this signed string, if any."""
    return next((w for w in certify(circuit, paths(g, hits, mask)) if w), None)


def audit(g, circuit, errors, *, geom):
    """Certify a batch of (transition, phase, kind, hits, mask) failures.

    As in walk_lake_overlap_trials.strings, the canceled detector must
    belong to a participant in the two comparisons bracketing the switch.
    Distinguish counts of phase trials, signed strings and candidate paths.
    """
    if len(g.pos) != circuit.num_detectors:
        raise ValueError("circuit and sheet have different detector counts")
    rows = [(t, p, kind, tuple(h), m) for t, p, kind, h, m in errors]
    signatures = {}
    for t, _, _, hits, mask in rows:
        key = (t, hits, mask)
        if key in signatures:
            continue
        tiles = {i for c in geom.contacts if t in (c.start, c.stop) for i in (c.a, c.b)}
        options = signatures[key] = []
        for pair in paths(g, hits, mask):
            (v,) = set(pair[0][0]).intersection(pair[1][0])
            if g.pos[v][0] in (t - 1, t) and geom.site[v][0] in tiles:
                options.append(pair)
        if not options:
            raise ValueError(f"no switch path for {key}")
    pairs = list(
        dict.fromkeys(pair for options in signatures.values() for pair in options)
    )
    real = dict(zip(pairs, certify(circuit, pairs), strict=True))
    available = {
        key: next((real[p] for p in options if real[p]), None)
        for key, options in signatures.items()
    }
    counts, missing, examples = Counter(), Counter(), {}
    for t, phase, kind, hits, mask in rows:
        w = available[t, hits, mask]
        if w is None:
            missing[kind] += 1
        else:
            counts[kind] += 1
            if kind not in examples:
                examples[kind] = dict(t=t, phase=phase, hits=hits, mask=mask, **w)
    return {
        "trials": len(rows),
        "certified_trials": counts,
        "uncertified_trials": missing,
        "strings": len(available),
        "certified_strings": sum(map(bool, available.values())),
        "paths": len(real),
        "certified_paths": sum(map(bool, real.values())),
        "examples": examples,
    }
