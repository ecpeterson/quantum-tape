"""Controls and counterexamples for the unfiltered walking automaton.

Run from the repository root with python -m php.walk_lake_live_trials.
The circuit graph is used to make and verify tests, never for online motion.
"""

import json
from itertools import combinations

import stim

from .walk_lake_combined import combined
from .walk_lake_disjoint import disjoint, memory, staggered_hits, switches
from .walk_lake_distance import TRIPLES, combine, sample, scan, totals
from .walk_lake_overlap import compile_schedule, extended_schedule, live_schedule
from .walk_lake_overlap_trials import consecutive, measure, singles
from .walk_lake_real import certify
from .walk_lake_spaced import circuit
from .walk_lake_triples import (
    before_join,
    diagonal,
    mixed_sweep,
    path_sweep,
    relays,
    replay,
    score,
    shapes,
    shifted_last_pair,
    translations,
)


def _near(geom, c, v):
    i, s, u, _ = geom.site[v]
    return s == c.axis and ((i == c.a and u >= geom.d - 1) or (i == c.b and u == 1))


def through_edges(g, geom, c):
    """Sample both sides of a seam for its entire lifetime.

    Include singletons on the adjoining columns. A two-ended edge must
    touch the seam itself. Index by the earlier detector, inclusive of
    the comparison before join and the split comparison.
    """
    ends, edges = [], []
    for v in range(geom.cuts[c.start - 1], geom.cuts[c.stop + 1]):
        if not _near(geom, c, v):
            continue
        if v in g.bound:
            ends.append(((v,), g.bound[v]))
        for w, mask in g.near[v].items():
            if w > v and (geom.site[v][2] == geom.d or geom.site[w][2] == geom.d):
                edges.append(((v, w), mask))
    return ends + edges


def through(g, s):
    # The first XX, first ZZ and one ZZ from a simultaneous window.
    return {
        str(i): disjoint(
            s, combinations(through_edges(g, s.geom, s.geom.contacts[i]), 2)
        )
        for i in (0, 1, 3)
    }


def separated(g, s):
    """A singleton around join and a later edge touching the seam."""
    geom = s.geom
    rows = []
    for c in geom.contacts:
        ends = [
            v
            for v in range(geom.cuts[c.start - 2], geom.cuts[c.start + 2])
            if v in g.bound and _near(geom, c, v)
        ]
        pairs = [
            (v, w)
            for v in range(geom.cuts[c.start + 2], geom.cuts[c.stop])
            if _near(geom, c, v)
            for w in g.near[v]
            if w > v and (geom.site[v][2] == geom.d or geom.site[w][2] == geom.d)
        ]
        cases = [((h, v, w), g.bound[h] ^ g.near[v][w]) for h in ends for v, w in pairs]
        rows.extend(measure(s, cases, p)[0] for p in range(s.period))
    return totals(rows)


def targets(g, s, physical, templates):
    groups = {str(i): [] for i in templates}
    for key, edges in translations(g, s.geom, templates):
        groups[str(key[0])].append((key, edges))
    groups["relay"] = list(relays(g, s.geom))
    groups["before_join"] = list(before_join(g, s.geom))
    shifted = list(shifted_last_pair(g, s.geom, templates))
    if shifted:
        groups["shifted_72"] = shifted
    if not all(
        certify(physical, [edges for rows in groups.values() for _, edges in rows])
    ):
        raise ValueError("a triple lacks a physical assignment")
    return {name: score(s, rows)[0] for name, rows in groups.items()}


def controls(geom):
    return {
        "extended": extended_schedule(geom),
        "bypass": extended_schedule(geom, leaves=False),
        "single_move": live_schedule(geom, single_move=True),
        "eight_single": live_schedule(geom, fine_ticks=8, single_move=True),
        "eight_fast": live_schedule(geom, fine_ticks=8),
        "live": live_schedule(geom),
    }


def examples(g, geom, physical):
    models = controls(geom)
    d = geom.d
    examples = {str(shot): edges for _, shot, edges in TRIPLES.get(d, ())}
    for _, edges in diagonal(g, geom):
        examples["diagonal"] = edges
    if d == 7:
        examples.update(
            mixed=(((11627,), 608), ((11860, 12100), 0), ((11862, 12100), 0)),
            before_split=(((15960, 16229), 0), ((16525, 16807), 0)),
            old_hit=(((42461,), 0), ((45840, 45854), 0)),
        )
    if d == 13:
        examples.update(
            wrong=(((67619, 68625), 0), ((65025, 65863), 0), ((65863, 66697), 576)),
            reject=(((67617, 68624), 0), ((65023, 65861), 0), ((65861, 66695), 576)),
        )
    return {key: replay(models, physical, edges) for key, edges in examples.items()}


# Candidate explanations of the failed low-noise records. These are used
# only for post hoc checks, with no access by the decoder.
REDUCTIONS = {
    7: {
        (20491, 786): (((29241, 29483), 0), ((29716, 29723), 0), ((30199, 30439), 0)),
        (74021, 101): (((48537,), 0), ((49524,), 256), ((49540, 49773), 0)),
        (74021, 379): (((67187,), 0), ((67917, 68241), 0), ((67957,), 256)),
        (74021, 525): (((67987,), 32), ((69078, 69418), 0), ((69399, 69742), 0)),
        (74021, 730): (((54135,), 2), ((54158, 54501), 0), ((54499, 54867), 0)),
        (74021, 977): (((84042,), 0), ((84513, 84751), 0), ((84742, 84977), 0)),
        (74021, 996): (((1830, 1839), 0), ((1860,), 0), ((2065, 2070), 0)),
    },
    9: {(1001, 394): (((85524,), 4), ((85596, 85614), 0), ((86194, 86778), 0))},
    11: {
        (20491, 201): (((3948,), 0), ((6295, 6884), 0), ((6306, 6317), 0)),
        (20491, 541): (((25599,), 128), ((26225, 26814), 0), ((26234, 26247), 0)),
        (20491, 571): (
            ((218044,), 0),
            ((219842, 220455), 0),
            ((222217, 222226), 0),
            ((222828, 223426), 0),
        ),
    },
}


def reductions(s, physical, records):
    tests = REDUCTIONS[s.geom.d]
    results = []
    for (key, edges), proof in zip(
        tests.items(), certify(physical, tests.values()), strict=True
    ):
        seed, shot = key
        actual = records[key]
        test = combine(edges)
        if not proof or not set(test[0]) <= set(actual[0]):
            raise ValueError("unverified reduction")
        parts = [
            combine(part)
            for size in range(1, len(edges))
            for part in combinations(edges, size)
        ]
        results.append(
            dict(
                seed=seed,
                shot=shot,
                **proof,
                failed_alone=measure(s, [test])[0]["failed"],
                remainder_failed=measure(s, [combine((actual, test))])[0]["failed"],
                subset_failures=[
                    measure(s, parts, p)[0]["failed"] for p in range(s.period)
                ],
            )
        )
    return results


def noise(d, s, physical):
    rows = []
    records = {}
    for p, seed in ((0.0001, 1001), (0.0001, 74021), (0.0001, 20491), (0.001, 1001)):
        shots = sample(d, p, seed)
        counts, w, r, u = measure(s, shots)
        if p == 0.0001:
            records.update(
                {
                    (seed, i): shot
                    for i, shot in enumerate(shots)
                    if (w | r | u) >> i & 1
                }
            )
        rows.append({"seed": seed, "p": p, "counts": counts})
    # Sampling can differ across Stim versions or vector instruction sets.
    checks = None
    if records.keys() == REDUCTIONS[d].keys():
        checks = reductions(s, physical, records)
    return rows, checks


def regressions(g, s, physical, templates, make_schedule):
    """Common surgery and memory controls for the live-slice experiments."""
    d = s.geom.d
    result = {
        "distance": d,
        "target": targets(g, s, physical, templates),
        "mixed": mixed_sweep(g, s),
        "delayed": totals(row[-1] for row in staggered_hits(g, s)),
        "strings": scan(g, s)[0]["total"],
        "seams": separated(g, s),
        "through": through(g, s),
    }
    if d <= 11:
        result["paths"] = totals(row[-1] for row in path_sweep(g, s))
        result["single"] = totals(singles(g, s)["phases"])
    if d == 7:
        if result["single"]["failed"]:
            raise ValueError("single failures invalidate independence test")
        other, x = compile_schedule(d, pad=9)
        result.update(
            same=totals(row[-1] for row in switches(g, s)),
            parallel=totals(row[-1] for row in switches(g, s, cross=True)),
            memory=totals(row[-1] for row in memory(g, s)),
            consecutive=consecutive(g, s)["totals"],
            combined=combined((g, s), (other, make_schedule(x.geom))),
        )
    return result


def run(d, templates):
    g, o = compile_schedule(d)
    s = live_schedule(o.geom)
    physical = circuit(d)
    bypass = extended_schedule(o.geom, leaves=False)
    result = regressions(g, s, physical, templates, live_schedule)
    result.update(
        examples=examples(g, o.geom, physical),
        single_move_mixed=mixed_sweep(g, live_schedule(o.geom, single_move=True)),
        bypass_mixed=mixed_sweep(g, bypass),
        bypass_relay=score(bypass, list(relays(g, o.geom)))[0],
    )
    if d <= 11:
        result["noise"], result["reductions"] = noise(d, s, physical)
    return result


def render(rows):
    return json.dumps(
        {"stim": stim.__version__, "hold": 18, "gap": 18, "distances": rows}, indent=2
    )


if __name__ == "__main__":
    templates = {}
    for d in TRIPLES:
        g, s = compile_schedule(d)
        templates.update(shapes({d: (g, s.geom)}))
    print(render([run(d, templates) for d in (7, 9, 11, 13)]))
