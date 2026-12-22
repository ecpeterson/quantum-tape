"""Test a fixed cultivation station against one physical pitch of walking.

Pass --reference PATH to a trusted checkout of yutakahirano/msc-ls, as in
docs/walking-lake-cultivation.md. No part of that package runs on import.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

import stim

from .walk_circuit import checks, data_sites, emit_round, logical_sites, step
from .walk_faults import _noisy
from .walk_lake_cultivation_seed import audit_seed

D = 7
PITCH = 2 * D + 2
REFERENCE = "e4c90b0236bf42e65d243772f3ca62e04bf9e449"


# Normalize line endings and trailing whitespace for a cross-platform checkout.
# The audit uses a specific circuit, including its record ordering and labels.
FILES = {
    "lattice_surgery_complementary_gap.py": "2fcee30b6b47b098ab90d4a1c8130c1c5a5db49590c375943de4148121d2ebb5",
    "lookup_table.py": "b423e778e7140cedc294915525deaecabd392c4d10b0a5c73fa3da2060390d17",
    "steane_code.py": "8ce7486a83e8105e92055e7ce850f0aa880c882a2f26ebc9f28b1aaa84113601",
    "surface_code.py": "338251364ab51fe948f81cee320055ba468757dcf8fe0b553d6635c93ddb66b2",
    "util.py": "218de3d1f3f43e7323da101cb64bb4a254b9970a6f22eb0ec0b9e1224faab0eb",
}


def position(q):
    """Transpose. Negative longitudinal positions wrap into factory panel 7."""
    x, y = q
    return y - PITCH, x


def station(module, basis, *, noise=0, wait=0):
    """Use the upstream Clifford surrogate for Y, ideal encoded inputs for X/Z."""
    model = module.SteanePlusSurfaceCode(
        mapping=module.QubitMapping(30, 40),
        surface_intermediate_distance=5, surface_final_distance=D,
        initial_value={"X": module.InitialValue.Plus, "Z": module.InitialValue.Zero,
                       "Y": module.InitialValue.SPlus}[basis],
        steane_syndrome_extraction_pattern=module.SteaneSyndromeExtractionPattern.ZXZ,
        perfect_initialization=basis != "Y", error_probability=noise,
        with_heuristic_post_selection=False, full_post_selection=False,
        num_stabilization_rounds_after_surgery=3, num_epilogue_syndrome_extraction_rounds=wait,
        skip_detector_for_complementary_gap=True,
    )
    model.run()
    return model.primal_circuit.circuit, dict(model.mapping.mapping)


def open_face(reference, coords):
    """Discard the reference's ideal SE and logical probe. Keep real feedforward."""
    ticks = [i for i, op in enumerate(reference) if op.name == "TICK" and not op.tag]
    body = reference[:ticks[-7] + 1]
    # The only measurement after verification is the logical MPP. Its
    # accompanying parities are the teleportation bits recorded during LS.
    obs, = [op for op in reference if op.name == "OBSERVABLE_INCLUDE"]
    bits = [reference.num_measurements + v.value for v in obs.targets_copy()]
    if (reference.num_measurements - body.num_measurements != D*D
            or bits[0] != reference.num_measurements - 1
            or not all(0 <= v < body.num_measurements for v in bits[1:])):
        raise ValueError("unexpected terminal probe")
    # Sort the final *measured* check signs into the walking input basis.
    face = {}
    index = 0
    for op in body:
        if op.name in ("M", "MX"):
            for t in op.targets_copy():
                if index >= body.num_measurements - (D*D - 1):
                    site = position(coords[t.value])
                    b = "Z" if op.name == "M" else "X"
                    if site in face or checks(D)[site][0] != b:
                        raise ValueError("wrong outgoing check")
                    face[site] = [index]
                index += 1
    if set(face) != set(checks(D)):
        raise ValueError("incomplete face")
    return body, face, bits[1:]


def footprint(body, coords):
    """Count gates, site occupancy and exact physical edges, ignoring annotations."""
    sites, directed, busy = set(), set(), set()
    gates = Counter()
    layers = 0
    for op in body:
        if op.name == "TICK":
            if not op.tag:
                layers += 1
                busy.clear()
            continue
        if op.name in ("QUBIT_COORDS", "DETECTOR"):
            continue
        if op.name not in ("M", "MX", "R", "RX", "CX", "S", "S_DAG"):
            raise ValueError(f"unexpected operation {op.name}")
        qs = [position(coords[v.value]) for v in op.targets_copy()]
        for x, y in qs:
            if not (-PITCH <= x < PITCH and 0 <= y < PITCH and (x-y) % 2 == 0):
                raise ValueError("station outside the two panels")
            if (x, y) in busy:
                raise ValueError("simultaneous use of a station site")
            busy.add((x, y))
        sites.update(qs)
        if op.name == "CX":
            for a, b in zip(qs[::2], qs[1::2], strict=True):
                if any(abs(u - v) != 1 for u, v in zip(a, b)):
                    raise ValueError("nonlocal gate")
                directed.add((a, b))
        gates[op.name] += len(qs) // (2 if op.name == "CX" else 1)
    # Compare against an actual F lap, including its physical wrap edge.
    lap = 8 * PITCH
    memory = {pair for t in range(lap) for layer in step(D, t, circumference=lap).cx
              for pair in layer}
    directions = {((x % lap, y), (u % lap, v)) for (x, y), (u, v) in directed}
    if any((b, a) not in memory for a, b in directions - memory):
        raise ValueError("requires a new physical coupling")
    edges = {tuple(sorted(e)) for e in directed}
    degrees = Counter(q for edge in edges for q in edge)
    return dict(sites=len(sites), panel7=sum(x < 0 for x, y in sites),
                panel0=sum(x >= 0 for x, y in sites), edges=len(edges),
                degree=max(degrees.values()), gates=dict(gates), layers=layers,
                directions=len(directions), reversed_edges=sorted(directions - memory),
                x=[min(x for x, y in sites), max(x for x, y in sites)],
                y=[min(y for x, y in sites), max(y for x, y in sites)])


def depart(reference, coords, basis, *, p=0, walk=PITCH, omit=None):
    """Stitch the measured signs to actual contractions for one east-going pitch."""
    c, previous, signs = open_face(reference, coords)
    ids = {position(q): i for i, q in coords.items()}
    if omit == "logical":
        signs = []
    if omit == "face":
        previous = dict.fromkeys(previous, ())
    for t in range(walk):
        g = step(D, t)
        for site in sorted(g.reset):
            ids.setdefault(site, len(ids))
        sub = stim.Circuit()
        record = emit_round(sub, ids, g)
        measured = {q: c.num_measurements + i for q, i in record.items()}
        if p:
            live = {ids[q] for q in data_sites(D, t)}
            lines, live = _noisy(str(sub).splitlines(), p, p, live, None, ())
            if live != {ids[q] for q in data_sites(D, t + 1)}:
                raise ValueError("lost a walking data qubit")
            sub = stim.Circuit("\n".join(lines))
        c += sub
        for q, terms in previous.items():
            bits = [*terms, *(measured[v] for v in g.contract[q])]
            c.append("DETECTOR", [stim.target_rec(i-c.num_measurements) for i in bits])
        previous = {q: [measured[v] for v in vs] for q, vs in g.expand.items()}
        for b in ("XZ" if basis == "Y" else basis):
            signs.extend(measured[v] for v in g.observable[b])

    # A diagnostic closure on the *far* side of the pitch. No ideal
    # measurement inserted between the source and the walking circuit.
    for q, (b, sites) in checks(D, walk).items():
        c += stim.Circuit("MPP " + "*".join(f"{b}{ids[v]}" for v in sorted(sites)))
        bits = [*previous[q], c.num_measurements - 1]
        c.append("DETECTOR", [stim.target_rec(i-c.num_measurements) for i in bits])
    xs = logical_sites(D, "X", walk) if basis != "Z" else set()
    zs = logical_sites(D, "Z", walk) if basis != "X" else set()
    terms = [("Y" if v in xs and v in zs else "X" if v in xs else "Z") + str(ids[v])
             for v in sorted(xs | zs)]
    c += stim.Circuit("MPP " + "*".join(terms))
    signs.append(c.num_measurements - 1)
    c.append("OBSERVABLE_INCLUDE", [stim.target_rec(i-c.num_measurements) for i in signs], 0)
    return c


def screen(c, *, negative=False):
    """Look for silent faults if *every* triggered check is discarded."""
    # Do not decompose hyperedges. Preserve both sectors of each Pauli.
    dem = c.detector_error_model().flattened()
    ds, obs = c.reference_detector_and_observable_signs()
    if ds.any() or obs.tolist() != [negative]:
        raise ValueError("unexpected negative detector or logical reference")
    labels = defaultdict(set)
    for fault in dem:
        if fault.type != "error":
            continue
        fired = set()
        logical = False
        for t in fault.targets_copy():
            if t.is_relative_detector_id():
                fired.symmetric_difference_update((t.val,))
            elif t.is_logical_observable_id():
                logical ^= True
            else:
                raise ValueError("expected an undecomposed error model")
        labels[frozenset(fired)].add(logical)
    return dict(detectors=c.num_detectors, signatures=sum(map(len, labels.values())),
                silent_single=True in labels.get(frozenset(), set()),
                conflicting_patterns=sum(len(values) > 1 for values in labels.values()))


def distinguish_syndromes(reference, coords):
    """Independent X and Z on 1, 3, 6 generate all six Steane syndrome bits.

    Each of those sites belongs to a different, single face. Check how
    many different detector patterns they give by the end of the merge.
    This experiment has a perfect encoded input and no other faults.
    """
    ids = [i for i, q in coords.items() if q in ((1, 15), (5, 15), (2, 10))]
    if len(ids) != 3:
        raise ValueError("expected all three face representatives")
    start = next(i for i, op in enumerate(reference) if op.name == "TICK")
    prefix = reference[:start]
    prefix.append("X_ERROR", ids, 0.01)
    prefix.append("Z_ERROR", ids, 0.01)
    counts = []
    for i, op in enumerate(reference):
        if op.name == "TICK" and op.tag in ("Stabilize_0", "Stabilize_1", "Stabilize_2"):
            model = (prefix + reference[start:i]).detector_error_model()
            patterns = {frozenset()}
            for fault in model.flattened():
                if fault.type == "error":
                    fired = frozenset(q.val for q in fault.targets_copy()
                                      if q.is_relative_detector_id())
                    patterns |= {old ^ fired for old in patterns}
            counts.append(len(patterns))
    if len(counts) != 3 or counts[-1] != 64:
        raise ValueError("lost a Steane syndrome in the escape")
    return counts


def escape_patterns(z_source, x_signs, coords):
    """Propagate both signs of a general Steane input through the same faults.

    Entangle the ideal |0_L> input with a reference via controlled X146.
    Use commuting Bell probes and a perfect CSS face only to *label* faults.
    As in walk_lake_sources, the probes cancel at the cut.
    """
    body, face, z_signs = open_face(z_source, coords)
    ids = {q: i for i, q in coords.items()}
    split = next(i for i, op in enumerate(body) if op.name in ("TICK", "DEPOLARIZE1"))
    ref = body.num_qubits
    pair = stim.Circuit()
    pair.append("RX", [ref])
    for q in ((1, 15), (2, 12), (2, 10)):
        pair.append("CX", [ref, ids[q]])
    circuit = body[:split] + pair + body[split:]
    n = body.num_detectors
    m = body.num_measurements
    for k, b, signs in ((0, "Z", z_signs), (1, "X", x_signs)):
        targets = [ref] + [ids[y, x + PITCH] for x, y in sorted(logical_sites(D, b))]
        circuit += stim.Circuit("MPP " + "*".join(f"{b}{q}" for q in targets))
        rec = [stim.target_rec(v - circuit.num_measurements) for v in signs]
        circuit.append("OBSERVABLE_INCLUDE", [stim.target_rec(-1), *rec], k)
    sites = sorted(face)
    for site in sites:
        b, support = checks(D)[site]
        terms = [b + str(ids[y, x + PITCH]) for x, y in sorted(support)]
        circuit += stim.Circuit("MPP " + "*".join(terms))
        circuit.append("DETECTOR", [stim.target_rec(-1),
                                     stim.target_rec(face[site][0] - circuit.num_measurements)])
    ds, obs = circuit.reference_detector_and_observable_signs()
    if ds.any() or obs.any() or circuit.num_measurements - m != 50:
        raise ValueError("bad encoded Bell reference")
    patterns = defaultdict(set)
    for error in circuit.detector_error_model().flattened():
        if error.type != "error":
            continue
        terms = error.targets_copy()
        hits = [v.val for v in terms if v.is_relative_detector_id()]
        # Only the first n bits are known during the station attempt.
        internal = tuple(i for i in hits if i < n)
        pending = frozenset(sites[i - n] for i in hits if i >= n)
        label = sum(1 << v.val for v in terms if v.is_logical_observable_id())
        patterns[internal].add((pending, label))
    return patterns


def replay(patterns, *, exhaustive=False):
    """Use a deliberately strict in-station reject policy, then live Lake."""
    from itertools import combinations

    from .walk_lake_channel import Channel
    from .walk_lake_cultivation_port import experiment
    from .walk_lake_sources import SourceShot

    singles = patterns[()]
    for face, label in singles:
        # The herald is on time, with no declared frame. The label enters
        # the simulator truth lane only. The moving lane sees the open face.
        sim, result = experiment(ready=128, source_error=label, source_face=tuple(sorted(face)))
        if (not result["released"] or result["score"]["max_entry_error"] > 1e-10
                or sim.steps[0]["packets"][0][0] != sim.steps[0]["packets"][0][1]):
            raise ValueError(f"failed to carry {face}, {label} through PORT")
    report = dict(internal_patterns=len(patterns), distinct_single_outputs=len(singles))
    if exhaustive:
        # Two faults survive strict rejection only with the same internal
        # syndrome. Include pairs that might exclude one another physically.
        outputs = singles | {
            (a ^ b, x ^ y) for group in patterns.values()
            for (a, x), (b, y) in combinations(group, 2)
        }
        report["local_replay"] = []
        for phase in range(3):
            rejected = wrong = 0
            for face, label in outputs:
                ch = Channel(phase=phase, resident=True)
                shot = SourceShot(0, (), label & 1, label >> 1, tuple(sorted(face)), 0, 0, ())
                ch.source("F0", "accepted", shot)
                ch.span(ch.h)
                if ch.ca.rejected:
                    rejected += 1
                elif ch.ca.word != ch.truth:
                    wrong += 1
            report["local_replay"].append(dict(phase=phase, outputs=len(outputs),
                                               rejected=rejected, wrong=wrong))
    return report


def audit(module, *, exhaustive=False, wait=0):
    reference, coords = station(module, "Y", wait=wait)
    body, face, _ = open_face(reference, coords)
    report = dict(reference=REFERENCE, layout=footprint(body, coords), checks=len(face))
    report["seed"] = audit_seed(reference, coords, exhaustive=exhaustive)
    report["extra_stationary_rounds"] = wait
    report["tests"] = {}
    probes = {}
    for b in "XZY":
        source, mapping = station(module, b, noise=0.001, wait=wait)
        if b in "XZ":
            probes[b] = source
        # Unchanged upstream S-proxy angles produce a negative Y sign.
        report["tests"][b] = screen(depart(source, mapping, b, p=0.001), negative=b == "Y")
        row = report["tests"][b]
        if row["silent_single"] or row["conflicting_patterns"]:
            raise ValueError("silent low-weight fault under strict detection")
        if b != "Y":
            clean, mapping = station(module, b, wait=wait)
            row["steane_patterns_by_round"] = distinguish_syndromes(clean, mapping)
            for omit in ("face", "logical"):
                broken = depart(clean, mapping, b, omit=omit)
                try:
                    broken.detector_error_model()
                except ValueError as exc:
                    if "non-deterministic" not in str(exc):
                        raise
                else:
                    raise ValueError(f"dropping {omit} was not detected")
    x, x_face, x_signs = open_face(probes["X"], coords)
    z, z_face, _ = open_face(probes["Z"], coords)
    if x.num_measurements != z.num_measurements or x_face != z_face:
        raise ValueError("incompatible X and Z transfer records")
    patterns = escape_patterns(probes["Z"], x_signs, coords)
    report["lake"] = replay(patterns, exhaustive=exhaustive)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", type=Path, required=True,
                        help="trusted checkout of yutakahirano/msc-ls at " + REFERENCE)
    parser.add_argument("--exhaustive", action="store_true", help="sweep T prefix singles and local escape pairs")
    parser.add_argument("--wait", type=int, default=0, help="extra CSS extractions before departure")
    args = parser.parse_args()
    if args.wait < 0:
        parser.error("negative wait")
    src = args.reference.resolve() / "src"
    for name, digest in FILES.items():
        if hashlib.sha256((src / name).read_text().rstrip().encode()).hexdigest() != digest:
            parser.error(f"unexpected {name}, check out {REFERENCE}")
    sys.path.insert(0, str(src))
    import lattice_surgery_complementary_gap as ref
    report = audit(ref, exhaustive=args.exhaustive, wait=args.wait)
    print(json.dumps(report, indent=2))
    if any(row["wrong"] or row["rejected"] for row in report["lake"].get("local_replay", ())):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
