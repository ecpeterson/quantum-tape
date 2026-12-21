"""Separate outgoing data spread from the recorded detector footprint.

    python -m php.walk_hook_trace --save docs/walk-hook-trace.json

For each CSS component, compare the noisy branch to the ideal branch with
the corresponding *unflipped* measurement record. Call the residual data
weight two if the support on surviving qubits is a pair even modulo the
output stabilizers. This is a property of this cut and Pauli convention.
It includes direct two-leg faults and can even include an input idle.
The detector signature must ALSO account for the departing readouts.

The rectangular scan describes ordinary rounds inside a merge. It does
not impose the distinct initialization or readout conditions at the seam.
"""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import stim

from .walk_bottom_circuit import OUTCOMES, locations, weights
from .walk_circuit import checks, data_sites, logical_sites, step
from .walk_faults import _wire
from .walk_lake_path import physical
from .walk_stream_fast import decode


def _odd(rows, sites):
    return {q for q, row in rows.items() if len(sites & row) % 2}


class Round:
    """Trace an X or Z component through the remaining CNOT layers."""

    def __init__(self, d, t, basis="X", width=None, stationary=False):
        self.d = d
        self.width = width = width or d
        self.before = a = 0 if stationary else t
        self.after = z = a + int(not stationary)
        self.axis = 0 if basis == "X" else 1
        self.opposite = "ZX"[self.axis]
        self.layer = layer = step(d, a, width=width, stationary=stationary)
        self.out = data_sites(d, z, width=width)
        self.sites = {_wire(d, q): q for q in self.out | layer.measure.keys()}
        self.line = logical_sites(d, self.opposite, z, width=width)
        self.contract = {
            q: layer.contract[q]
            for q, (b, _) in checks(d, a, width=width).items()
            if b == self.opposite
        }
        self.checks = {
            q: row for q, (b, row) in checks(d, z, width=width).items() if b == self.opposite
        }
        self.expand = {q: layer.expand[q] for q in self.checks}
        self.targets = [dict(cx if basis == "X" else [(v, u) for u, v in cx]) for cx in layer.cx]
        # For this one-logical CSS rectangle the opposite checks plus the
        # opposite logical distinguish cosets of same-type stabilizers.
        self.light = {self._class({q}): 1 for q in self.out}
        self.light[self._class(set())] = 0

    def _class(self, data):
        return frozenset(_odd(self.checks, data)), bool(len(data & self.line) % 2)

    def trace(self, completed, sites):
        support = set(sites)
        history = [sorted(support)]
        for targets in self.targets[completed:]:
            support ^= {targets[q] for q in support if q in targets}
            history.append(sorted(support))
        data = support & self.out
        flips = {q for q in support - data if self.layer.measure[q] == self.opposite}
        syndrome, logical = key = self._class(data)
        weight = self.light.get(key, 2)
        if weight == 2 and len(data) != 2:
            raise ValueError("Need a search beyond pairs")
        old = _odd(self.contract, flips)
        signs = _odd(self.expand, flips)
        frame = bool(len(self.layer.observable[self.opposite] & flips) % 2)
        return {
            "support_history": history,
            "outgoing": sorted(data),
            "weight": weight,
            "flipped_records": sorted(flips),
            "outgoing_syndrome": sorted(syndrome),
            "expansion_flips": sorted(signs),
            "earlier": sorted(old),
            "later": sorted(syndrome ^ signs),
            "logical": logical ^ frame,
        }

    def span(self, trace):
        """Distance in logical-axis steps after undoing the walk."""
        v = self.axis
        points = [
            (q[v] - (t if v == 0 else t % 2)) // 2
            for sites, t in [(trace["earlier"], self.before), (trace["later"], self.after)]
            for q in sites
        ]
        if not points and not trace["logical"]:
            return 0
        if len(points) == 1:
            points.append(0 if trace["logical"] else (self.width, self.d)[v])
        if len(points) != 2:
            raise ValueError("Expected a graphlike fault")
        return abs(points[0] - points[1])

    def signature(self, t, trace):
        """The Z-check memory uses x = d - i and packs alternating rows."""
        if self.axis != 0 or self.width != self.d:
            raise ValueError("Expected X faults on a square memory")
        h = (self.d + 1) // 2
        ids = [
            ((t + dt) * (self.d - 1) + self.d - 1 - (x - a) // 2) * h + (y - a % 2) // 4
            for dt, (sites, a) in enumerate(
                [(trace["earlier"], self.before), (trace["later"], self.after)]
            )
            for x, y in sites
        ]
        return tuple(sorted(ids)), trace["logical"]


def scan(r):
    """Three nonempty CSS projections per CX, each with multiplicity 4 of 15."""
    counts = Counter()
    for k, layer in enumerate(r.layer.cx, 1):
        for c, u in layer:
            for ps in [(c,), (u,), (c, u)]:
                tr = r.trace(k, ps)
                span = r.span(tr)
                counts["projections"] += 1
                counts["max_span"] = max(counts["max_span"], span)
                if tr["weight"] == 2:
                    (x, y), (z, w) = tr["outgoing"]
                    counts[f"pair_{len(ps)}_leg"] += 1
                    counts[f"pair_displacement_{abs(z - x)}_{abs(w - y)}"] += 1
                    counts[f"pair_span_{span}"] += 1
    return counts


def _projections(op):
    """Yield gate wires and X projections with their full Pauli multiplicities."""
    qs = [t.value for t in op.targets_copy()]
    if op.name == "DEPOLARIZE2":
        for c, u in zip(qs[::2], qs[1::2]):
            yield (c, u), [((c,), 4), ((u,), 4), ((c, u), 4)]
    else:
        n = {"M": 1, "MX": 0, "X_ERROR": 1, "Z_ERROR": 0, "DEPOLARIZE1": 2}[op.name]
        for q in qs:
            yield (q,), [((q,), n)] if n else []


def project(exp, ids, gates, stationary=False):
    """Independently reconstruct the full histogram at every noisy location."""
    d = exp.shape[1] + 1
    rounds = [Round(d, t, stationary=stationary) for t in range(exp.shape[0] - 1)]
    light, measurements, examples = [], set(), {}
    tick = 0
    for i, op in enumerate(exp.circuit):
        tick += int(op.name == "TICK")
        if op.name not in OUTCOMES or not op.gate_args_copy():
            continue
        t, k = divmod(tick - 1, 6)
        r = rounds[t]
        for wires, choices in _projections(op):
            all_faults = Counter({0: OUTCOMES[op.name]})
            keep = all_faults.copy()
            g = len(light)
            for ws, multiplicity in choices:
                ps = tuple(r.sites[q] for q in ws)
                tr = r.trace(k, ps)
                sig = ids[r.signature(t, tr)]
                all_faults[0] -= multiplicity
                all_faults[sig] += multiplicity
                # Retain the original denominators. Reassigning a removed
                # outcome to zero cannot create a *distinct nonempty* pair.
                if tr["weight"] < 2:
                    keep[0] -= multiplicity
                    keep[sig] += multiplicity
                if op.name == "M":
                    measurements.add(sig)
                if len(ps) == 1:
                    examples[t, k, op.name, ps[0]] = dict(
                        round=t,
                        tick=tick,
                        instruction=i,
                        location=g,
                        noise=op.name,
                        gate_sites=[r.sites[q] for q in wires],
                        x_wire=ws[0],
                        signature=sig,
                        detectors=r.signature(t, tr)[0],
                        **tr,
                    )
            rate, expected = gates[g]
            if +all_faults != expected:
                raise ValueError(f"Stim disagrees at location {g}")
            light.append((rate, +keep))
    if len(light) != len(gates):
        raise ValueError("Wrong number of noise locations")
    return light, measurements, examples


def witness(exp, faults):
    """Inject only X at each chosen channel or immediately before a Z readout."""
    before = defaultdict(list)
    for f in faults:
        before[f["instruction"]].append(f["x_wire"])
    circuit = stim.Circuit()
    for i, op in enumerate(exp.circuit):
        if i in before:
            circuit.append("X_ERROR", before[i], 1)
        circuit += exp.circuit[i : i + 1].without_noise()
    phi, obs = circuit.compile_detector_sampler(seed=1).sample(1, separate_observables=True)
    hits = np.flatnonzero(phi[0]).tolist()
    expected = set()
    for f in faults:
        expected ^= set(f["detectors"])
    if hits != sorted(expected) or obs[0, 0] != sum(f["logical"] for f in faults) % 2:
        raise ValueError("Fault injection disagrees with trace")
    scores = {}
    for rule in ("rotated", "spacetime"):
        pred, flag = decode(phi.reshape(1, *exp.shape), bottom=rule)
        scores[rule] = {"predicted": int(pred[0]), "pending": bool(flag[0])}
    return dict(
        faults=faults,
        detectors=hits,
        logical=int(obs[0, 0]),
        matching=int(exp.graph.decode(phi[0])[0]),
        **scores,
    )


def pair_audit(exp, sigs, gates, light, measurements, threads):
    """Score the old rotated rule with the same pair weights as walk_bottom_circuit."""
    n = len(sigs)
    phi = np.zeros((n, *exp.shape), bool)
    truth = np.zeros(n, bool)
    for j, (hits, flip) in enumerate(sigs):
        phi[j].flat[list(hits)] = True
        truth[j] = flip
    _, full, a, b = weights(n, gates, 0.001)
    _, small, i, j = weights(n, light, 0.001)
    index = np.searchsorted(a * n + b, i * n + j)
    if not np.array_equal(a[index] * n + b[index], i * n + j):
        raise ValueError("Unexpected pair")
    kept = np.zeros_like(full)
    kept[index] = small
    wrong = np.empty(len(a), bool)
    pending = np.empty_like(wrong)
    for start in range(0, len(a), 8192):
        sl = slice(start, start + 8192)
        pred, pending[sl] = decode(phi[a[sl]] ^ phi[b[sl]], threads=threads, bottom="rotated")
        wrong[sl] = (pred != (truth[a[sl]] ^ truth[b[sl]])) & ~pending[sl]
    ms = np.isin(a, list(measurements)) & np.isin(b, list(measurements))

    def results(mask):
        if np.any(mask & ((a == 0) | (a == b))):
            raise ValueError("Expected distinct nonempty failed pairs")
        all_count, light_count = full[mask, 0], kept[mask, 0]
        return {
            "pairs": int(mask.sum()),
            "always_involves_pair_spread": int((light_count == 0).sum()),
            "never_involves_pair_spread": int((light_count == all_count).sum()),
            "mixed": int(((light_count > 0) & (light_count < all_count)).sum()),
            "admits_measurements_only": int((mask & ms).sum()),
            "outcomes": int(all_count.sum()),
            "outcomes_without_pair_spread": int(light_count.sum()),
            "mass": float(full[mask, 1].sum()),
            "mass_without_pair_spread": float(kept[mask, 1].sum()),
        }

    return {
        "wrong": results(wrong),
        "pending": results(pending),
        "failed": results(wrong | pending),
    }


def run(threads=2):
    exp = physical(7, 0.001, "idle")
    sigs, gates = locations(exp.circuit)
    light, ms, examples = project(exp, {s: i for i, s in enumerate(sigs)}, gates)
    return {
        "distance": 7,
        "p": 0.001,
        "idle": 0.0001,
        "conventions": (
            "Zero-based round, instruction, location, signature and detector indices. "
            "Tick counts preceding TICKs. Physical sites use doubled coordinates. "
            "Pair spread means outgoing X weight two modulo X stabilizers in the Z memory, "
            "irrespective of accompanying record flips. Mass includes no other faults."
        ),
        "css_post_cx": {
            label: {b: scan(Round(7, t, b, w, static)) for b in "XZ"}
            for label, t, w, static in [
                ("static", 0, 7, True),
                ("se", 0, 7, False),
                ("ne", 1, 7, False),
                ("merged_se", 0, 15, False),
                ("merged_ne", 1, 15, False),
            ]
        },
        "checked_locations": len(gates),
        "checked_outcomes": sum(h.total() for _, h in gates),
        "rotated": pair_audit(exp, sigs, gates, light, ms, threads),
        "propagated_control": witness(exp, [examples[0, 2, "DEPOLARIZE2", (5, 3)]]),
        "measurement_pair": witness(
            exp, [examples[0, 5, "M", (11, 3)], examples[1, 5, "M", (2, 4)]]
        ),
        "final_idle_triple": witness(
            exp, [examples[6, 5, "DEPOLARIZE1", (x + 7, 2)] for x in (1, 5, 7)]
        ),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    text = json.dumps(run(args.threads), indent=2) + "\n"
    if args.save:
        args.save.write_text(text)
    else:
        print(text, end="")
